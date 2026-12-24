"""LLM client 429 backoff helper."""

import app.agents.llm_client as llm
from app.agents.llm_client import _retry_delay_seconds, resolve_provider
from app.core.settings import Settings
from types import SimpleNamespace
import json
import asyncio
import httpx

import pytest
from langchain_core.messages import HumanMessage, SystemMessage


def test_vilao_reports_reasoning_size_without_retaining_reasoning():
    model = llm.VilaoChatModel(model='synthetic', api_key='synthetic-key')
    response = httpx.Response(200, request=httpx.Request('POST', 'https://example.test'), json={
        'choices': [{'message': {'content': '{"ok":true}', 'reasoning_content': 'PRIVATE_REASONING'},
                     'finish_reason': 'stop'}],
        'usage': {'prompt_tokens': 10, 'completion_tokens': 20, 'total_tokens': 30,
                  'completion_tokens_details': {'reasoning_tokens': 15}},
    })
    message = model._result(response).generations[0].message
    assert message.response_metadata['reasoning_chars'] == len('PRIVATE_REASONING')
    assert message.response_metadata['token_usage']['completion_tokens_details']['reasoning_tokens'] == 15
    assert 'PRIVATE_REASONING' not in message.model_dump_json()


def test_vilao_stream_reports_timing_and_usage_without_reasoning_content(monkeypatch):
    model = llm.VilaoChatModel(model='synthetic', api_key='synthetic-key')
    chunks = [
        {'choices': [{'delta': {'reasoning_content': 'PRIVATE_REASONING'}}]},
        {'choices': [{'delta': {'content': '{"ok":true}'}}]},
        {'choices': [{'delta': {}, 'finish_reason': 'stop'}]},
        {'choices': [], 'usage': {'prompt_tokens': 10, 'completion_tokens': 20, 'total_tokens': 30,
                                 'completion_tokens_details': {'reasoning_tokens': 15}}},
    ]
    def handler(request):
        assert json.loads(request.content)['stream'] is True
        return httpx.Response(200, text=''.join('data: ' + json.dumps(chunk) + '\n\n' for chunk in chunks) + 'data: [DONE]\n\n')
    factory = httpx.AsyncClient
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: factory(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(llm, 'get_settings', lambda: SimpleNamespace(llm_provider='vilao'))
    monkeypatch.setattr(llm, '_vilao_chats', {True: model})
    async def run():
        # LangChain assembles the full verdict before ainvoke returns.
        bound = llm.get_chat_model('standard', json_mode=True, stream=True)
        assert llm.get_chat_model('standard', json_mode=True) is model
        return await bound.ainvoke([HumanMessage(content='Synthetic request')])
    message = asyncio.run(run())
    assert message.content == '{"ok":true}'
    assert message.response_metadata['reasoning_chars'] == len('PRIVATE_REASONING')
    assert 0 <= message.response_metadata['first_reasoning_ms'] <= message.response_metadata['first_content_ms']
    assert message.response_metadata['token_usage']['completion_tokens_details']['reasoning_tokens'] == 15
    assert message.usage_metadata['total_tokens'] == 30
    assert 'PRIVATE_REASONING' not in message.model_dump_json()


@pytest.mark.parametrize('streaming', [False, True])
def test_vilao_async_json_preserves_instructions_without_gateway_format_echo(monkeypatch, streaming):
    model = llm.VilaoChatModel(model='synthetic', api_key='synthetic-key', json_mode=True)
    messages = [SystemMessage(content='Task schema: answer and sources.'), HumanMessage(content='Question data.')]

    def handler(request):
        payload = json.loads(request.content)
        assert 'response_format' not in payload
        assert payload['messages'][1:] == [
            {'role': 'system', 'content': 'Task schema: answer and sources.'},
            {'role': 'user', 'content': 'Question data.'}]
        assert 'do not echo' in payload['messages'][0]['content']
        if streaming:
            return httpx.Response(200, text='data: ' + json.dumps({'choices': [{'delta': {'content': '{"answer":"ok"}'}}]}) + '\n\ndata: [DONE]\n\n')
        return httpx.Response(200, json={'choices': [{'message': {'content': '{"answer":"ok"}'}, 'finish_reason': 'stop'}]})

    factory = httpx.AsyncClient
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: factory(transport=httpx.MockTransport(handler)))

    async def run():
        if streaming:
            return ''.join([chunk.message.content async for chunk in model._astream(messages)])
        return (await model._agenerate(messages)).generations[0].message.content

    assert asyncio.run(run()) == '{"answer":"ok"}'


