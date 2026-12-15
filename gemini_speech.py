"""Gemini speech for OpenAI Realtime text replies. No telephony credentials."""
import audioop
import base64
import io
import wave

from aiohttp import ClientSession, ClientTimeout

URL = 'https://generativelanguage.googleapis.com/v1beta/interactions'


def phone_audio(data):
    with wave.open(io.BytesIO(data), 'rb') as wav:
        rate = wav.getframerate()
        count = wav.getnframes()
        if (wav.getnchannels() != 1 or wav.getsampwidth() != 2 or
                not 8000 <= rate <= 48000 or not 0 < count <= 30 * rate):
            raise ValueError('Unsupported Gemini audio')
        pcm = wav.readframes(count)
        if len(pcm) != 2 * count:
            raise ValueError('Truncated Gemini audio')
    converted, _ = audioop.ratecv(pcm, 2, 1, rate, 8000, None)
    return audioop.lin2ulaw(converted, 2)


async def synthesize(text, key, voice):
    if not key or not text.strip() or len(text) > 800:
        raise ValueError('Invalid speech request')
    body = {
        'model': 'gemini-3.8-flash-tts', 'store': False,
        'input': [{'type': 'user_input', 'content': [{
            'type': 'text', 'text': text, 'annotations': [{
                'type': 'speech_metadata',
                'style': 'Warm, clear, conversational Tamil or Indian English. Natural phone pace.'
            }]
        }]}],
        'response_format': {'type': 'audio'},
        'generation_config': {'speech_config': [{'voice': voice}]}
    }
    async with ClientSession(timeout=ClientTimeout(total=15)) as http:
        async with http.post(URL, headers={'x-goog-api-key': key},
                             json=body, allow_redirects=False) as response:
            if response.status != 200:
                raise RuntimeError(f'Gemini speech HTTP {response.status}')
            result = await response.json()
    for step in reversed(result['steps']):
        if step['type'] == 'model_output':
            for part in step['content']:
                if part['type'] == 'audio':
                    return phone_audio(base64.b64decode(part['data'], validate=True))
    raise RuntimeError('No Gemini speech returned')
