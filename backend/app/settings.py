import os
from pathlib import Path
from zoneinfo import ZoneInfo

ORIGIN = os.getenv('APP_ORIGIN', 'http://localhost:5173').rstrip('/')
SECURE_COOKIE = ORIGIN.startswith('https://')
TIME_ZONE = ZoneInfo('Asia/Ho_Chi_Minh')
UPLOADS = Path(os.getenv('UPLOAD_DIR', '/data/uploads'))
MAX_UPLOAD = 20 * 1024 * 1024
GEMINI_KEY = os.getenv('GEMINI_API_KEY', '').strip()
GOOGLE_ID = os.getenv('GOOGLE_CLIENT_ID', '').strip()
GOOGLE_SECRET = os.getenv('GOOGLE_CLIENT_SECRET', '').strip()
GOOGLE_ENABLED = bool(GOOGLE_ID and GOOGLE_SECRET)
GOOGLE_CALLBACK = f'{ORIGIN}/api/auth/google/callback'
