import asyncio
import copy
import json

import pytest

from app.agents import qa_agent as qa

_checker = qa._grounding_feedback


@pytest.fixture
def partial_edit():
    question = ('Tôi muốn thảo luận và tìm phương án sửa cho Điều 2. '
                'Tôi yêu ccaauf công ty trả lương mỗi tháng một lần thì sao?')
    original = 'Điều 2. Tiền lương\nKỳ hạn trả lương: 03 tháng một lần.\nGiữ lại 30% tiền lương để bảo đảm hợp đồng.'
    rule = 'Nguồn thử quy định người hưởng lương theo tháng được trả một tháng một lần hoặc nửa tháng một lần.'
    state = qa._qa_input(question, 'partial-edit-fixture', 'configured')
    state.update({'_contract_context': original, '_legal_context': '[L1] Nguồn thử\n' + rule,
                  '_legal_provisions': {'L1.1': {'source_id': 'L1', 'path': 'law.D97.K2', 'text': rule}}})
    draft = {'answer': 'Có thể sửa kỳ trả lương thành một tháng một lần theo nguồn [L1].',
             'cited_legal_sources': ['L1'], 'proposals': [{'kind': 'replace', 'clause_number': '2',
             'revised_text': original.replace('03 tháng', '01 tháng')}]}
    verdict = {'in_scope': True, 'supported': True, 'contract_facts_supported': True, 'issues': [],
               'legal_claims': [{'claim_id': 'A1', 'source_id': 'L1', 'provision_ids': ['L1.1'],
                                 'comparison': 'Đối chiếu đúng kỳ trả lương.'}],
               'proposal_claims': {'P1': {'conditions_preserved': True, 'claims': [
                   {'source_id': 'L1', 'provision_ids': ['L1.1'],
                    'comparison': 'Chỉ đổi kỳ trả lương; phần giữ nguyên không được khẳng định hợp pháp.'}]}}}
    verdict['statement_checks'] = {key: 'supported' for key in qa._answer_statements(draft['answer'])}
    return state, draft, verdict


@pytest.mark.parametrize('failure', [None, 'out_of_scope', 'lost_condition', 'wrong_source', 'unchecked_proposal'])
def test_partial_edit_keeps_full_evidence_and_checks_every_actual_change(monkeypatch, partial_edit, failure, checker_review):
    state, draft, verdict = partial_edit
    original = copy.deepcopy(state)

    async def check(model, messages):
        system = messages[0].content
        assert 'Khung kết quả dành riêng cho lượt này' in system
        assert 'Mọi câu mới, thay đổi quyền/nghĩa vụ' in system
        assert 'điều kiện bắt đầu, thời hạn thông báo và nhánh không đủ điều kiện/không đạt thỏa thuận' in system
        assert 'không được coi là kết luận mới' in system
        payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0])
        assert payload['contract'] == state['_contract_context']
        assert payload['statements']['P1'] == draft['proposals'][0]['revised_text']
        assert 'Giữ lại 30%' in payload['statements']['P1']
        assert payload['proposals'] == draft['proposals']
        assert payload['proposal_stage'] == 'draft_for_review'
        assert json.dumps(checker_review(payload['output_schema']['required'], messages)) in system
        assert payload['output_schema']['required'][-2:] == ['supported', 'in_scope']
        if failure == 'out_of_scope':
            verdict.update(in_scope=False, supported=False, issues=['Thay đổi thêm nội dung không được hỏi.'])
        elif failure == 'lost_condition':
            verdict['proposal_claims']['P1']['conditions_preserved'] = False
        elif failure == 'wrong_source':
            verdict['proposal_claims']['P1']['claims'][0]['source_id'] = 'L2'
        elif failure == 'unchecked_proposal':
            verdict['proposal_claims'] = {}
        return json.dumps(checker_review(verdict, messages))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', check)
    feedback = asyncio.run(_checker(draft, state, False))
    assert bool(feedback) is (failure is not None)
    assert state == original


@pytest.mark.parametrize('contract_facts', [None, False])
def test_missing_checker_field_is_not_a_false_contract_fact(monkeypatch, partial_edit, contract_facts, checker_review):
    state, draft, verdict = partial_edit
    issue = 'Mô tả dữ kiện cần đối chiếu lại nguyên văn.'
    verdict['issues'] = [issue]
    if contract_facts is None:
        del verdict['contract_facts_supported']
    else:
        verdict['contract_facts_supported'] = contract_facts
    codes = []

    async def check(*args, **kwargs):
        return json.dumps(checker_review(verdict, args[-1]))

    def reject(code, feedback):
        codes.append(code)
        return feedback

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', check)
    monkeypatch.setattr(qa, '_reject_grounding', reject)
    feedback = asyncio.run(_checker(draft, state, False))
    assert codes == ['checker_schema_invalid' if contract_facts is None else 'checker_contract_facts']
    assert issue in feedback
    if contract_facts is None:
        assert 'Mô tả hợp đồng chưa khớp nguyên văn' not in feedback


