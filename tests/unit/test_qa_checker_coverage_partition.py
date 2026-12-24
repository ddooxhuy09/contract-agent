import asyncio
import copy
import json

import pytest

from app.agents import qa_agent as qa

_checker = qa._grounding_feedback


@pytest.mark.parametrize('failure', [None, 'missing_group', 'missing_id', 'duplicate', 'invented',
                                     'wrong_type', 'old_rows', 'uncovered', 'proof_as_irrelevant',
                                     'extra_group', 'duplicate_within', 'bad_id_type'])
def test_compact_coverage_still_classifies_every_source_part_once(monkeypatch, failure, checker_review):
    state = qa._qa_input('Quyền thứ nhất áp dụng thế nào?', 'synthetic', 'user-provider')
    state.update(_contract_context='Hợp đồng nguồn nguyên văn.',
                 _legal_context='[L1] Quyền thứ nhất được hưởng.\nQuyền thứ hai có điều kiện khác.',
                 _legal_provisions={
                     'L1.1': {'source_id': 'L1', 'path': 'law.D7.K1', 'text': 'Quyền thứ nhất được hưởng.'},
                     'L1.2': {'source_id': 'L1', 'path': 'law.D7.K2', 'text': 'Quyền thứ hai có điều kiện khác.'},
                 })
    draft = {'answer': 'Quyền thứ nhất được hưởng [L1].', 'cited_legal_sources': ['L1']}
    verdict = {'contract_facts_supported': True, 'in_scope': True, 'supported': True, 'issues': [],
               'legal_claims': [{'claim_id': 'A1', 'source_id': 'L1', 'provision_ids': ['L1.1'],
                                 'comparison': 'Nguồn trao đúng quyền thứ nhất.'}],
               'provision_checks': {'covered': ['L1.1'], 'uncovered': [], 'irrelevant': ['L1.2']}}
    groups = verdict['provision_checks']
    if failure == 'missing_group':
        del groups['irrelevant']
    elif failure == 'missing_id':
        groups['irrelevant'] = []
    elif failure == 'duplicate':
        groups['irrelevant'] = ['L1.1']
    elif failure == 'invented':
        groups['irrelevant'] = ['L1.3']
    elif failure == 'wrong_type':
        groups['irrelevant'] = 'L1.2'
    elif failure == 'old_rows':
        verdict['provision_checks'] = [{'provision_id': 'L1.1', 'relevant': True, 'covered': True}]
    elif failure == 'uncovered':
        groups['covered'], groups['uncovered'] = [], ['L1.1']
    elif failure == 'proof_as_irrelevant':
        groups['covered'], groups['irrelevant'] = [], ['L1.1', 'L1.2']
    elif failure == 'extra_group':
        groups['maybe'] = []
    elif failure == 'duplicate_within':
        groups['covered'] = ['L1.1', 'L1.1']
    elif failure == 'bad_id_type':
        groups['irrelevant'] = [None]
    original = copy.deepcopy(state)

    async def check(model, messages):
        payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0])
        assert payload['contract'] == state['_contract_context']
        assert 'Quyền thứ nhất được hưởng.' in payload['legal_sources']
        assert 'Quyền thứ hai có điều kiện khác.' in payload['legal_sources']
        assert set(payload['provisions']) == {'L1.1', 'L1.2'}
        schema = payload['output_schema']
        assert schema['properties']['provision_checks']['required'] == ['L1.1', 'L1.2']
        assert schema['properties']['provision_checks']['additionalProperties'] is False
        return json.dumps(checker_review(verdict, messages))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **kw: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', check)
    assert bool(asyncio.run(_checker(draft, state, True))) is (failure is not None)
    assert state == original