def test_vilao_settings_from_environment(monkeypatch):
    monkeypatch.delenv('LLM_PROVIDER', raising=False)
    monkeypatch.delenv('VILAO_MODEL', raising=False)
    monkeypatch.setenv('VILAO_API_KEY', 'synthetic-vilao-key')
    settings = Settings(_env_file=None)
    assert settings.llm_provider == 'vilao'
    assert settings.vilao_model == 'chib/deepseek-v4.1-flash'
    assert settings.vilao_api_key == 'synthetic-vilao-key'


def test_vilao_requires_its_own_key(monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY', 'synthetic-groq-key')
    monkeypatch.setattr(llm, '_vilao_chats', {})
    monkeypatch.setattr(llm, 'get_settings', lambda: SimpleNamespace(
        llm_provider='vilao', vilao_model='chib/deepseek-v4.1-flash', vilao_api_key=''))
    with pytest.raises(ValueError, match='VILAO_API_KEY'):
        llm.get_chat_model()


@pytest.mark.parametrize('json_mode', [False, True])
@pytest.mark.parametrize('reasoning_effort', [None, 'low'])
def test_vilao_sync_completion_uses_configured_endpoint(monkeypatch, json_mode, reasoning_effort):
    settings = SimpleNamespace(llm_provider='vilao', vilao_api_key='synthetic-vilao-key',
                               vilao_model='configured-judge-model', gemini_api_keys=[])
    monkeypatch.setattr(llm, '_vilao_chats', {})
    monkeypatch.setattr(llm, 'get_settings', lambda: settings)

    def handler(request):
        assert str(request.url) == 'https://api.vilao.ai/v1/chat/completions'
        assert request.headers['Authorization'] == 'Bearer synthetic-vilao-key'
        payload = json.loads(request.content)
        assert payload['model'] == settings.vilao_model
        assert payload.get('reasoning_effort') == reasoning_effort
        assert payload['messages'][-1] == {'role': 'user', 'content': 'Return JSON.'}
        if json_mode:
            assert len(payload['messages']) == 2
            assert payload['messages'][0]['role'] == 'system'
            assert 'transport configuration, not the answer schema' in payload['messages'][0]['content']
        else:
            assert len(payload['messages']) == 1
        assert payload.get('response_format') is None
        return httpx.Response(200, json={'id': 'chatcmpl-test', 'object': 'chat.completion',
            'created': 0, 'model': settings.vilao_model, 'choices': [{'index': 0,
                'message': {'role': 'assistant', 'content': '{"ok":true}'}, 'finish_reason': 'stop'}]})

    client_factory = httpx.Client
    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: client_factory(transport=httpx.MockTransport(handler)))
    base = llm.get_chat_model(json_mode=json_mode)
    base.callbacks = []
    assert llm.chat_completion('Return JSON.', json_mode=json_mode, reasoning_effort=reasoning_effort) == '{"ok":true}'
    assert llm.get_chat_model(json_mode=json_mode) is base
    assert llm.get_providers()['gemini']['label'] == f'Vilao {settings.vilao_model}'
    assert llm.get_providers()['gemini']['model'] == settings.vilao_model
    assert llm.rotate_api_key_on_key_failure(Exception('429 requests per day limit exceeded')) is False


