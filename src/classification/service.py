"""Specification v1: exact-label validation and provider-independent LLM inference."""
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / 'config/classification_v1'
PROMPT_VERSION = 'v1.3-draft'
LABELS = json.loads((CONFIG / 'labels.json').read_text(encoding='utf-8'))
JURISDICTIONS = ['Canada', 'BC', 'Ontario', 'Quebec', 'Alberta', 'US', 'California', 'Texas', 'EU', 'Netherlands', 'International']
TIME = ['latest', 'as_of', 'range', 'none']


def canonical(value, allowed):
    """Normalize case/whitespace only; never accept a partial label match."""
    if not isinstance(value, str):
        raise ValueError('Label must be a string')
    normalize = lambda x: re.sub(r'\s+', '_', x.strip()).casefold()
    lookup = {normalize(x): x for x in allowed}
    key = normalize(value)
    if key not in lookup:
        raise ValueError(f'Unknown label: {value!r}')
    return lookup[key]


def validate_result(value):
    fields = {'categories', 'tags', 'jurisdiction', 'time_intent', 'rationale'}
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError('Response must contain exactly the five specified fields')
    result = dict(value)
    for field in ('categories', 'tags'):
        if not isinstance(value[field], list):
            raise ValueError(f'{field} must be an array')
        result[field] = list(dict.fromkeys(canonical(x, LABELS[field]) for x in value[field]))
    result['jurisdiction'] = None if value['jurisdiction'] is None else canonical(value['jurisdiction'], JURISDICTIONS)
    result['time_intent'] = canonical(value['time_intent'], TIME)
    if not isinstance(value['rationale'], str) or not value['rationale'].strip():
        raise ValueError('A nonempty one-sentence rationale is required')
    result['rationale'] = value['rationale'].strip()
    return result


def response_schema():
    return {'type': 'object', 'additionalProperties': False,
            'required': ['categories', 'tags', 'jurisdiction', 'time_intent', 'rationale'],
            'properties': {
                'categories': {'type': 'array', 'items': {'type': 'string', 'enum': LABELS['categories']}},
                'tags': {'type': 'array', 'items': {'type': 'string', 'enum': LABELS['tags']}},
                'jurisdiction': {'type': ['string', 'null'], 'enum': JURISDICTIONS + [None]},
                'time_intent': {'type': 'string', 'enum': TIME},
                'rationale': {'type': 'string'}}}


def build_request(task, item):
    if task not in ('query', 'document'):
        raise ValueError('Task must be query or document')
    inherited = []
    if task == 'query':
        question = item['question']
        if not isinstance(question, str) or not question.strip():
            raise ValueError('Question is required')
        payload = {'question': question}
    else:
        inherited = [canonical(x, LABELS['categories']) for x in item['inherited_categories']]
        if not isinstance(item['title'], str) or not isinstance(item['raw_text'], str):
            raise ValueError('Document title and raw_text must be strings')
        # Preserve punctuation and spacing while bounding input to 800 words.
        words = list(re.finditer(r'\S+', item['raw_text']))
        excerpt = item['raw_text'] if len(words) <= 800 else item['raw_text'][:words[799].end()]
        payload = {'title': item['title'], 'text': excerpt, 'inherited_categories': inherited}
    prompt = (CONFIG / f'{task}_system_v1.txt').read_text(encoding='utf-8')
    prompt += '\n\n' + (CONFIG / 'tag_definitions_v1_1.txt').read_text(encoding='utf-8')
    return [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}]


def call_openai(messages):
    """Lazy import keeps preparation/evaluation usable without API dependencies."""
    from dotenv import load_dotenv
    from openai import OpenAI
    load_dotenv(ROOT / '.env')
    client = OpenAI(api_key=os.environ.get('OPENAI_API_KEY'),
                    base_url=os.environ.get('OPENAI_BASE_URL', 'https://api.openai.com/v1'),
                    timeout=45, max_retries=1)
    reply = client.chat.completions.create(
        model=os.environ.get('CLASSIFICATION_MODEL', 'gpt-4o-mini'), messages=messages,
        response_format={'type': 'json_schema', 'json_schema': {
            'name': 'classification', 'strict': True, 'schema': response_schema()}},
        temperature=0)
    choice = reply.choices[0]
    if choice.finish_reason != 'stop' or choice.message.refusal or not choice.message.content:
        raise ValueError('Model refused or returned an incomplete response')
    return json.loads(choice.message.content)


def classify(task, item, provider=call_openai):
    messages = build_request(task, item)
    result = validate_result(provider(messages))
    if task == 'document':
        defaults = [canonical(x, LABELS['categories']) for x in item['inherited_categories']]
        result['categories'] = list(dict.fromkeys(defaults + result['categories']))
    return {'id': item['id'], 'task': task, 'prompt_version': 'v1.2-draft' if task == 'query' else PROMPT_VERSION,
            'prompt_sha256': hashlib.sha256(messages[0]['content'].encode()).hexdigest(),
            'input_sha256': hashlib.sha256(messages[1]['content'].encode()).hexdigest(),
            'model': os.environ.get('CLASSIFICATION_MODEL', 'gpt-4o-mini'),
            'created_at': datetime.now(timezone.utc).isoformat(), 'result': result}
