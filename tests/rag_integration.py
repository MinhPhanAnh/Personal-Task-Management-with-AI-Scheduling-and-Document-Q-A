import json
import time
from datetime import datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from app import gemini, settings
from app.main import app

TEXT = 'Người học cần ôn chương 3 và tóm tắt ba khái niệm chính.'
PRIVATE = 'Mã nội bộ của tài khoản thứ hai là MẬT KHẨU KHOA.'
ORIGIN = {'Origin': settings.ORIGIN}
MULTI_DAY = 'Đặt cho t lịch 15 và 16/12 từ 19h–21h30 học bù môn VNR202'


def fields(**values):
    return {'title': 'Ôn chương 3', 'description': '', 'priority': 'urgent', 'date': None, 'all_day': False,
            'start_time': None, 'end_time': None, **values}


def provider(request):
    payload = json.loads(request.content)
    url = request.url.path
    assert request.headers['x-goog-api-key'] == 'fixture-key'
    if url.endswith('gemini-embedding-2:embedContent'):
        assert payload['outputDimensionality'] == 768
        text = payload['content']['parts'][0]['text']
        assert text.startswith(('title: ', 'task: question answering | query: '))
        vector = [0, 1] if 'MẬT KHẨU KHOA' in text else [1, 0]
        return httpx.Response(200, json={'embedding': {'values': vector + [0] * 766}})
    if url.endswith('gemini-embedding-2:batchEmbedContents'):
        assert all(item['model'] == 'models/gemini-embedding-2' and item['outputDimensionality'] == 768
                   for item in payload['requests'])
        vector = {'values': [0, 0, 1] + [0] * 765}
        return httpx.Response(200, json={'embeddings': [vector] * len(payload['requests'])})
    assert url.endswith('gemini-3.1-flash-lite:generateContent')
    assert payload['generationConfig']['responseMimeType'] == 'application/json'
    assert payload['generationConfig']['responseJsonSchema']
    prompt = json.loads(payload['contents'][0]['parts'][0]['text'])
    if 'user_message' in prompt:
        assert prompt['local_now'].endswith('+07:00')
        if prompt['user_message'] == 'Mai học':
            output = {'status': 'clarify', 'question': 'Bạn muốn học lúc mấy giờ?', 'drafts': []}
        elif prompt['user_message'] in (MULTI_DAY, '2 ngày luôn'):
            if prompt['user_message'] == '2 ngày luôn':
                assert prompt['previous_user_messages'] == [MULTI_DAY]
            output = {'status': 'draft', 'question': None, 'drafts': [
                fields(title='Học bù môn VNR202', date=f'2026-12-{day}', start_time='19:00', end_time='21:30')
                for day in (16, 15)
            ]}
        elif prompt['user_message'] == 'Hai ngày với một giờ chưa rõ':
            output = {'status': 'draft', 'question': None, 'drafts': [
                fields(date='2026-12-15', start_time='19:00', end_time='21:30'),
                fields(date='2026-12-16', start_time='19:00'),
            ]}
        else:
            next_day = datetime.fromisoformat(prompt['local_now']).date() + timedelta(days=1)
            output = {'status': 'draft', 'question': None,
                      'drafts': [fields(date=str(next_day), start_time='09:00', end_time='09:30')]}
    else:
        sources = prompt['sources']
        assert all(PRIVATE not in source['text'] for source in sources)
        assert sources[0]['text'] == TEXT, 'The closest pgvector result must rank first.'
        evidence = {'source': sources[0]['source'], 'quote': TEXT}
        if 'giả' in prompt['question']:
            evidence = {'source': sources[0]['source'], 'quote': 'Đây là đoạn trích được bịa ra.'}
        output = {'found': True, 'answer': 'Bạn cần ôn chương 3.', 'evidence': [evidence],
                  'tasks': [{'draft': fields(), 'evidence': evidence}]}
    return httpx.Response(200, json={'candidates': [{'content': {'parts': [{'text': json.dumps(output)}]}}]})


def mocked_client():
    return httpx.Client(base_url='https://generativelanguage.googleapis.com/v1beta/', transport=httpx.MockTransport(provider),
                        headers={'x-goog-api-key': settings.GEMINI_KEY})


