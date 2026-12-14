import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from psycopg import OperationalError

from . import gemini, settings, storage
from .auth import Session, current_session, writable_session
from .db import pool
from .extraction import DocumentError, TYPES, extract_chunks, validate_type

router = APIRouter(prefix='/documents')
logger = logging.getLogger(__name__)
public_columns = 'id, filename, uploaded_at, status, error, size_bytes'
work_available = Event()


@router.get('')
def list_files(session: Session = Depends(current_session)):
    with pool.connection() as conn:
        rows = conn.execute(f'SELECT {public_columns} FROM documents WHERE user_id=%s ORDER BY uploaded_at DESC, id',
                            (session.user_id,)).fetchall()
    if any(row['status'] in ('queued', 'processing') for row in rows):
        work_available.set()
    return rows


@router.post('', status_code=201)
def upload(file: UploadFile, session: Session = Depends(writable_session)):
    filename = file.filename or ''
    filename = ''.join(char for char in filename.replace('\\', '/').split('/')[-1] if char.isprintable())
    suffix = Path(filename).suffix.lower()
    if suffix not in TYPES or len(filename) > 240:
        raise HTTPException(415, 'Hãy chọn file PDF, DOC, DOCX, TXT hoặc PPTX với tên tối đa 240 ký tự.')
    name = f'{uuid4().hex}{suffix}'
    size = 0
    try:
        with TemporaryDirectory() as directory:
            path = Path(directory) / name
            with path.open('xb') as output:
                while block := file.file.read(1024 * 1024):
                    size += len(block)
                    if size > settings.MAX_UPLOAD:
                        raise HTTPException(413, 'Tài liệu vượt quá 20 MB.')
                    output.write(block)
            if size == 0:
                raise HTTPException(422, 'File tải lên không có nội dung.')
            validate_type(path, suffix)
            storage.save(path, TYPES[suffix])
    except DocumentError as exc:
        raise HTTPException(422, str(exc)) from exc
    except storage.StorageError as exc:
        raise HTTPException(503, str(exc)) from exc
    finally:
        file.file.close()

    try:
        with pool.connection() as conn:
            row = conn.execute(f'''
                INSERT INTO documents (user_id, filename, storage_name, mime_type, size_bytes)
                VALUES (%s, %s, %s, %s, %s) RETURNING {public_columns}
            ''', (session.user_id, filename, name, TYPES[suffix], size)).fetchone()
    except OperationalError:
        # The database may have committed before the connection was lost.
        work_available.set()
        raise
    except Exception:
        try:
            storage.remove(name)
        except storage.StorageError:
            logger.warning('Could not clean up an unregistered document', exc_info=True)
        raise
    work_available.set()
    return row


@router.get('/{document_id}/file')
def original(document_id: UUID, session: Session = Depends(current_session)):
    with pool.connection() as conn:
        row = conn.execute('SELECT * FROM documents WHERE id=%s AND user_id=%s',
                           (document_id, session.user_id)).fetchone()
    if row is None:
        raise HTTPException(404, 'Không tìm thấy tài liệu.')
    try:
        return storage.original_response(row['storage_name'], row['mime_type'], row['filename'])
    except storage.FileMissing as exc:
        raise HTTPException(404, str(exc)) from exc
    except storage.StorageError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post('/{document_id}/index')
def request_index(document_id: UUID, session: Session = Depends(writable_session)):
    with pool.connection() as conn:
        row = conn.execute('SELECT status FROM documents WHERE id=%s AND user_id=%s FOR UPDATE',
                           (document_id, session.user_id)).fetchone()
        if row is None:
            raise HTTPException(404, 'Không tìm thấy tài liệu.')
        if row['status'] in ('waiting', 'error'):
            if not settings.GEMINI_KEY:
                raise HTTPException(503, 'Hãy cấu hình GEMINI_API_KEY trước khi lập chỉ mục.')
            conn.execute("UPDATE documents SET status='queued', error=NULL WHERE id=%s", (document_id,))
        updated = conn.execute(f'SELECT {public_columns} FROM documents WHERE id=%s', (document_id,)).fetchone()
    if updated['status'] in ('queued', 'processing'):
        work_available.set()
    return updated


def claim_document() -> dict | None:
    with pool.connection() as conn:
        return conn.execute('''
            UPDATE documents SET status='processing', error=NULL, processing_token=gen_random_uuid(),
                lease_until=now() + interval '2 minutes'
            WHERE id = (SELECT id FROM documents WHERE status='queued'
                OR (status='processing' AND lease_until < now())
                ORDER BY uploaded_at LIMIT 1 FOR UPDATE SKIP LOCKED)
            RETURNING id, filename, storage_name, processing_token
        ''').fetchone()


def finish(document: dict, status: str, error=None, rows=()):
    with pool.connection() as conn:
        updated = conn.execute('''
            UPDATE documents SET status=%s, error=%s, lease_until=NULL, processing_token=NULL
            WHERE id=%s AND processing_token=%s
        ''', (status, error, document['id'], document['processing_token']))
        if updated.rowcount and status == 'ready':
            conn.execute('DELETE FROM document_chunks WHERE document_id=%s', (document['id'],))
            with conn.cursor() as cursor:
                cursor.executemany('''
                    INSERT INTO document_chunks (document_id, ordinal, location, content, embedding)
                    VALUES (%s, %s, %s, %s, %s::vector)
                ''', rows)


def index_document(document: dict, stop: Event):
    with storage.for_extraction(document['storage_name']) as path:
        chunks = extract_chunks(path)
    if not settings.GEMINI_KEY:
        finish(document, 'waiting')
        return
    rows = []
    with gemini.client() as api:
        for offset in range(0, len(chunks), 24):
            if stop.is_set():
                finish(document, 'queued')
                return
            with pool.connection() as conn:
                renewed = conn.execute('''
                    UPDATE documents SET lease_until=now() + interval '2 minutes' WHERE id=%s AND processing_token=%s
                ''', (document['id'], document['processing_token']))
                if not renewed.rowcount:
                    return
            batch = chunks[offset:offset + 24]
            texts = [f'title: {document["filename"]} | text: {content}' for _, content in batch]
            embeddings = gemini.embed(api, texts)
            rows.extend((document['id'], ordinal, location, content, vector)
                        for ordinal, ((location, content), vector) in enumerate(zip(batch, embeddings), offset + 1))
    finish(document, 'ready', rows=rows)


def run_indexer(stop: Event):
    while not stop.is_set():
        work_available.clear()
        if stop.is_set():
            return
        try:
            document = claim_document()
            if not document:
                with pool.connection() as conn:
                    delay = conn.execute('''
                        SELECT EXTRACT(epoch FROM min(lease_until) - now()) AS seconds
                        FROM documents WHERE status='processing'
                    ''').fetchone()['seconds']
                work_available.wait(None if delay is None else max(0.2, float(delay) + 0.05))
                continue
            try:
                index_document(document, stop)
            except (DocumentError, gemini.GeminiError, storage.StorageError) as exc:
                finish(document, 'error', str(exc))
            except Exception:
                logger.exception('Document indexing failed')
                finish(document, 'error', 'Đã xảy ra lỗi khi xử lý tài liệu.')
        except Exception:
            logger.exception('Document worker cannot reach its queue')
            stop.wait(4)
