import json
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from pydantic import ValidationError

from app.agents import llm_client, risk_flagger as rf
from app.core.settings import Settings


@pytest.mark.parametrize('provider, effort, budget, expected', [
    ('vilao', 'none', 65536, {'reasoning_effort': 'none', 'max_completion_tokens': 65536}),
    ('vilao', 'low', 16384, {'reasoning_effort': 'low', 'max_completion_tokens': 16384}),
    ('vilao', 'provider_default', 0, {}),
    ('gemini', 'none', 65536, {}),
    ('groq', 'none', 65536, {}),
])
def test_judge_uses_configured_options_in_both_passes_only_for_supported_adapter(monkeypatch, provider, effort, budget, expected):
    settings = SimpleNamespace(llm_provider=provider, vilao_judge_reasoning_effort=effort, vilao_judge_max_tokens=budget)
    monkeypatch.setattr(rf, 'get_settings', lambda: settings)
    calls = []

    def chat(prompt, **kwargs):
        calls.append(kwargs)
        return json.dumps({'severity': 'ok', 'loai': 'khong_co', 'issue': '', 'findings': []})

    monkeypatch.setattr(rf, 'chat_completion', chat)
    body = 'Hai bên thực hiện đúng pháp luật.'
    docs = [Document(page_content='Quy định đã cung cấp.', metadata={'path': 'law.D1'})]
    result = rf._judge('Nguyên văn và nguồn.', 'configured', '1', verify_rule=True,
                       clause_text=body, contract_text=body, legal_docs=docs)
    assert result['_semantic_review'] is True
    assert calls == [{'provider': 'configured', 'json_mode': True, **expected}] * 2


def test_judge_settings_validate_options_and_do_not_fix_the_model():
    settings = Settings(_env_file=None, vilao_model='chosen-by-user/model',
                        vilao_judge_reasoning_effort='provider_default', vilao_judge_max_tokens=0)
    assert settings.vilao_model == 'chosen-by-user/model'
    assert settings.vilao_judge_reasoning_effort == 'provider_default' and settings.vilao_judge_max_tokens == 0
    assert Settings.model_fields['vilao_judge_reasoning_effort'].default == 'none'
    assert Settings.model_fields['vilao_judge_max_tokens'].default == 65536


@pytest.mark.parametrize('invalid', [
    {'vilao_judge_reasoning_effort': 'unsupported-value'}, {'vilao_judge_max_tokens': -1},
])
def test_invalid_judge_options_fail_configuration_validation(invalid):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **invalid)


def test_completion_preserves_effort_and_budget_through_key_rotation(monkeypatch):
    options = []

    def factory(provider, **kwargs):
        options.append(kwargs)

        def invoke(prompt):
            if len(options) == 1:
                raise RuntimeError('simulated key rotation')
            return AIMessage(content='{"ok":true}')

        return SimpleNamespace(invoke=invoke)

    monkeypatch.setattr(llm_client, 'get_chat_model', factory)
    monkeypatch.setattr(llm_client, 'active_api_key', lambda: 'test-placeholder')
    monkeypatch.setattr(llm_client, 'rotate_api_key_on_key_failure', lambda *args: len(options) == 1)
    result = llm_client.chat_completion('Synthetic request.', 'configured', json_mode=True,
                                        reasoning_effort='none', max_completion_tokens=65536)
    assert result == '{"ok":true}'
    assert options == [{'json_mode': True, 'reasoning_effort': 'none', 'max_completion_tokens': 65536}] * 2
