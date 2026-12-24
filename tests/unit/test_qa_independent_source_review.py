import asyncio
import copy
import json

import pytest

from app.agents import qa_agent as qa

_checker = qa._grounding_feedback
_planner = qa._general_legal_query


@pytest.mark.parametrize('facts', [True, False, None, 'true'])
@pytest.mark.parametrize('exception_status', ['covered', 'uncovered', 'irrelevant', 'omitted'])
def test_plain_qa_checks_facts_and_uncited_sources(monkeypatch, facts, exception_status, checker_review):
    state = qa._qa_input('Quy tắc và ngoại lệ áp dụng thế nào?', 'independent', 'selected')
    state.update(_contract_context='Hợp đồng hiện tại kéo dài 18 tháng.',
                 _legal_context='[L1] Quy tắc chung.\n[L2] Ngoại lệ theo điều kiện riêng.',
                 _legal_provisions={
                     'L1.1': {'source_id': 'L1', 'text': 'Quy tắc chung.'},
                     'L2.1': {'source_id': 'L2', 'text': 'Ngoại lệ theo điều kiện riêng.'},
                 })
    draft = {'answer': 'Quy tắc được áp dụng [L1].', 'cited_legal_sources': ['L1']}
    verdict = {'in_scope': True, 'supported': True, 'issues': [],
               'legal_claims': [{'claim_id': 'A1', 'source_id': 'L1',
                                 'provision_ids': ['L1.1'], 'comparison': 'Đúng quy tắc chung.'}],
               'provision_checks': {'covered': ['L1.1'], 'uncovered': [], 'irrelevant': []}}
    if exception_status != 'omitted':
        verdict['provision_checks'][exception_status].append('L2.1')
    original = copy.deepcopy(state)
    started = set()

    async def check(model, messages):
        started.add('legal')
        payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0])
        assert set(payload['provisions']) == {'L1.1', 'L2.1'}
        assert payload['cited_legal_sources'] == ['L1']
        assert 'contract_facts_supported' not in payload['output_schema']['required']
        return json.dumps(checker_review(verdict, messages))

    async def facts_check(*args):
        started.add('facts')
        return '' if facts is True else 'checker_fact_scope_unsupported: Kết quả kiểm dữ kiện chưa đạt.'

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', check)
    monkeypatch.setattr(qa, '_fact_scope_feedback', facts_check)
    feedback = asyncio.run(_checker(draft, state, True))
    assert bool(feedback) is (facts is not True or exception_status in ('uncovered', 'omitted'))
    assert state == original
    assert started == {'facts', 'legal'}


def test_generation_keeps_scope_after_the_full_source_appendices(monkeypatch):
    question = 'Giải thích điều kiện áp dụng trong văn bản này.'
    lead = 'Chỉ áp dụng khi đáp ứng đầy đủ các điều kiện đã được xác lập.'
    state = qa._qa_input(question, 'scope-order', 'selected')
    state.update(_has_context=True, _answer_feedback='Thiếu hai điều kiện độc lập cần sửa.',
                 _contract_context='Nguyên văn văn bản của người dùng.',
                 _legal_context='[L1] ' + lead,
                 _legal_provisions={'L1.1.lead': {'source_id': 'L1', 'text': lead}})
    captured = []

    async def generate(model, messages):
        captured.extend(messages)
        return json.dumps({'answer': 'Chưa đủ dữ kiện để kết luận.', 'proposals': []})

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', generate)
    result = asyncio.run(qa._generate_node(state))
    assert result['_parse_ok'] is True
    assert captured[-1].content.rfind(question) > captured[-1].content.rfind(lead)
    assert '\n'.join(qa._question_checks(question)) in captured[0].content
    assert lead in captured[-1].content
    assert captured[-1].content.rfind(state['_answer_feedback']) > captured[-1].content.rfind(lead)


@pytest.mark.parametrize('requests_draft', [False, True])
def test_planned_intent_distinguishes_explaining_amendments_from_drafting(monkeypatch, requests_draft):
    state = qa._qa_input('Khi hai bên muốn sửa nội dung nhưng không đồng ý thì xử lý thế nào?',
                         'amendment-intent', 'selected')
    state.update(_has_context=True, _contract_context='Nguyên văn hợp đồng.',
                 collaboration={'perspective': 'neutral'},
                 _general_query_plan={'requests_draft': requests_draft})
    prompts = []

    async def generate(model, messages):
        prompts.extend(messages)
        return json.dumps({'answer': 'Cần thỏa thuận theo quy định áp dụng.', 'proposals': []})

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', generate)
    asyncio.run(qa._generate_node(state))
    expected = (qa.QA_DISCUSSION_DRAFT_SYSTEM_PROMPT.format(side='trung lập') if requests_draft
                else qa.QA_DIRECT_LEGAL_SYSTEM_PROMPT)
    assert prompts[0].content.startswith(expected)


