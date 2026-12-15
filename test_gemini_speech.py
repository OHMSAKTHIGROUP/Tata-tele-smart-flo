import asyncio
import base64
import io
import wave
from unittest.mock import patch

from aiohttp import WSServerHandshakeError
import gemini_speech
import test_server


class Hybrid(test_server.unittest.IsolatedAsyncioTestCase):
    asyncSetUp = test_server.Tests.asyncSetUp
    asyncTearDown = test_server.Tests.asyncTearDown

    async def open_hybrid(self):
        self.settings.voice_provider = 'openai_gemini'
        return await self.client.ws_connect('/voice/stream', headers={
            'Authorization': 'Bearer ' + test_server.STREAM})

    async def test_missing_key(self):
        with self.assertRaises(WSServerHandshakeError) as error:
            await self.open_hybrid()
        self.assertEqual(error.exception.status, 503)
        self.assertEqual(self.opened, 0)

    def test_conversion(self):
        buf = io.BytesIO()
        with wave.open(buf, 'wb') as wav:
            wav.setparams((1, 2, 24000, 0, 'NONE', ''))
            wav.writeframes(bytes(48000))
        self.assertEqual(gemini_speech.phone_audio(buf.getvalue()), b'\xff' * 8000)

    async def test_tamil_interruption(self):
        self.settings.gemini_key = 'test'
        ws = await self.open_hybrid()
        await ws.send_json({'event':'start','start':{'streamSid':'test','mediaFormat':{
            'encoding':'audio/x-mulaw','sampleRate':8000}}})
        config = await asyncio.wait_for(self.ai.sent.get(), 2)
        self.assertEqual(config['session']['output_modalities'], ['text'])
        await self.ai.incoming.put({'type':'session.updated'})
        await asyncio.wait_for(self.ai.sent.get(), 2)
        with patch.object(gemini_speech, 'synthesize', return_value=b'\xff'*8000) as mock:
            await self.ai.incoming.put({'type':'response.created','response':{'id':'one'}})
            await self.ai.incoming.put({'type':'response.done','response':{
                'id':'one','status':'completed','output':[{'type':'message','content':[
                    {'type':'output_text','text':'வணக்கம்'}]}]}})
            frame = await ws.receive_json(timeout=2)
            mock.assert_awaited_once_with('வணக்கம்', 'test', 'Kore')
            self.assertEqual(len(base64.b64decode(frame['media']['payload'])), 800)
            self.assertEqual((await ws.receive_json(timeout=2))['event'], 'mark')
            await self.ai.incoming.put({'type':'input_audio_buffer.speech_started'})
            self.assertEqual((await ws.receive_json(timeout=2))['event'], 'clear')
            with self.assertRaises(asyncio.TimeoutError):
                await asyncio.wait_for(ws.receive_json(), .18)
        await ws.close()