@pytest.mark.parametrize('status, expected_calls', [(400, 1), (429, 3)])
def test_vilao_http_errors_keep_existing_retry_limit(monkeypatch, status, expected_calls):
    monkeypatch.setattr(llm, '_vilao_chats', {})
    monkeypatch.setattr(llm, 'get_settings', lambda: SimpleNamespace(
        llm_provider='vilao', vilao_model='chib/deepseek-v4.1-flash',
        vilao_api_key='synthetic-vilao-key', gemini_api_keys=[]))
    calls, sleeps = [], []

    def handler(request):
        calls.append(request)
        return httpx.Response(status, json={'error': {'message': 'Synthetic error'}})

    client_factory = httpx.Client
    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: client_factory(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(llm.time, 'sleep', sleeps.append)
    llm.get_chat_model().callbacks = []
    with pytest.raises(httpx.HTTPStatusError):
        llm.chat_completion('Return JSON.')
    assert len(calls) == expected_calls
    assert len(sleeps) == expected_calls - 1


@pytest.mark.parametrize("json_mode", [False, True])
@pytest.mark.parametrize('reasoning_effort', [None, 'low'])
def test_chat_completion_preserves_json_mode_on_key_rotation(monkeypatch, json_mode, reasoning_effort):
    modes = []
    invocations = []
    options = []

    class Model:
        def invoke(self, prompt):
            invocations.append(prompt)
            if len(invocations) == 1:
                raise RuntimeError("temporary key failure")
            return SimpleNamespace(content='{"severity":"ok"}')

    def get_model(provider, **kwargs):
        modes.append(kwargs["json_mode"])
        options.append(kwargs)
        return Model()

    monkeypatch.setattr(llm, "get_chat_model", get_model)
    monkeypatch.setattr(llm, "active_api_key", lambda: "test-key")
    monkeypatch.setattr(llm, "rotate_api_key_on_key_failure", lambda *args: True)
    assert llm.chat_completion("Return JSON", json_mode=json_mode, reasoning_effort=reasoning_effort) == '{"severity":"ok"}'
    assert modes == [json_mode, json_mode] and len(invocations) == 2
    expected = {'json_mode': json_mode}
    if reasoning_effort is not None:
        expected['reasoning_effort'] = reasoning_effort
    assert options == [expected, expected]


@pytest.mark.parametrize('provider', ['groq', 'gemini'])
def test_judge_reasoning_option_uses_existing_provider_capabilities(monkeypatch, provider):
    base = object()
    monkeypatch.setattr(llm, 'get_settings', lambda: SimpleNamespace(llm_provider=provider))
    monkeypatch.setattr(llm, '_groq_model', lambda json_mode: base)
    monkeypatch.setattr(llm, '_gemini_chat_json', base)
    assert llm.get_chat_model(json_mode=True, reasoning_effort='low') is base


def test_retry_delay_parses_seconds():
    err = Exception(
        "429 RESOURCE_EXHAUSTED. Please retry in 28.626842876s. retryDelay: 28s"
    )
    d = _retry_delay_seconds(err)
    assert d is not None
    assert 28 <= d <= 30


def test_retry_delay_none_for_other_errors():
    assert _retry_delay_seconds(Exception("connection reset")) is None


def test_resolve_provider_maps_public_alias():
    assert resolve_provider("standard") == "gemini"
    assert resolve_provider("Chuẩn") == "gemini"
    assert resolve_provider("gemini") == "gemini"
    assert resolve_provider(None) == "gemini"
    assert resolve_provider("unknown") == "gemini"


class _Keys:
    def __init__(self, keys):
        self.gemini_api_keys = keys


def test_daily_quota_detected_and_per_minute_not():
    per_day = Exception(
        "429 RESOURCE_EXHAUSTED. Quota exceeded for metric: generate_content_free_tier_requests, "
        "limit: 20 ... Generate content requests per day limit exceeded on Free Tier. "
        "Please retry in 4h46m51s."
    )
    per_minute = Exception(
        "429 RESOURCE_EXHAUSTED. Generate content requests per minute limit exceeded on Free Tier. "
        "Please retry in 50.9s."
    )
    assert llm._is_daily_quota(per_day) is True
    assert llm._is_daily_quota(per_minute) is False
    assert llm._is_daily_quota(Exception("connection reset")) is False


def test_rotates_to_next_key_on_daily_quota(monkeypatch):
    per_day = Exception("429 RESOURCE_EXHAUSTED: requests per day limit exceeded on Free Tier")
    monkeypatch.setattr(llm, "get_settings", lambda: _Keys(["k1", "k2", "k3"]))
    monkeypatch.setattr(llm, "_key_index", 0)
    monkeypatch.setattr(llm, "_gemini_chat", object())
    assert llm.active_api_key() == "k1"
    assert llm.rotate_api_key_on_key_failure(per_day) is True
    assert llm.active_api_key() == "k2"
    assert llm._gemini_chat is None  # cached client dropped so the new key is used
    assert llm.rotate_api_key_on_key_failure(per_day) is True
    assert llm.active_api_key() == "k3"
    # Last key: nothing left to switch to.
    assert llm.rotate_api_key_on_key_failure(per_day) is False


def test_no_rotation_for_per_minute_limit(monkeypatch):
    monkeypatch.setattr(llm, "get_settings", lambda: _Keys(["k1", "k2"]))
    monkeypatch.setattr(llm, "_key_index", 0)
    assert llm.rotate_api_key_on_key_failure(Exception("429 requests per minute limit exceeded")) is False
    assert llm.active_api_key() == "k1"


def test_active_api_key_empty_without_configuration(monkeypatch):
    monkeypatch.setattr(llm, "get_settings", lambda: _Keys([]))
    assert llm.active_api_key() == ""


def test_settings_collects_numbered_keys(monkeypatch):
    for name, value in (("GEMINI_API_KEY", ""), ("GEMINI_API_KEY_1", "a"),
                        ("GEMINI_API_KEY_2", "b"), ("GEMINI_API_KEY_3", "a")):
        monkeypatch.setenv(name, value)
    assert Settings(_env_file=None).gemini_api_keys == ["a", "b"]


def test_rotates_when_key_has_no_access_to_the_model(monkeypatch):
    # A key from a project created after the model was closed to new users.
    not_found = Exception(
        "404 models/gemini-2.5-flash is no longer available to new users. "
        "Please update your code to use models/gemini-3.8-flash"
    )
    monkeypatch.setattr(llm, "get_settings", lambda: _Keys(["k1", "k2"]))
    monkeypatch.setattr(llm, "_key_index", 0)
    assert llm._is_model_unavailable(not_found) is True
    assert llm._is_model_unavailable(Exception("404 contract not found")) is False
    assert llm.rotate_api_key_on_key_failure(not_found) is True
    assert llm.active_api_key() == "k2"


def test_retry_delay_ignores_errors_that_only_contain_the_word_generate():
    # "generateContent" holds the letters "rate"; a 404 must not be treated as a rate limit.
    err = Exception("404 models/x is not supported for generateContent. Call ListModels.")
    assert _retry_delay_seconds(err) is None
    assert _retry_delay_seconds(Exception("rate limit hit")) is not None


def test_concurrent_key_failures_move_only_one_key(monkeypatch):
    per_day = Exception("429 RESOURCE_EXHAUSTED: requests per day limit exceeded")
    monkeypatch.setattr(llm, "get_settings", lambda: _Keys(["k1", "k2", "k3"]))
    monkeypatch.setattr(llm, "_key_index", 0)
    # Two threads both failed on k1: the second must reuse the switch, not skip k2.
    assert llm.rotate_api_key_on_key_failure(per_day, "k1") is True
    assert llm.rotate_api_key_on_key_failure(per_day, "k1") is True
    assert llm.active_api_key() == "k2"
    # A failure of the key now in use does advance.
    assert llm.rotate_api_key_on_key_failure(per_day, "k2") is True
    assert llm.active_api_key() == "k3"


def test_chat_completion_fails_fast_when_daily_quota_has_no_other_key(monkeypatch):
    per_day = Exception("429 RESOURCE_EXHAUSTED: requests per day limit exceeded. Please retry in 5h.")
    calls, sleeps = [], []

    class _Model:
        def invoke(self, prompt):
            calls.append(prompt)
            raise per_day

    monkeypatch.setattr(llm, "get_settings", lambda: _Keys(["only-key"]))
    monkeypatch.setattr(llm, "_key_index", 0)
    monkeypatch.setattr(llm, "get_chat_model", lambda provider="gemini", **kw: _Model())
    monkeypatch.setattr(llm.time, "sleep", sleeps.append)
    try:
        llm.chat_completion("hi")
    except Exception as e:
        assert e is per_day
    assert len(calls) == 1 and sleeps == []
