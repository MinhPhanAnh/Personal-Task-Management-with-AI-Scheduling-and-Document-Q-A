import base64
import hashlib
import secrets
from dataclasses import dataclass
from threading import BoundedSemaphore
from urllib.parse import urlencode
from uuid import UUID

import httpx
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, EmailStr, Field, ValidationError
from starlette.responses import RedirectResponse

from . import settings
from .db import pool

router = APIRouter(prefix='/auth')
session_cookie = 'planner_session'
oauth_cookie = 'planner_google'
session_duration = 14 * 24 * 3600
hasher = PasswordHasher()
password_workers = BoundedSemaphore(2)
dummy_hash = hasher.hash(secrets.token_urlsafe(32))


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


@dataclass(frozen=True)
class Session:
    user_id: UUID
    email: str
    csrf_token: str
    token_hash: str


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def current_session(request: Request) -> Session:
    token = request.cookies.get(session_cookie)
    if token:
        digest = token_hash(token)
        with pool.connection() as conn:
            row = conn.execute('''
                SELECT s.user_id, u.email, s.csrf_token FROM sessions s JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = %s AND s.expires_at > now()
            ''', (digest,)).fetchone()
        if row:
            return Session(**row, token_hash=digest)
    raise HTTPException(401, 'Bạn cần đăng nhập.')


def same_origin(request: Request):
    if request.headers.get('origin') != settings.ORIGIN:
        raise HTTPException(403, 'Yêu cầu phải được gửi từ địa chỉ web của ứng dụng.')


def writable_session(request: Request, session: Session = Depends(current_session)) -> Session:
    same_origin(request)
    token = request.headers.get('x-csrf-token', '')
    if not secrets.compare_digest(token.encode(), session.csrf_token.encode()):
        raise HTTPException(403, 'Mã bảo vệ phiên không hợp lệ. Hãy tải lại trang.')
    return session


def make_session(request: Request, response: Response, user: dict):
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    previous = request.cookies.get(session_cookie)
    with pool.connection() as conn:
        conn.execute('DELETE FROM sessions WHERE expires_at <= now() OR token_hash = %s',
                     (token_hash(previous) if previous else '',))
        conn.execute('''
            INSERT INTO sessions (token_hash, user_id, csrf_token, expires_at)
            VALUES (%s, %s, %s, now() + %s * interval '1 second')
        ''', (token_hash(token), user['id'], csrf, session_duration))
    response.set_cookie(session_cookie, token, max_age=session_duration, httponly=True,
                        secure=settings.SECURE_COOKIE, samesite='lax')
    return {'email': user['email'], 'csrf_token': csrf}


@router.get('/config')
def config():
    return {'google_enabled': settings.GOOGLE_ENABLED, 'gemini_enabled': bool(settings.GEMINI_KEY),
            'hosted': settings.SECURE_COOKIE}


@router.get('/me')
def me(session: Session = Depends(current_session)):
    return {'email': session.email, 'csrf_token': session.csrf_token}


@router.post('/register', status_code=201, dependencies=[Depends(same_origin)])
def register(credentials: Credentials, request: Request, response: Response):
    with password_workers:
        password_hash = hasher.hash(credentials.password)
    try:
        with pool.connection() as conn:
            user = conn.execute('INSERT INTO users (email, password_hash) VALUES (%s, %s) RETURNING id, email',
                                (credentials.email.lower(), password_hash)).fetchone()
    except UniqueViolation as exc:
        raise HTTPException(409, 'Email này đã được đăng ký.') from exc
    return make_session(request, response, user)


@router.post('/login', dependencies=[Depends(same_origin)])
def login(credentials: Credentials, request: Request, response: Response):
    with pool.connection() as conn:
        user = conn.execute('SELECT id, email, password_hash FROM users WHERE email = %s',
                            (credentials.email.lower(),)).fetchone()
    password_hash = user['password_hash'] if user else None
    with password_workers:
        try:
            hasher.verify(password_hash or dummy_hash, credentials.password)
        except VerificationError as exc:
            raise HTTPException(401, 'Email hoặc mật khẩu không đúng.') from exc
        if not password_hash:
            raise HTTPException(401, 'Email hoặc mật khẩu không đúng.')
        replacement = hasher.hash(credentials.password) if hasher.check_needs_rehash(password_hash) else None
    if replacement:
        with pool.connection() as conn:
            conn.execute('UPDATE users SET password_hash = %s WHERE id = %s AND password_hash = %s',
                         (replacement, user['id'], password_hash))
    return make_session(request, response, user)


