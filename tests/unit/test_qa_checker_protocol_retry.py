import asyncio
import copy
import json

import pytest

from app.agents import qa_agent as qa


@pytest.mark.parametrize('code, expected_generations', [
    ('checker_invalid_json', 1),
    ('checker_coverage_schema', 1),
    ('checker_unsupported', 2),
])
@pytest.mark.parametrize('always_fail', [False, True])
def test_checker_protocol_retry_reuses_draft_but_never_skips_verification(
    monkeypatch, code, expected_generations, always_fail,
):
    state = qa._qa_input('Quyền này áp dụng thế nào?', 'protocol-test', 'user-selected')
    state.update(_has_context=True, _general_question=True,
                 _legal_context='[L1] Quyền này được thực hiện khi đủ điều kiện.',
                 _legal_evidence=[{'article': 7, 'quote': 'Quyền này được thực hiện khi đủ điều kiện.',
                                   'deep_link': 'https://example.test/rule'}],
                 _legal_provisions={'L1.1': {'source_id': 'L1', 'text': 'Quyền này được thực hiện khi đủ điều kiện.'}})
    generations, checks = [], []
    draft = {'answer': 'Quyền này được thực hiện khi đủ điều kiện [L1].', 'needs_clarification': False,
             'cited_clauses': [], 'cited_legal_sources': ['L1'], 'proposals': []}

    async def generate(*args):
        generations.append(True)
        return json.dumps(draft)

    async def check(result, checker_state, *args):
        checks.append(copy.deepcopy(result))
        assert checker_state['_legal_context'] == state['_legal_context']
        assert checker_state['_legal_provisions'] == state['_legal_provisions']
        return qa._reject_grounding(code, 'Result needs checking.') if len(checks) == 1 or always_fail else ''

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', generate)
    monkeypatch.setattr(qa, '_grounding_feedback', check)

    async def run():
        first = await qa._generate_node(state)
        assert first['_parse_ok'] is False and 'messages' not in first
        state.update(first)
        assert qa._route_after_generate(state) == 'generate'
        second = await qa._generate_node(state)
        assert second['_parse_ok'] is not always_fail
        if always_fail:
            assert 'messages' not in second
            state.update(second)
            assert qa._route_after_generate(state) == 'finalize'
        else:
            assert second['messages']
        assert second['generate_attempts'] == 2

    asyncio.run(run())
    assert len(generations) == expected_generations and len(checks) == 2
    assert checks[0] == checks[1] == draft


def test_new_question_cannot_reuse_a_previous_checker_draft():
    state = qa._qa_input('Một câu hỏi mới.', 'protocol-test', 'user-selected')
    assert not state.get('_failure_code') and not state.get('_rejected_draft')


def test_answer_citation_error_is_not_reported_as_a_proposal_error(monkeypatch):
    state = qa._qa_input('Giải thích Điều 4 theo nguồn.', 'protocol-test', 'user-selected',
                         context={'version_id': 'protocol-test:original', 'thread_id': 'private-thread'})
    state.update(_has_context=True, _contract_context='Điều 4. Quyền của các bên.',
                 _valid_clause_numbers=['4'], _legal_context='[L1] Điều 7. Một quy định.',
                 _legal_evidence=[{'article': 7, 'quote': 'Một quy định.', 'deep_link': 'https://example.test'}])

    async def generate(*args):
        return json.dumps({'answer': 'Theo Điều 8 [L1], đây là quy tắc áp dụng.',
                           'needs_clarification': False, 'proposals': [], 'cited_legal_sources': ['L1']})

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', generate)
    result = asyncio.run(qa._generate_node(state))
    assert result['_parse_ok'] is False and result['_failure_code'] == 'legal_citation_mismatch'
    assert 'Mã nguồn không khớp' in result['_answer_feedback'] and 'messages' not in result
