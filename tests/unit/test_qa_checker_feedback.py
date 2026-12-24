import asyncio
import copy
import json

import pytest

from app.agents import qa_agent as qa


@pytest.mark.parametrize('coverage, code, expected', [
    ({'L1.1': 'covered'},
     'checker_coverage_incomplete', '"missing_ids": ["L1.2"]'),
    ({'L1.1': 'irrelevant', 'L1.2': 'irrelevant'},
     'checker_coverage_contradiction', 'L1.1'),
])
def test_checker_retry_gets_exact_validation_error_and_rechecks_all_sources(
    monkeypatch, coverage, code, expected,
):
    state = qa._qa_input('Quyền được áp dụng thế nào?', 'coverage-feedback', 'selected')
    state.update(_legal_context='[L1] Quyền được áp dụng khi đủ điều kiện.',
                 _legal_provisions={
                     'L1.1': {'source_id': 'L1', 'text': 'Quyền được áp dụng'},
                     'L1.2': {'source_id': 'L1', 'text': 'khi đủ điều kiện.'},
                 })
    draft = {'answer': 'Quyền được áp dụng khi đủ điều kiện [L1].', 'cited_legal_sources': ['L1']}
    verdict = {'statement_checks': {'A1': 'supported'}, 'in_scope': True, 'supported': True,
               'issues': [], 'legal_claims': [{'claim_id': 'A1', 'source_id': 'L1',
                   'provision_ids': ['L1.1'], 'comparison': 'Quyền và điều kiện phù hợp nguồn.'}],
               'provision_checks': coverage}
    payloads = []

    async def check(model, messages):
        payloads.append(json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0]))
        result = copy.deepcopy(verdict)
        if len(payloads) == 2:
            result['provision_checks'] = {'L1.1': 'covered', 'L1.2': 'covered'}
        return json.dumps(result)

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', check)
    feedback = asyncio.run(qa._legal_grounding_feedback(draft, state))
    assert feedback.startswith(code + ':') and expected in feedback
    state.update(_failure_code=code, _answer_feedback=feedback)
    assert asyncio.run(qa._legal_grounding_feedback(draft, state)) == ''
    assert payloads[1]['checker_retry_feedback'] == feedback
    assert payloads[1]['legal_sources'] == payloads[0]['legal_sources']
    assert payloads[1]['provisions'] == payloads[0]['provisions']
    assert set(payloads[1]['source_provision_ids']['L1']) == {'L1.1', 'L1.2'}


def test_schema_requires_a_verdict_for_every_part_without_coverage_defaults():
    parts = {f'L1.{i}': {'source_id': 'L1'} for i in range(1, 351)}
    schema = qa._draft_check_schema({'A1': 'Nhận định'}, parts, require_coverage=True)
    coverage = schema['properties']['provision_checks']
    assert set(coverage['required']) == set(coverage['properties']) == set(parts)
    assert coverage['additionalProperties'] is False
    assert all(part == {'type': 'string', 'enum': ['covered', 'uncovered', 'irrelevant']}
               for part in coverage['properties'].values())
    assert qa._decode_provision_checks({'L1.351': 'covered'}, parts) is None


def test_repair_receives_every_uncovered_provision_not_only_the_first(monkeypatch):
    state = qa._qa_input('Điều kiện áp dụng thế nào?', 'all-feedback', 'selected')
    state.update(_legal_provisions={
        'L1.1': {'source_id': 'L1', 'text': 'Điều kiện chung cần kiểm.'},
        'L1.2': {'source_id': 'L1', 'text': 'Ngoại lệ riêng cần kiểm.'},
    })

    async def check(*args):
        return json.dumps({'statement_checks': {'A1': 'supported'}, 'in_scope': True,
            'supported': True, 'issues': [], 'legal_claims': [],
            'provision_checks': {'L1.1': 'uncovered', 'L1.2': 'uncovered'}})

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', check)
    feedback = asyncio.run(qa._legal_grounding_feedback({'answer': 'Áp dụng khi đủ điều kiện.'}, state))
    assert feedback.startswith('checker_relevant_provision_uncovered:')
    for key, part in state['_legal_provisions'].items():
        assert key in feedback and part['text'] in feedback
