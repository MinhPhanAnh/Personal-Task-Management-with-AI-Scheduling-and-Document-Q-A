import math
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from . import settings

TEXT_MODEL = 'gemini-3.1-flash-lite'
EMBEDDING_MODEL = 'gemini-embedding-2'
VECTOR_SIZE = 768
Model = TypeVar('Model', bound=BaseModel)


class GeminiError(Exception):
    pass


class GeminiOutputError(GeminiError):
    pass


def client() -> httpx.Client:
    if not settings.GEMINI_KEY:
        raise GeminiError('Hãy cấu hình GEMINI_API_KEY trong file .env để bật trợ lý Gemini.')
    return httpx.Client(base_url='https://generativelanguage.googleapis.com/v1beta/', timeout=45,
                        headers={'x-goog-api-key': settings.GEMINI_KEY})


def request(api: httpx.Client, endpoint: str, data: dict) -> dict:
    try:
        response = api.post(f'models/{endpoint}', json=data)
        if response.status_code in (401, 403):
            raise GeminiError('Gemini từ chối API key. Hãy kiểm tra key và quyền sử dụng model.')
        if response.status_code == 429:
            raise GeminiError('Gemini đã đạt giới hạn sử dụng. Hãy thử lại sau.')
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise GeminiError('Không thể kết nối Gemini hoặc model đang không khả dụng.') from exc


def generate(api: httpx.Client, instructions: str, prompt: str, schema: type[Model]) -> Model:
    result = request(api, f'{TEXT_MODEL}:generateContent', {
        'systemInstruction': {'parts': [{'text': instructions}]},
        'contents': [{'role': 'user', 'parts': [{'text': prompt}]}],
        'generationConfig': {'responseMimeType': 'application/json', 'responseJsonSchema': schema.model_json_schema(),
                             'temperature': 0.2, 'maxOutputTokens': 4096},
    })
    try:
        parts = result['candidates'][0]['content']['parts']
        text = ''.join(part.get('text', '') for part in parts if not part.get('thought'))
        return schema.model_validate_json(text)
    except (KeyError, IndexError, TypeError, ValidationError) as exc:
        raise GeminiOutputError('Gemini chưa trả về dữ liệu hợp lệ. Hãy diễn đạt lại và thử lại.') from exc


def embed(api: httpx.Client, texts: list[str]) -> list[str]:
    content = [{'content': {'parts': [{'text': text}]}, 'outputDimensionality': VECTOR_SIZE} for text in texts]
    if len(content) == 1:
        rows = [request(api, f'{EMBEDDING_MODEL}:embedContent', content[0]).get('embedding', {})]
    else:
        model = f'models/{EMBEDDING_MODEL}'
        rows = request(api, f'{EMBEDDING_MODEL}:batchEmbedContents', {
            'requests': [{**item, 'model': model} for item in content],
        }).get('embeddings', [])
    vectors = [row.get('values', []) for row in rows]
    if len(vectors) != len(texts) or any(len(vector) != VECTOR_SIZE or not any(vector) or
                                       not all(isinstance(v, (float, int)) and math.isfinite(v) for v in vector)
                                       for vector in vectors):
        raise GeminiError('Embedding do Gemini trả về không hợp lệ.')
    return ['[' + ','.join(str(value) for value in vector) + ']' for vector in vectors]