@router.post('/logout', status_code=204)
def logout(response: Response, session: Session = Depends(writable_session)):
    with pool.connection() as conn:
        conn.execute('DELETE FROM sessions WHERE token_hash = %s', (session.token_hash,))
    response.delete_cookie(session_cookie, httponly=True, samesite='lax', secure=settings.SECURE_COOKIE)


@router.post('/google/start', dependencies=[Depends(same_origin)])
def google_start(response: Response):
    if not settings.GOOGLE_ENABLED:
        raise HTTPException(404, 'Google OAuth chưa được cấu hình.')
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    response.set_cookie(oauth_cookie, f'{state}.{nonce}.{verifier}', max_age=600,
                        httponly=True, secure=settings.SECURE_COOKIE, samesite='lax', path='/api/auth/google')
    query = urlencode({'response_type': 'code', 'scope': 'openid email', 'client_id': settings.GOOGLE_ID,
                       'redirect_uri': settings.GOOGLE_CALLBACK, 'state': state, 'nonce': nonce,
                       'code_challenge': challenge, 'code_challenge_method': 'S256'})
    return {'url': f'https://accounts.google.com/o/oauth2/v2/auth?{query}'}


@router.get('/google/callback')
def google_callback(request: Request, code: str = '', state: str = ''):
    def redirect(error=''):
        url = f'{settings.ORIGIN}/' + (f'?{urlencode({"oauth_error": error})}' if error else '')
        reply = RedirectResponse(url, status_code=303)
        reply.delete_cookie(oauth_cookie, path='/api/auth/google', httponly=True,
                            samesite='lax', secure=settings.SECURE_COOKIE)
        return reply

    if not settings.GOOGLE_ENABLED:
        return redirect('Đăng nhập Google chưa được cấu hình cho ứng dụng này.')

    flow = request.cookies.get(oauth_cookie, '').split('.')
    if not (code and len(flow) == 3 and secrets.compare_digest(state.encode(), flow[0].encode())):
        return redirect('Phiên đăng nhập Google đã hết hạn hoặc bị hủy.')
    try:
        token_response = httpx.post('https://oauth2.googleapis.com/token', timeout=12, data={
            'client_id': settings.GOOGLE_ID, 'client_secret': settings.GOOGLE_SECRET,
            'code': code, 'code_verifier': flow[2], 'grant_type': 'authorization_code',
            'redirect_uri': settings.GOOGLE_CALLBACK,
        })
        token_response.raise_for_status()
        claims = id_token.verify_oauth2_token(token_response.json()['id_token'], GoogleRequest(), settings.GOOGLE_ID)
        if claims.get('email_verified') is not True or claims.get('nonce') != flow[1]:
            return redirect('Google chưa xác minh email hoặc phiên đăng nhập không hợp lệ.')
        email = Credentials(email=claims['email'], password='unused-password').email.lower()
        subject = claims['sub']
    except (httpx.HTTPError, ValueError, KeyError, ValidationError):
        return redirect('Không thể xác minh đăng nhập Google. Hãy thử lại.')
    except Exception:
        return redirect('Dịch vụ đăng nhập Google tạm thời không khả dụng.')
    try:
        with pool.connection() as conn:
            user = conn.execute('''
                INSERT INTO users (email, google_subject) VALUES (%s, %s)
                ON CONFLICT (google_subject) DO UPDATE SET google_subject = EXCLUDED.google_subject
                RETURNING id, email
            ''', (email, subject)).fetchone()
    except UniqueViolation:
        return redirect('Email này đã được đăng ký. Hãy dùng phương thức đăng nhập ban đầu.')
    response = redirect()
    make_session(request, response, user)
    return response
