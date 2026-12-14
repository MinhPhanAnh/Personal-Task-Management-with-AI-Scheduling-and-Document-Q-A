import argparse
import json
import os
from datetime import datetime, timedelta, timezone
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener
from uuid import uuid4

ORIGIN = os.getenv('SMOKE_ORIGIN', 'http://localhost:5173').rstrip('/')
PASSWORD = 'local-smoke-password'
CONTENT = 'Bài tập tiếng Việt: ôn chương 3 và chuẩn bị bản tóm tắt.'.encode()


class Browser:
    def __init__(self):
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))
        self.csrf = None

    def request(self, path, method='GET', body=None, status=200, content_type='application/json', csrf=True):
        headers = {'Origin': ORIGIN}
        if self.csrf and csrf:
            headers['X-CSRF-Token'] = self.csrf
        if body is not None:
            headers['Content-Type'] = content_type
            if content_type == 'application/json':
                body = json.dumps(body).encode()
        request = Request(f'{ORIGIN}/api{path}', data=body, headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=12)
        except HTTPError as exc:
            response = exc
        with response:
            data = response.read()
            assert response.code == status, (path, response.code, status, data)
            if data and response.headers.get_content_type() == 'application/json':
                return json.loads(data)
            return data

    def authenticate(self, email, register=False):
        action = 'register' if register else 'login'
        response = self.request('/auth/' + action, 'POST', {'email': email, 'password': PASSWORD}, 201 if register else 200)
        self.csrf = response['csrf_token']
        assert self.request('/auth/me')['email'] == email

    def upload(self, filename, content):
        boundary = uuid4().hex
        header = f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n\r\n'
        body = header.encode() + content + f'\r\n--{boundary}--\r\n'.encode()
        return self.request('/documents', 'POST', body, status=201, content_type=f'multipart/form-data; boundary={boundary}')


def create_state(path):
    owner = Browser()
    guest = Browser()
    owner.request('/health')
    owner.request('/tasks?start=2026-01-01&end=2026-01-02', status=401)
    config = owner.request('/auth/config')
    assert not config['gemini_enabled'] and not config['google_enabled']
    email, other = (f'{kind}-{uuid4().hex[:12]}@example.com' for kind in ('owner', 'guest'))
    owner.authenticate(email, register=True)
    guest.authenticate(other, register=True)
    day = datetime.now(timezone(timedelta(hours=7))).date()
    interval = f'start={day}&end={day + timedelta(days=1)}'
    fields = {'title': 'Ôn chương 3', 'description': '', 'date': str(day), 'priority': 'urgent',
              'all_day': False, 'start_time': '09:00', 'end_time': '09:30'}
    owner.request('/tasks', 'POST', fields, status=403, csrf=False)
    owner.request('/tasks', 'POST', {**fields, 'start_time': '09:05'}, status=422)
    owner.request('/tasks', 'POST', {**fields, 'end_time': '09:00'}, status=422)
    timed = owner.request('/tasks', 'POST', fields, status=201)
    all_day = owner.request('/tasks', 'POST', {**fields, 'title': 'Chuẩn bị tài liệu', 'priority': 'low',
                            'all_day': True, 'start_time': None, 'end_time': None}, status=201)
    completed = owner.request(f'/tasks/{timed["id"]}/completion', 'PATCH', {'completed': True})
    assert completed['completed'] and completed['start_time'] == '09:00' and completed['end_time'] == '09:30'
    assert all_day['all_day'] and all_day['date'] == str(day)
    assert {item['id'] for item in owner.request(f'/tasks?{interval}')} == {timed['id'], all_day['id']}
    assert guest.request(f'/tasks?{interval}') == []
    guest.request(f'/tasks/{timed["id"]}', 'PUT', fields, status=404)
    guest.request(f'/tasks/{all_day["id"]}/completion', 'PATCH', {'completed': True}, status=404)

    document = owner.upload('tai-lieu.txt', CONTENT)
    private = guest.upload('rieng-tu.txt', b'Chi tai khoan thu hai co tai lieu nay.')
    assert [item['id'] for item in owner.request('/documents')] == [document['id']]
    assert [item['id'] for item in guest.request('/documents')] == [private['id']]
    assert owner.request(f'/documents/{document["id"]}/file') == CONTENT
    guest.request(f'/documents/{document["id"]}/file', status=404)
    guest.request(f'/documents/{document["id"]}/index', 'POST', status=404)
    assert owner.request('/assistant/ask', 'POST', {'text': 'Ôn chương mấy?'}, status=503)['detail']
    owner.request('/auth/logout', 'POST', status=204)
    owner.request('/auth/me', status=401)
    path.write_text(json.dumps({'email': email, 'interval': interval, 'tasks': [timed['id'], all_day['id']],
                                'document': document['id']}), encoding='utf-8')
    print('Basic API, quarter hours, all-day tasks, uploads, logout, CSRF and account isolation passed.')


def verify_state(path):
    state = json.loads(path.read_text(encoding='utf-8'))
    browser = Browser()
    browser.authenticate(state['email'])
    assert {item['id'] for item in browser.request(f'/tasks?{state["interval"]}')} == set(state['tasks'])
    document, = browser.request('/documents')
    assert document['id'] == state['document'] and document['status'] == 'waiting', document
    assert browser.request(f'/documents/{document["id"]}/file') == CONTENT
    print('Both tasks, document metadata, original bytes and waiting state persisted after restart.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('operation', choices=['create', 'verify'])
    parser.add_argument('state', type=Path)
    args = parser.parse_args()
    (create_state if args.operation == 'create' else verify_state)(args.state)
