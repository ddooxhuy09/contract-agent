import asyncio
import json

import httpx
import pytest
from langchain_core.messages import AIMessageChunk, HumanMessage

from app.agents import llm_client as llm


def test_vilao_stream_delivers_prose_before_http_response_finishes(monkeypatch):
    async def run():
        received = asyncio.Event()

        class Body(httpx.AsyncByteStream):
            async def __aiter__(self):
                for text in ['{"answer":"Có.', ' Giải thích sau.","proposals":[]}']:
                    data = {"choices": [{"delta": {"content": text}}]}
                    yield ("data: " + json.dumps(data) + "\n\n").encode()
                    await asyncio.wait_for(received.wait(), 2)
                yield b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n'
                yield b'data: {"choices":[],"usage":{"prompt_tokens":3,"completion_tokens":4,"total_tokens":7}}\n\n'
                yield b'data: [DONE]\n\n'

        def handler(request):
            payload = json.loads(request.content)
            assert payload['stream'] is True
            assert 'response_format' not in payload
            assert 'do not echo' in payload['messages'][0]['content']
            assert payload['stream_options'] == {'include_usage': True}
            return httpx.Response(200, stream=Body())

        factory = httpx.AsyncClient
        monkeypatch.setattr(httpx, 'AsyncClient', lambda **kw: factory(transport=httpx.MockTransport(handler)))
        model = llm.VilaoChatModel(model='synthetic', api_key='synthetic-key', json_mode=True)
        partials = []

        def publish(partial):
            partials.append(partial)
            received.set()

        result = await llm.ainvoke_masked(model, [HumanMessage(content='Câu hỏi giả lập')], on_partial_json=publish)
        assert partials[0]['answer'] == 'Có.'
        assert json.loads(result)['answer'] == 'Có. Giải thích sau.'

    asyncio.run(run())


def test_partial_json_stream_preserves_escapes_unicode_and_masking():
    class Model:
        async def astream(self, messages):
            assert '0912345678' not in '\n'.join(m.content for m in messages)
            payload = json.dumps({'answer': 'Có. Gọi [SDT_1].\nTên "A" và 😀.'})
            for char in payload:
                yield AIMessageChunk(content=char)

    partials = []
    result = asyncio.run(llm.ainvoke_masked(Model(), [HumanMessage(content='SĐT 0912345678')],
                                          on_partial_json=partials.append))
    assert partials[-1]['answer'] == json.loads(result)['answer'] == 'Có. Gọi 0912345678.\nTên "A" và 😀.'
    assert all(json.dumps(item, ensure_ascii=False).encode('utf-8') for item in partials)
    assert all('needs_clarification' not in item.get('answer', '') for item in partials)


def test_stream_error_keeps_partial_out_of_final_result():
    class Model:
        async def astream(self, messages):
            yield AIMessageChunk(content='{"answer":"Bản nháp')
            raise httpx.ReadError('Synthetic disconnect')

    partials = []
    with pytest.raises(httpx.ReadError):
        asyncio.run(llm.ainvoke_masked(Model(), [HumanMessage(content='Test')], on_partial_json=partials.append))
    assert partials == [{'answer': 'Bản nháp'}]
