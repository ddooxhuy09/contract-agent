import json

import pytest

from app.agents import clause_parser
from app.core.settings import get_settings


@pytest.mark.parametrize('provider,effort,budget,expected', [
    ('vilao', 'none', 65536, {'reasoning_effort': 'none', 'max_completion_tokens': 65536}),
    ('vilao', 'high', 16384, {'reasoning_effort': 'high', 'max_completion_tokens': 16384}),
    ('vilao', 'provider_default', 0, {}),
    ('groq', 'none', 65536, {}),
    ('gemini', 'none', 65536, {}),
])
def test_extraction_options_survive_retry_without_fixing_model(monkeypatch, provider, effort, budget, expected):
    settings = get_settings().model_copy(update={
        'llm_provider': provider, 'vilao_model': 'user-selected-model',
        'vilao_extraction_reasoning_effort': effort, 'vilao_extraction_max_tokens': budget,
    })
    monkeypatch.setattr(clause_parser, 'get_settings', lambda: settings)
    calls = []

    def chat(prompt, **kwargs):
        calls.append((prompt, kwargs))
        return 'invalid JSON' if len(calls) == 1 else json.dumps({'contract_type': 'Hợp đồng lao động'})

    monkeypatch.setattr(clause_parser, 'chat_completion', chat)
    result = clause_parser._extract_with_llm('Nguyên văn hợp đồng.', 'test', provider)
    assert result == {'contract_type': 'Hợp đồng lao động'}
    assert len(calls) == 2 and calls[0] == calls[1]
    assert calls[0][1] == {'provider': provider, **expected}
    assert 'Nguyên văn hợp đồng.' in calls[0][0]
