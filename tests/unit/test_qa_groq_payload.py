import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from groq import AsyncGroq
from langchain_core.messages import HumanMessage, SystemMessage

from app.agents import llm_client as llm
from app.agents import qa_agent as qa

_real_checker = qa._grounding_feedback


@pytest.mark.parametrize('draft', [False, True])
@pytest.mark.parametrize('provider', ['groq', 'vilao'])
@pytest.mark.parametrize('effort', ['none', 'low', 'provider_default'])
def test_checker_http_payload_is_valid_json_mode_with_explicit_output_budget(monkeypatch, draft, provider, effort):
    """Exercise both OpenAI-compatible endpoints without network or real API keys."""
    monkeypatch.setattr(llm, '_groq_chats', {})
    monkeypatch.setattr(llm, '_vilao_chats', {})
    monkeypatch.setattr(llm, 'get_settings', lambda: SimpleNamespace(
        llm_provider=provider, groq_model='configured-groq-model', groq_api_key='synthetic-groq-key',
        vilao_model='configured-vilao-model', vilao_api_key='synthetic-vilao-key',
        vilao_qa_checker_reasoning_effort=effort))
    monkeypatch.setattr(qa, "get_settings", llm.get_settings)
    captured = []

    def handler(request):
        expected_url = ('https://api.vilao.ai/v1/chat/completions' if provider == 'vilao'
                        else 'https://api.groq.com/openai/v1/chat/completions')
        assert str(request.url) == expected_url
        assert request.headers['Authorization'] == f'Bearer synthetic-{provider}-key'
        payload = json.loads(request.content)
        captured.append(payload)
        if draft and len(captured) > 1:
            prompt = '\n'.join(m['content'] for m in payload['messages'] if m['role'] == 'system')
            assert 'Khi có proposal_check_format, legal_claims chỉ chứa các dòng A' in prompt
            assert 'conditions_preserved đặt ở proposal_claims[P], không đặt trong legal_claims' in prompt
            assert 'MỖI P trong statements phải có legal_claims kiểm riêng' not in prompt
        result = {'contract_facts_supported': True, 'supported': True, 'in_scope': True, 'issues': [], 'legal_claims': []}
        if draft and len(captured) > 1:
            task = json.loads(payload['messages'][-1]['content'].split('>', 1)[1].rsplit('<', 1)[0])
            result['statement_checks'] = {key: 'supported' for key in task['statements'] if key.startswith('A')}
            result['legal_claims'] = [{'claim_id': 'A1', 'source_id': 'L1', 'provision_ids': ['L1.1'], 'comparison': 'Synthetic evidence check.'}]
            result['proposal_claims'] = {'P1': {'conditions_preserved': True, 'claims': [
                {'source_id': 'L1', 'provision_ids': ['L1.1'], 'comparison': 'Synthetic draft check.'}]}}
            result['contract_facts_supported'] = True
        if payload['stream']:
            chunks = [
                {'choices': [{'index': 0, 'delta': {'role': 'assistant', 'content': json.dumps(result)}, 'finish_reason': None}]},
                {'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}]},
                {'choices': [], 'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}},
            ]
            return httpx.Response(200, text=''.join('data: ' + json.dumps(chunk) + '\n\n' for chunk in chunks) + 'data: [DONE]\n\n',
                                  headers={'Content-Type': 'text/event-stream'})
        return httpx.Response(200, json={'id': 'chatcmpl-test', 'object': 'chat.completion', 'created': 0,
            'model': payload['model'], 'choices': [{'index': 0, 'message': {
                'role': 'assistant', 'content': json.dumps(result)}, 'finish_reason': 'stop'}],
            'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}})

    async def run():
        client_factory = httpx.AsyncClient
        if provider == 'vilao':
            def mock_client(**kwargs):
                timeout = kwargs.get('timeout')
                if timeout is not None:
                    assert timeout.read in (120, 300)
                return client_factory(transport=httpx.MockTransport(handler))
            monkeypatch.setattr(httpx, 'AsyncClient', mock_client)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            base = llm.get_chat_model(provider, json_mode=True)
            if provider == 'groq':
                sdk = AsyncGroq(api_key=base.groq_api_key.get_secret_value(), http_client=http, max_retries=0)
                base.async_client = sdk.chat.completions
            base.callbacks = []
            reply = await base.ainvoke([SystemMessage(content='Return JSON only.'), HumanMessage(content='Synthetic test.')])
            assert reply.usage_metadata['total_tokens'] == 2
            assert reply.response_metadata['model_name'] == f'configured-{provider}-model'
            state = qa._qa_input('Thảo luận phương án sửa Điều 5.', 'synthetic', provider)
            result = {'answer': 'Chưa đủ căn cứ để kết luận.', 'proposals': []}
            if draft:
                state['_legal_context'] = '[L1] Điều 4. Quyền yêu cầu Tòa án.'
                state['_legal_provisions'] = {'L1.1': {'source_id': 'L1', 'path': 'law.D4.K1', 'text': 'Quyền yêu cầu Tòa án.'}}
                result = {'answer': 'Quyền yêu cầu Tòa án theo Điều 4 [L1].', 'cited_legal_sources': ['L1'],
                          'proposals': [{'revised_text': 'Điều 5. Giải quyết tranh chấp theo pháp luật.'}]}
            feedback = await _real_checker(result, state, False)
            assert not feedback
        normal, checker = captured
        assert 'max_completion_tokens' not in normal and 'max_tokens' not in normal
        assert normal.get('reasoning_effort') is None
        if provider == 'vilao' and effort != 'provider_default':
            assert checker['reasoning_effort'] == effort
        else:
            assert checker.get('reasoning_effort') is None
        budget_key = 'max_tokens' if provider == 'vilao' else 'max_completion_tokens'
        assert checker[budget_key] == (32768 if provider == "vilao" else 8192)
        assert ('max_completion_tokens' if provider == 'vilao' else 'max_tokens') not in checker
        if draft and provider == 'groq':
            fmt = checker['response_format']
            assert fmt['type'] == 'json_schema' and fmt['json_schema']['strict'] is True
            schema = fmt['json_schema']['schema']
            assert schema['additionalProperties'] is False
            assert schema['properties']['proposal_claims']['required'] == ['P1']
            assert schema['properties']['legal_claims']['items']['properties']['claim_id']['enum'] == ['A1', 'P1']
            assert 'anyOf' not in json.dumps(schema)
        elif provider == 'groq':
            assert checker['response_format'] == {'type': 'json_object'}
        else:
            assert 'response_format' not in checker
            assert 'do not echo' in checker['messages'][0]['content']
        expected_model = f'configured-{provider}-model'
        assert checker['model'] == expected_model and checker['stream'] is (provider == 'vilao')
        assert [m['role'] for m in checker['messages']] == (['system', 'system', 'user'] if provider == 'vilao' else ['system', 'user'])
        assert all(isinstance(m['content'], str) for m in checker['messages'])
        assert 'text_ref' not in checker['messages'][-2]['content']
        assert 'tools' not in checker and checker.get('reasoning_format') != 'raw'
        task = json.loads(checker['messages'][-1]['content'].split('>', 1)[1].rsplit('<', 1)[0])
        assert task['check_source_coverage'] is False
        assert task['legal_sources'] == state.get('_legal_context', '')
        assert task['provisions'] == state.get('_legal_provisions', {})
        assert task['statement_source_ids'] == ({'A1': ['L1'], 'P1': []} if draft else {'A1': []})
        assert task['source_provision_ids'] == ({'L1': ['L1.1']} if draft else {})
        assert 'không phải kết luận nguồn hỗ trợ' in '\n'.join(m['content'] for m in checker['messages'] if m['role'] == 'system')
        assert llm.get_chat_model(provider, json_mode=True) is base
        if provider == 'vilao':
            assert base.read_timeout_seconds == 120

    asyncio.run(run())
