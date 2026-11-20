"""Read-only lookup against a single configured OpenAI hotel knowledge base."""
import re

import aiohttp

DECLARATION = {
    'name': 'lookup_hotel_knowledge',
    'description': 'Look up approved hotel facts and policies. Submit only the topic, without guest details.',
    'parameters': {
        'type': 'OBJECT',
        'properties': {'topic': {'type': 'STRING'}},
        'required': ['topic'],
    },
}


def configured(key, store):
    return bool(key and re.fullmatch(r'vs_[A-Za-z0-9]+', store))


async def lookup(key, store, topic):
    if not isinstance(topic, str) or not 1 <= len(topic.strip()) <= 240:
        return {'status': 'unavailable'}
    if re.search(r'@|\d{4}', topic):
        return {'status': 'unavailable'}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as client:
            async with client.post(
                f'https://api.openai.com/v1/vector_stores/{store}/search',
                headers={'Authorization': f'Bearer {key}'},
                json={'query': topic.strip(), 'max_num_results': 3,
                      'ranking_options': {'score_threshold': 0.4}},
                allow_redirects=False,
            ) as response:
                if response.status != 200:
                    return {'status': 'unavailable'}
                result = await response.json()
        excerpts = [
            part['text'][:800]
            for row in result.get('data', [])[:3]
            for part in row.get('content', [])[:2]
            if part.get('type') == 'text' and isinstance(part.get('text'), str)
        ]
        return {'status': 'found', 'excerpts': excerpts} if excerpts else {'status': 'no_match'}
    except (aiohttp.ClientError, TimeoutError, ValueError, AttributeError, TypeError):
        return {'status': 'unavailable'}
