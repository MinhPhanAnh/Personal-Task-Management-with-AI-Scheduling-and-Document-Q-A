from contextlib import asynccontextmanager
from threading import Event, Thread

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.responses import JSONResponse

from . import assistant, auth, documents, settings, tasks
from .db import migrate, pool


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool.open(wait=True, timeout=30)
    stop = Event()
    try:
        migrate()
        settings.UPLOADS.mkdir(parents=True, exist_ok=True)
        worker = Thread(target=documents.run_indexer, args=(stop,), daemon=True, name='document-indexer')
        worker.start()
        try:
            yield
        finally:
            stop.set()
            worker.join(timeout=4)
    finally:
        pool.close()


app = FastAPI(title='Nhịp ngày', lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
api = APIRouter(prefix='/api')


@api.get('/health')
def health():
    with pool.connection(timeout=3) as conn:
        conn.execute('SELECT 1')
    return {'status': 'ok'}


@app.middleware('http')
async def local_api(request: Request, call_next):
    # Restrict file upload size before multipart parsing. The file itself is independently checked.
    if request.method == 'POST' and request.url.path == '/api/documents':
        length = request.headers.get('content-length')
        if not length or not length.isdecimal():
            return JSONResponse({'detail': 'Yêu cầu tải file thiếu độ dài hợp lệ.'}, status_code=411)
        if int(length) > settings.MAX_UPLOAD + 65536:
            return JSONResponse({'detail': 'Tài liệu vượt quá 20 MB.'}, status_code=413)
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


@app.exception_handler(RequestValidationError)
async def bad_request(request: Request, error: RequestValidationError):
    for item in error.errors():
        if item['msg'].startswith('Value error, '):
            message = item['msg'].removeprefix('Value error, ')
            if any(character in message for character in 'ăắàảệếơốờảộị'):
                return JSONResponse({'detail': message}, status_code=422)
    if request.url.path in ('/api/auth/register', '/api/auth/login'):
        message = 'Hãy nhập email hợp lệ và mật khẩu từ 8 đến 128 ký tự.'
    else:
        message = 'Dữ liệu nhập chưa hợp lệ. Hãy kiểm tra các trường rồi thử lại.'
    return JSONResponse({'detail': message}, status_code=422)


for router in (auth.router, tasks.router, documents.router, assistant.router):
    api.include_router(router)
app.include_router(api)
