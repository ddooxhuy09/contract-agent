import asyncio
import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.agents import qa_agent as qa
from app.core.settings import Settings

_checker = qa._grounding_feedback


@pytest.mark.parametrize('provider', ['vilao', 'groq', 'gemini'])
@pytest.mark.parametrize('effort', ['none', 'low', 'provider_default'])
def test_checker_effort_uses_configuration_without_changing_other_calls(monkeypatch, provider, effort, checker_review):
    settings = SimpleNamespace(llm_provider=provider, vilao_qa_checker_reasoning_effort=effort)
    monkeypatch.setattr(qa, 'get_settings', lambda: settings)
    calls = []

    def model(selected_provider, **options):
        calls.append((selected_provider, options))
        return object()

    async def invoke(*args):
        return json.dumps(checker_review({'contract_facts_supported': True, 'supported': True, 'in_scope': True, 'issues': [], 'legal_claims': []}, args[-1]))

    monkeypatch.setattr(qa, 'get_chat_model', model)
    monkeypatch.setattr(qa, 'ainvoke_masked', invoke)
    state = qa._qa_input('Kiểm chứng theo nguồn đã cung cấp.', 'synthetic', 'user-selected-provider')
    assert not asyncio.run(_checker({'answer': 'Chưa đủ căn cứ.'}, state, False))
    expected = {'json_mode': True, 'response_schema': None, 'max_completion_tokens': 8192}
    if provider == 'vilao':
        expected.update(max_completion_tokens=32768, read_timeout_seconds=300, stream=True)
        if effort != 'provider_default':
            expected['reasoning_effort'] = effort
    assert calls == [('user-selected-provider', expected)]


def test_checker_setting_is_validated_and_model_remains_user_configurable():
    settings = Settings(_env_file=None, vilao_model='chosen-by-user/model',
                        vilao_qa_checker_reasoning_effort='provider_default')
    assert settings.vilao_model == 'chosen-by-user/model'
    assert settings.vilao_qa_checker_reasoning_effort == 'provider_default'
    assert Settings.model_fields['vilao_qa_checker_reasoning_effort'].default == 'none'
    with pytest.raises(ValidationError):
        Settings(_env_file=None, vilao_qa_checker_reasoning_effort='unsupported-effort')


@pytest.fixture
def stub_general_qa_planner():
    """Exercise the real planner with a fake provider in this module."""


@pytest.mark.parametrize('provider', ['vilao', 'groq', 'gemini'])
@pytest.mark.parametrize('effort', ['none', 'low', 'provider_default'])
def test_planner_effort_preserves_user_provider_and_full_task(monkeypatch, provider, effort):
    settings = SimpleNamespace(llm_provider=provider, vilao_qa_planner_reasoning_effort=effort)
    monkeypatch.setattr(qa, 'get_settings', lambda: settings)
    calls = []

    def complete(prompt, selected, **options):
        calls.append((prompt, selected, options))
        return json.dumps({'instrument_names': ['Luật Thương mại'], 'query': 'giao hàng'})

    monkeypatch.setattr(qa, 'chat_completion', complete)
    assert qa._general_legal_query('Đề xuất sửa thời hạn giao hàng?', 'user-selected')['query'] == 'giao hàng'
    prompt, selected, options = calls[0]
    assert 'Đề xuất sửa thời hạn giao hàng?' in prompt
    assert selected == 'user-selected'
    assert options == {'json_mode': True, **({'reasoning_effort': effort}
                       if provider == 'vilao' and effort != 'provider_default' else {})}


@pytest.mark.parametrize('provider', ['vilao', 'groq', 'gemini'])
@pytest.mark.parametrize('effort', ['none', 'low', 'provider_default'])
def test_generation_effort_preserves_independent_check(monkeypatch, provider, effort):
    settings = SimpleNamespace(llm_provider=provider, vilao_qa_generation_reasoning_effort=effort)
    monkeypatch.setattr(qa, 'get_settings', lambda: settings)
    calls, checks = [], []

    def model(selected, **options):
        calls.append((selected, options))
        return object()

    async def invoke(*args):
        return json.dumps({'needs_clarification': True, 'clarification_question': 'Thời hạn nào?',
                           'answer': '', 'proposals': []})

    async def check(result, state, coverage=True):
        checks.append(result)
        return ''

    monkeypatch.setattr(qa, 'get_chat_model', model)
    monkeypatch.setattr(qa, 'ainvoke_masked', invoke)
    monkeypatch.setattr(qa, '_grounding_feedback', check)
    state = qa._qa_input('Đề xuất sửa thời hạn giao hàng?', 'synthetic', 'user-selected')
    state.update(_has_context=True, _contract_context='Điều 1. Giao hàng theo lịch thỏa thuận.')
    asyncio.run(qa._generate_node(state))
    expected = {'json_mode': True}
    if provider == 'vilao':
        expected['stream'] = True
        if effort != 'provider_default':
            expected['reasoning_effort'] = effort
    assert calls == [('user-selected', expected)]
    assert len(checks) == 1


@pytest.mark.parametrize('stage', ['planner', 'generation'])
def test_stage_effort_is_validated_without_pinning_model(stage):
    field = 'vilao_qa_' + stage + '_reasoning_effort'
    settings = Settings(_env_file=None, vilao_model='user/other-model', **{field: 'provider_default'})
    assert settings.vilao_model == 'user/other-model'
    assert getattr(settings, field) == 'provider_default'
    assert Settings.model_fields[field].default == 'none'
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: 'unsupported-effort'})