def identity(client):
    client.cookies.clear()
    result = client.post('/api/auth/register', headers=ORIGIN,
                         json={'email': f'{uuid4().hex}@example.com', 'password': 'integration-password'})
    assert result.status_code == 201, result.text
    return client.cookies.get('planner_session'), {**ORIGIN, 'X-CSRF-Token': result.json()['csrf_token']}


def upload(client, headers, filename, text):
    result = client.post('/api/documents', headers=headers, files={'file': (filename, text.encode(), 'text/plain')})
    assert result.status_code == 201, result.text
    return result.json()['id']


def index_ready(client, headers, ids):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        rows = {row['id']: row for row in client.get('/api/documents', headers=headers).json()}
        assert not any(rows[key]['status'] == 'error' for key in ids), rows
        if all(rows[key]['status'] == 'ready' for key in ids):
            return
        time.sleep(.3)
    raise AssertionError('Indexing did not finish within 15 seconds.')


with patch.object(settings, 'GEMINI_KEY', 'fixture-key'), patch.object(gemini, 'client', mocked_client):
    with TestClient(app, base_url=settings.ORIGIN) as client:
        owner, headers = identity(client)
        owner_document = upload(client, headers, 'on-tap.txt', TEXT)
        irrelevant = upload(client, headers, 'ghi-chu.txt', 'Lịch ăn trưa.\n\nMột đoạn văn khác.')
        index_ready(client, headers, [owner_document, irrelevant])
        _, other_headers = identity(client)
        private_document = upload(client, other_headers, 'noi-bo.txt', PRIVATE)
        index_ready(client, other_headers, [private_document])

        client.cookies.clear()
        client.cookies.set('planner_session', owner)
        question = client.post('/api/assistant/ask', headers=headers, json={'text': 'Cần ôn chương nào?'}).json()
        assert question['answer'] == 'Bạn cần ôn chương 3.', question
        assert question['sources'] == [{'document_id': owner_document, 'filename': 'on-tap.txt', 'location': 'Đoạn 1'}]
        assert question['tasks'][0]['draft']['date'] is None and question['tasks'][0]['draft']['start_time'] is None
        ungrounded = client.post('/api/assistant/ask', headers=headers, json={'text': 'Trích dẫn giả'}).json()
        assert ungrounded['answer'].startswith('Chưa tìm thấy') and not ungrounded['sources'] and not ungrounded['tasks']

        clarify = client.post('/api/assistant/draft', headers=headers, json={'text': 'Mai học'}).json()
        assert clarify['status'] == 'clarify', clarify
        result = client.post('/api/assistant/draft', headers=headers,
                             json={'text': 'Ngày mai 9h đến 9h30 ôn chương 3, rất quan trọng'}).json()
        assert result['draft']['priority'] == 'urgent' and result['draft']['end_time'] == '09:30', result
        saved = client.post('/api/tasks', headers=headers, json=result['draft'])
        assert saved.status_code == 201, saved.text
        combined = client.post('/api/assistant/draft', headers=headers, json={'text': MULTI_DAY}).json()
        followup = client.post('/api/assistant/draft', headers=headers,
                               json={'text': '2 ngày luôn', 'previous': [MULTI_DAY]}).json()
        assert combined == followup, (combined, followup)
        drafts = combined['drafts']
        assert [(item['date'], item['start_time'], item['end_time']) for item in drafts] == [
            ('2026-12-15', '19:00', '21:30'), ('2026-12-16', '19:00', '21:30'),
        ]
        incomplete = client.post('/api/assistant/draft', headers=headers,
                                 json={'text': 'Hai ngày với một giờ chưa rõ'}).json()
        assert incomplete['status'] == 'clarify', incomplete
        dates = {'start': '2026-12-15', 'end': '2026-12-17'}
        before = client.get('/api/tasks', headers=headers, params=dates).json()
        invalid = client.post('/api/tasks/batch', headers=headers, json=[drafts[0], {**drafts[1], 'end_time': None}])
        assert invalid.status_code == 422, invalid.text
        assert client.get('/api/tasks', headers=headers, params=dates).json() == before
        batch = client.post('/api/tasks/batch', headers=headers, json=drafts)
        assert batch.status_code == 201, batch.text
        batch_ids = {task['id'] for task in batch.json()}
        assert batch_ids <= {task['id'] for task in client.get('/api/tasks', headers=headers, params=dates).json()}
        print('Gemini protocol fixtures, Vietnamese draft, live pgvector ranking, scoped retrieval, verified citations and suggested tasks passed.')