@pytest.mark.parametrize('shape', ['truncated', 'ambiguous', 'analysis_then_verdict', 'fenced'])
def test_checker_reads_only_a_unique_complete_outer_verdict(monkeypatch, partial_edit, shape):
    state, draft, verdict = partial_edit
    raw = json.dumps(verdict)
    if shape == 'truncated':
        raw = raw[:-1]
    elif shape == 'ambiguous':
        raw += '\n' + raw
    elif shape == 'analysis_then_verdict':
        raw = '```json\n{"analysis":{"comparison":"đang đối chiếu"}}\n```\n' + raw
    else:
        raw = '```json\n' + raw + '\n```'

    async def check(*args, **kwargs):
        return raw

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', check)
    feedback = asyncio.run(_checker(draft, state, False))
    assert bool(feedback) is (shape != 'fenced')


def test_discussion_draft_checks_procedural_conditions_before_independent_checker(monkeypatch, partial_edit, checker_review):
    state, draft, _ = partial_edit
    state['collaboration'] = {'thread_id': 'synthetic-chat', 'version_id': 'partial-edit-fixture:original'}
    state['_valid_clause_numbers'] = ['2']
    state['_legal_evidence'] = [{'path': 'synthetic.D97.K2', 'article': 97, 'doc_number': 'synthetic',
                                 'quote': state['_legal_provisions']['L1.1']['text']}]
    draft.update(needs_clarification=False, clarification_question=None, cited_clauses=['2'])
    draft['proposals'][0]['revised_text'] = draft['proposals'][0]['revised_text'].replace('01 tháng', 'một tháng')
    checked = []

    async def generate(model, messages):
        assert 'ngay khi viết nháp' in messages[0].content
        assert 'nhánh không đủ điều kiện/không đạt thỏa thuận' in messages[0].content
        assert state['_legal_context'] in messages[-1].content
        assert state['_contract_context'] in messages[-1].content
        return json.dumps(checker_review(draft, messages))

    async def independent_check(result, checker_state, require_coverage=True):
        checked.append(copy.deepcopy(result))
        assert checker_state['_legal_provisions'] == state['_legal_provisions']
        assert require_coverage is True
        return ''

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', generate)
    monkeypatch.setattr(qa, '_grounding_feedback', independent_check)
    update = asyncio.run(qa._generate_node(state))
    assert update['_parse_ok'] is True
    assert len(checked) == 1 and checked[0]['proposals'] == draft['proposals']


@pytest.mark.parametrize('coverage', ['complete', 'missing', 'uncovered'])
def test_discussion_checks_proposal_and_each_cited_provision(coverage_partition, monkeypatch, partial_edit, coverage, checker_review):
    state, draft, verdict = partial_edit
    if coverage != 'missing':
        verdict['provision_checks'] = coverage_partition([{'provision_id': 'L1.1', 'relevant': True,
                                        'covered': coverage == 'complete'}])

    async def check(model, messages):
        payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0])
        assert payload['check_source_coverage'] is True
        assert payload['proposal_check_format']
        assert 'provision_checks' in payload['output_schema']['required']
        assert payload['contract'] == state['_contract_context']
        assert payload['proposals'] == draft['proposals']
        assert payload['proposal_stage'] == 'draft_for_review'
        return json.dumps(checker_review(verdict, messages))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **kw: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', check)
    feedback = asyncio.run(_checker(draft, state, True))
    assert bool(feedback) is (coverage != 'complete')


@pytest.mark.parametrize('procedural', [False, True])
def test_draft_stage_never_bypasses_real_procedural_verdict(monkeypatch, partial_edit, procedural, checker_review):
    state, draft, verdict = partial_edit
    if procedural:
        draft['answer'] = 'Có thể tự áp dụng bản sửa ngay mà không cần thỏa thuận [L1].'
        verdict.update(supported=False, issues=['Nguồn không cho quyền đơn phương áp dụng.'])
    # The stage belongs to the backend, even if the draft supplies a different value.
    draft['proposal_stage'] = 'already_verified_and_applied'

    async def check(model, messages):
        payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0])
        assert payload['proposal_stage'] == 'draft_for_review'
        assert payload['answer'] == draft['answer']
        assert payload['provisions']
        assert payload['contract'] == state['_contract_context']
        return json.dumps(checker_review(verdict, messages))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **kw: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', check)
    assert bool(asyncio.run(_checker(draft, state, False))) is procedural
