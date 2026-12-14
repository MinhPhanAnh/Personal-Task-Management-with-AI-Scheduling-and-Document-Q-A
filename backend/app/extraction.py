import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from docx import Document
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pypdf import PdfReader

TYPES = {
    '.pdf': 'application/pdf',
    '.doc': 'application/msword',
    '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '.txt': 'text/plain',
    '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
}
MAX_UNCOMPRESSED = 120 * 1024 * 1024
MAX_CHUNKS = 1200


class DocumentError(Exception):
    pass


def validate_type(path: Path, suffix: str):
    with path.open('rb') as stream:
        header = stream.read(1024)
    if suffix == '.pdf' and b'%PDF-' not in header:
        raise DocumentError('Nội dung file không đúng định dạng PDF.')
    if suffix == '.doc' and not header.startswith(bytes.fromhex('D0CF11E0A1B11AE1')):
        raise DocumentError('Nội dung file không đúng định dạng DOC.')
    if suffix == '.txt':
        decode_text(path)
    if suffix in ('.docx', '.pptx'):
        validate_ooxml(path, 'word/document.xml' if suffix == '.docx' else 'ppt/presentation.xml')


def decode_text(path: Path) -> str:
    try:
        raw = path.read_bytes()
        encoding = 'utf-16' if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig'
        text = raw.decode(encoding)
        if '\x00' in text or any(ord(char) < 32 and char not in '\t\n\r\f' for char in text):
            raise UnicodeError
        return text
    except UnicodeError as exc:
        raise DocumentError('File TXT phải là văn bản UTF-8 hoặc UTF-16 có BOM.') from exc


def validate_ooxml(path: Path, root: str):
    try:
        with ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > 5000 or sum(info.file_size for info in entries) > MAX_UNCOMPRESSED:
                raise DocumentError('Nội dung giải nén của tài liệu vượt quá giới hạn xử lý.')
            if root not in archive.namelist() or '[Content_Types].xml' not in archive.namelist():
                raise DocumentError('Nội dung file không khớp với phần mở rộng.')
    except BadZipFile as exc:
        raise DocumentError('File Word hoặc PowerPoint bị hỏng.') from exc


def word_text(path: Path):
    document = Document(path)
    for index, paragraph in enumerate(document.paragraphs, 1):
        yield f'Đoạn {index}', paragraph.text
    for number, table in enumerate(document.tables, 1):
        for index, row in enumerate(table.rows, 1):
            yield f'Bảng {number}, hàng {index}', ' | '.join(cell.text for cell in row.cells)


def doc_text(path: Path):
    with TemporaryDirectory() as work:
        directory = Path(work)
        converted = directory / f'{path.stem}.docx'
        try:
            result = subprocess.run([
                'soffice', f'-env:UserInstallation={(directory / "profile").as_uri()}', '--headless',
                '--convert-to', 'docx', '--outdir', work, str(path),
            ], capture_output=True, timeout=45, check=False)
        except subprocess.TimeoutExpired as exc:
            raise DocumentError('LibreOffice xử lý file DOC quá thời gian cho phép.') from exc
        if result.returncode or not converted.is_file():
            raise DocumentError('LibreOffice không thể đọc file DOC. File có thể bị hỏng hoặc được mã hóa.')
        validate_ooxml(converted, 'word/document.xml')
        yield from word_text(converted)


def shape_text(shapes):
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from shape_text(shape.shapes)
        elif shape.has_text_frame:
            yield shape.text
        elif shape.has_table:
            for row in shape.table.rows:
                yield ' | '.join(cell.text for cell in row.cells)


def read_parts(path: Path):
    match path.suffix:
        case '.pdf':
            reader = PdfReader(path)
            if reader.is_encrypted:
                raise DocumentError('PDF được mã hóa. Hãy tải lên bản đã bỏ mật khẩu.')
            for number, page in enumerate(reader.pages, 1):
                yield f'Trang {number}', page.extract_text() or ''
        case '.doc':
            yield from doc_text(path)
        case '.docx':
            yield from word_text(path)
        case '.pptx':
            for number, slide in enumerate(Presentation(path).slides, 1):
                yield f'Slide {number}', '\n'.join(shape_text(slide.shapes))
        case '.txt':
            for number, paragraph in enumerate(re.split(r'\n\s*\n', decode_text(path)), 1):
                yield f'Đoạn {number}', paragraph


def extract_chunks(path: Path) -> list[tuple[str, str]]:
    chunks = []
    try:
        for location, part in read_parts(path):
            remaining = ' '.join(part.replace('\x00', '').split())
            while remaining:
                cut = len(remaining) if len(remaining) <= 1500 else remaining.rfind(' ', 1100, 1500)
                if cut <= 0:
                    cut = 1500
                chunks.append((location, remaining[:cut]))
                if len(chunks) > MAX_CHUNKS:
                    raise DocumentError('Tài liệu có quá nhiều nội dung. Hãy chia nhỏ file rồi tải lại.')
                if cut == len(remaining):
                    break
                overlap = remaining.find(' ', cut - 170, cut)
                remaining = remaining[overlap + 1 if overlap >= 0 else cut:].lstrip()
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError('Không thể trích văn bản. File có thể bị hỏng hoặc không đúng định dạng.') from exc
    if not chunks:
        if path.suffix == '.pdf':
            raise DocumentError('PDF không có lớp văn bản. Hãy dùng OCR để tạo PDF có thể tìm kiếm rồi tải lại.')
        raise DocumentError('Tài liệu không có nội dung văn bản.')
    return chunks