@pytest.mark.parametrize('intent', [False, True, 'false', None])
def test_planner_preserves_only_boolean_draft_intent(monkeypatch, intent):
    monkeypatch.setattr(qa, 'chat_completion', lambda *args, **kwargs: json.dumps({
        'instrument_names': ['Bộ luật Lao động'], 'query': 'thủ tục thay đổi hợp đồng',
        'requests_draft': intent}))
    plan = _planner('Giải thích thủ tục thay đổi hợp đồng.', 'selected')
    if isinstance(intent, bool):
        assert plan['requests_draft'] is intent
    else:
        assert 'requests_draft' not in plan


def test_shared_checks_examine_inference_and_uncited_exceptions_without_answer_keys():
    checks = '\n'.join(qa._question_checks('Giải thích quyền trong tình huống này.'))
    assert 'lịch sử quan hệ' in checks and 'chưa được bản nháp viện dẫn' in checks
    assert not any(value in checks for value in ('Điều 108', '12 tháng', '30 ngày', '5 năm'))


def test_narrow_question_does_not_expand_law_topics_from_the_rest_of_a_clause(monkeypatch):
    from langchain_core.documents import Document
    contract = 'Điều 14. Quyền lợi\nGiữ giấy tờ gốc; trả lương mỗi quý; thử việc dài hạn.'
    observed = []
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *args: [
        Document(page_content=contract, metadata={'clause_number': '14'})])
    monkeypatch.setattr(qa, '_general_legal_query', lambda *args: {})
    monkeypatch.setattr(qa, 'retrieve_legal', lambda *args, **kwargs: [])

    def augment(docs, focus, *args, **kwargs):
        observed.append(focus)
        assert contract in kwargs['contract_context']
        return docs

    monkeypatch.setattr(qa, 'augment_legal_evidence', augment)
    monkeypatch.setattr(qa, 'augment_insurance_evidence', lambda docs, *args: docs)
    state = qa._qa_input('Điều 14 giữ bản chính căn cước có phù hợp không?', 'narrow', 'selected')
    result = asyncio.run(qa._retrieve_sources(state))
    assert 'căn cước' in observed[0]
    assert 'trả lương' not in observed[0] and 'thử việc' not in observed[0]
    assert contract in result['_contract_context']


def test_compound_paragraph_does_not_hide_a_separate_inference():
    parts = qa._answer_statements('Hợp đồng dài 18 tháng. Vì vậy chưa đủ thâm niên.\n\nMức 2.5% [L1].')
    assert parts == {'A1': 'Hợp đồng dài 18 tháng.', 'A2': 'Vì vậy chưa đủ thâm niên.',
                     'A3': 'Mức 2.5% [L1].'}
    assert qa._answer_statements('Quy tắc có điều kiện [L2] — kỳ này ngắn nên chưa đủ tích lũy.') == {
        'A1': 'Quy tắc có điều kiện [L2]', 'A2': 'kỳ này ngắn nên chưa đủ tích lũy.'}


@pytest.mark.parametrize('reviews', [None, {'A1': 'supported'},
                                     {'A1': 'supported', 'A2': 'missing_facts'},
                                     {'A1': 'supported', 'A2': 'out_of_scope'},
                                     {'A1': 'supported', 'A2': 'unknown'},
                                     {'A1': 'supported', 'A2': 'supported', 'A3': 'supported'}])
def test_aggregate_true_cannot_bypass_an_unchecked_or_rejected_sentence(monkeypatch, reviews):
    state = qa._qa_input('Quyền trong hợp đồng này?', 'sentence-review', 'selected')
    state.update(_contract_context='Hợp đồng kéo dài 18 tháng.',
                 _legal_context='[L1] Quyền theo điều kiện.',
                 _legal_provisions={'L1.1': {'source_id': 'L1', 'text': 'Quyền theo điều kiện.'}})
    verdict = {'in_scope': True, 'supported': True, 'contract_facts_supported': True,
               'statement_checks': reviews, 'issues': [],
               'legal_claims': [{'claim_id': 'A1', 'source_id': 'L1', 'provision_ids': ['L1.1'],
                                 'comparison': 'Đúng quy tắc.'}],
               'provision_checks': {'covered': ['L1.1'], 'uncovered': [], 'irrelevant': []}}

    async def check(*args):
        return json.dumps(verdict)

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', check)
    feedback = asyncio.run(_checker({'answer': 'Quyền có điều kiện [L1]. Chắc chắn đã đủ thâm niên.'}, state))
    assert feedback
