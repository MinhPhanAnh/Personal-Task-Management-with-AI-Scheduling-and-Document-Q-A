import os
import shutil
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from starlette.background import BackgroundTask
from starlette.responses import FileResponse, StreamingResponse

from . import settings

BUCKET = os.getenv('AWS_S3_BUCKET_NAME', '').strip()
BLOCK_SIZE = 256 * 1024


class StorageError(Exception):
    pass


class FileMissing(StorageError):
    pass


@cache
def s3():
    endpoint = os.environ.get('AWS_ENDPOINT_URL')
    access_key = os.environ.get('AWS_ACCESS_KEY_ID')
    secret = os.environ.get('AWS_SECRET_ACCESS_KEY')
    if not (endpoint and access_key and secret):
        raise StorageError('Thiếu cấu hình kết nối kho tài liệu.')
    return boto3.client('s3', endpoint_url=endpoint, aws_access_key_id=access_key, aws_secret_access_key=secret,
                        region_name=os.getenv('AWS_DEFAULT_REGION', 'auto'),
                        config=Config(s3={'addressing_style': os.getenv('AWS_S3_URL_STYLE', 'virtual')},
                                      request_checksum_calculation='when_required',
                                      response_checksum_validation='when_required',
                                      retries={'total_max_attempts': 2}, connect_timeout=5, read_timeout=15))


def prepare():
    if BUCKET:
        s3()
    else:
        settings.UPLOADS.mkdir(parents=True, exist_ok=True)


def key(name: str) -> str:
    return f'documents/{name}'


def save(path: Path, media_type: str):
    if not BUCKET:
        destination = settings.UPLOADS / path.name
        try:
            with destination.open('xb') as output, path.open('rb') as source:
                shutil.copyfileobj(source, output)
        except OSError as exc:
            if not isinstance(exc, FileExistsError):
                destination.unlink(missing_ok=True)
            raise StorageError('Không thể lưu file vào kho tài liệu.') from exc
        return
    try:
        with path.open('rb') as source:
            s3().put_object(Bucket=BUCKET, Key=key(path.name), Body=source,
                            ContentType=media_type, ContentLength=path.stat().st_size)
    except (BotoCoreError, ClientError) as exc:
        raise StorageError('Không thể lưu file vào kho tài liệu.') from exc


def remove(name: str):
    try:
        if BUCKET:
            s3().delete_object(Bucket=BUCKET, Key=key(name))
        else:
            (settings.UPLOADS / name).unlink(missing_ok=True)
    except (BotoCoreError, ClientError, OSError) as exc:
        raise StorageError('Không thể dọn file lưu chưa hoàn tất.') from exc


def get_object(name: str):
    try:
        return s3().get_object(Bucket=BUCKET, Key=key(name))
    except ClientError as exc:
        if exc.response.get('ResponseMetadata', {}).get('HTTPStatusCode') == 404:
            raise FileMissing('File gốc không còn trong kho lưu trữ.') from exc
        raise StorageError('Không thể đọc file từ kho tài liệu.') from exc
    except BotoCoreError as exc:
        raise StorageError('Không thể đọc file từ kho tài liệu.') from exc


def local_file(name: str) -> Path:
    path = settings.UPLOADS / name
    if not path.is_file():
        raise FileMissing('File gốc không còn trong kho lưu trữ.')
    return path


@contextmanager
def for_extraction(name: str):
    if not BUCKET:
        yield local_file(name)
        return
    entry = get_object(name)
    with TemporaryDirectory() as directory:
        path = Path(directory) / name
        try:
            with entry['Body'] as source, path.open('wb') as output:
                if entry['ContentLength'] > settings.MAX_UPLOAD:
                    raise StorageError('File trong kho tài liệu vượt quá 20 MB.')
                shutil.copyfileobj(source, output, length=BLOCK_SIZE)
        except (BotoCoreError, OSError) as exc:
            raise StorageError('Không thể đọc file từ kho tài liệu.') from exc
        yield path


def original_response(name: str, media_type: str, filename: str):
    if not BUCKET:
        return FileResponse(local_file(name), media_type=media_type, filename=filename)
    entry = get_object(name)
    body = entry['Body']
    return StreamingResponse(body.iter_chunks(chunk_size=BLOCK_SIZE), media_type=media_type, headers={
        'Content-Disposition': f"attachment; filename*=UTF-8''{quote(filename, safe='')}",
        'Content-Length': str(entry['ContentLength']),
    }, background=BackgroundTask(body.close))
