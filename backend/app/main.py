from contextlib import asynccontextmanager
from threading import Event, Thread

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from starlette.responses import JSONResponse

from . import assistant, auth, documents, settings, storage, tasks
from .db import migrate, pool


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool.open(wait=True, timeout=30)
    stop = Event()
    try:
        migrate()
        storage.prepare()
        worker = Thread(target=documents.run_indexer, args=(stop,), daemon=True, name='document-indexer')
        worker.start()
        try:
            yield
        finally:
            stop.set()
            documents.work_available.set()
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
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


class LimitUploadBody:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['method'] != 'POST' or scope['path'] != '/api/documents':
            await self.app(scope, receive, send)
            return
        headers = dict(scope['headers'])
        if headers.get(b'origin') != settings.ORIGIN.encode():
            response = JSONResponse({'detail': 'Yêu cầu phải được gửi từ địa chỉ web của ứng dụng.'}, status_code=403)
            await response(scope, receive, send)
            return
        limit = settings.MAX_UPLOAD + 65536
        length = headers.get(b'content-length', b'')
        message = 'Tài liệu vượt quá 20 MB.'
        if length.isdigit() and (len(length) > 10 or int(length) > limit):
            await JSONResponse({'detail': message}, status_code=413)(scope, receive, send)
            return
        total = 0

        async def limited_receive():
            nonlocal total
            event = await receive()
            total += len(event.get('body', b''))
            if total > limit:
                raise HTTPException(413, message)
            return event

        await self.app(scope, limited_receive, send)


app.add_middleware(LimitUploadBody)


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
