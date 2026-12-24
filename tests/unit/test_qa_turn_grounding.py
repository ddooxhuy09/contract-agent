import asyncio
import json

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage

from app.agents import qa_agent as qa


@pytest.mark.parametrize('question', [
    'Làm theo chế độ ngày 7 giờ một ngày thì giới hạn giờ làm bình thường là gì?',
    'Trước khi ký, hợp đồng phải có những nhóm nội dung nào?',
    'Nghỉ việc riêng khi kết hôn được hưởng quyền lợi gì?',
])
def test_planner_uses_user_question_while_search_keeps_its_boosts(monkeypatch, question):
    boosted = question + ' TỪ_KHÓA_TRA_CỨU tiền lương làm thêm giờ hệ số quyền chấm dứt'
    seen = {}
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *args: [])
    monkeypatch.setattr(qa, 'ground_qa_retrieval_query', lambda *args: boosted)
    monkeypatch.setattr(qa, 'augment_legal_evidence', lambda docs, *args, **kwargs: docs)

    def planner(actual_question, *args):
        seen['planner'] = actual_question
        return {}

    def search(query, **kwargs):
        seen['search'] = query
        return []

    monkeypatch.setattr(qa, '_general_legal_query', planner)
    monkeypatch.setattr(qa, 'retrieve_legal', search)
    state = {**qa._qa_input(question, 'synthetic-scope', 'standard'), 'query': boosted}
    asyncio.run(qa._retrieve_node(state))
    assert seen['planner'] == question
    assert seen['search'] == boosted

QUESTION = 'trong hợp đồng có quy định gì về nghỉ đám cưới không? tôi buộc phải dùng ngày phép à?'
LAW = ('Điều 115. Nghỉ việc riêng, nghỉ không hưởng lương\n'
       '1. Người lao động được nghỉ việc riêng mà vẫn hưởng nguyên lương và phải thông báo '
       'với người sử dụng lao động trong trường hợp sau đây:\na) Kết hôn: nghỉ 03 ngày;')
_real_grounding_feedback = qa._grounding_feedback
_real_planner = qa._general_legal_query
DEATH_LAW = ('Điều 115. Nghỉ việc riêng, nghỉ không hưởng lương\n'
             '1. Người lao động được nghỉ việc riêng mà vẫn hưởng nguyên lương và phải thông báo.\n'
             'c) Cha, mẹ, vợ, chồng, con chết: nghỉ 03 ngày;\n'
             '2. Ông, bà, anh, chị, em ruột chết: nghỉ không hưởng lương 01 ngày.\n'
             '3. Các trường hợp khác thỏa thuận nghỉ không hưởng lương.')


def state_with_history():
    state = qa._qa_input(QUESTION, 'c', 'groq', '2026-07-15')
    state['messages'] = [HumanMessage(content='Công ty chấm dứt vì mang thai?'),
                         AIMessage(content='Điều 137, 138. Bảo hiểm xã hội.'), *state['messages']]
    state['_contract_context'] = '[Điều 2] Làm việc 8 giờ/ngày.'
    return state


def test_current_turn_plans_natural_language_and_retrieves_statute(monkeypatch):
    state = state_with_history()
    calls = []
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *a: [
        Document(page_content='Hợp đồng lao động. Thời gian làm việc.', metadata={'clause_number': '2'})])

    def planner(query, provider, contract_docs=None, reference_attachment=""):
        assert 'mang thai' not in query and '137' not in query
        assert 'đám cưới' in query
        return {'instrument_names': ['Bộ luật Lao động'], 'query': 'nghỉ việc riêng khi kết hôn hưởng lương phép năm'}

    def search(query, names, date, **kwargs):
        calls.append((query, names, date))
        return [Document(page_content=LAW, metadata={'article': 115, 'doc_number': '45/2019/QH14'})]

    async def forbidden_memory(*args):
        pytest.fail('A new question must not load old legal answers')

    monkeypatch.setattr(qa, '_general_legal_query', planner)
    monkeypatch.setattr(qa, 'retrieve_general_legal', search)
    monkeypatch.setattr(qa, 'load_qa_memory', forbidden_memory)
    monkeypatch.setattr(qa, 'augment_legal_evidence', lambda docs, *a, **kw: docs)
    result = asyncio.run(qa._retrieve_node(state))
    assert calls and calls[0][2] == '2026-07-15'
    assert result['_legal_evidence'][0]['article'] == 115
    assert 'nghỉ 03 ngày' in result['_legal_context']
    assert result['_long_term_memory'] == ''


@pytest.mark.parametrize('verdict', [
    {'contract_facts_supported': True, 'supported': False, 'in_scope': True, 'issues': ['Không có luật buộc dùng phép năm; Điều 137 khác hành vi.']},
    {'supported': 'true', 'issues': []},
    {'contract_facts_supported': True, 'supported': True, 'in_scope': True, 'issues': ['Thiếu căn cứ']},
    {},
    'invalid JSON',
    RuntimeError('provider unavailable'),
])
def test_grounding_rejects_unsupported_or_unverified_answer(monkeypatch, verdict, checker_review):
    state = state_with_history()
    state['_legal_context'] = '[L1] Điều 137. Bảo vệ thai sản.'

    async def verifier(model, messages):
        payload = messages[-1].content
        assert 'phải dùng phép năm' in payload and 'Điều 137' in payload
        assert 'không chứng minh phải áp dụng một chế độ khác' in messages[0].content
        assert 'lịch sử' not in payload.lower()
        if isinstance(verdict, Exception):
            raise verdict
        return verdict if isinstance(verdict, str) else json.dumps(checker_review(verdict, messages))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', verifier)
    assert asyncio.run(_real_grounding_feedback({'answer': 'Bạn phải dùng phép năm.'}, state))


def test_grounding_accepts_supported_answer(monkeypatch, checker_review):
    state = state_with_history()
    state['_legal_context'] = '[L1] ' + LAW

    async def verifier(model, messages):
        assert LAW.splitlines()[-1] in messages[-1].content
        return json.dumps(checker_review({'contract_facts_supported': True, 'supported': True, 'in_scope': True, 'issues': [], 'legal_claims': [{
            'claim_id': 'A1', 'source_id': 'L1',
            'quote': 'a) Kết hôn: nghỉ 03 ngày;', 'comparison': 'Quyền nghỉ kết hôn trùng nội dung khoản 1.'}]}, messages), ensure_ascii=False)

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', verifier)
    assert not asyncio.run(_real_grounding_feedback({'answer': 'Nghỉ 3 ngày hưởng lương theo Điều 115 [L1].'}, state))


@pytest.mark.parametrize('claim', [
    {'claim_id': 'A1', 'source_id': 'L1', 'quote': 'Luật không có thật', 'comparison': 'Có nguồn'},
    {'claim_id': 'A1', 'source_id': 'L2', 'quote': 'Kết hôn: nghỉ 03 ngày;', 'comparison': 'Có nguồn'},
])
def test_verifier_cannot_invent_quote_or_misattach_source(monkeypatch, claim, checker_review):
    state = state_with_history()
    state['_legal_context'] = '[L1] Điều 137. Bảo vệ thai sản.\n[L2] ' + LAW

    async def verifier(*args):
        return json.dumps(checker_review({'contract_facts_supported': True, 'legal_claims': [claim], 'issues': [], 'supported': True, 'in_scope': True}, args[-1]))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', verifier)
    assert asyncio.run(_real_grounding_feedback({'answer': 'Phải dùng phép năm [L1].'}, state))


def test_empty_claims_cannot_approve_unsourced_obligation(monkeypatch):
    async def verifier(*args):
        return '{"legal_claims":[],"issues":[],"supported":true,"in_scope":true}'

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', verifier)
    assert asyncio.run(_real_grounding_feedback({'answer': 'Hợp đồng không có nên phải dùng phép năm.'}, state_with_history()))


def test_missing_law_can_return_honest_limit_without_legal_claim(monkeypatch):
    async def verifier(*args):
        return '{"legal_claims":[],"issues":[],"supported":true,"in_scope":true}'

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', verifier)
    assert not asyncio.run(_real_grounding_feedback(
        {'answer': 'Chưa đủ căn cứ pháp luật trong nguồn truy hồi để kết luận.'}, state_with_history()))


def test_verifier_cannot_skip_numeric_recommendation(monkeypatch):
    async def verifier(*args):
        return '{"legal_claims":[],"issues":[],"supported":true,"in_scope":true}'

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', verifier)
    answer = 'Chưa đủ căn cứ.\n\n## Khuyến nghị\n- Thông báo trước **3 ngày**.'
    feedback = asyncio.run(_real_grounding_feedback({'answer': answer}, state_with_history()))
    assert 'trọn dòng khuyến nghị' in feedback


def test_declared_source_cannot_attach_unrelated_article_without_inline_marker():
    issues = []
    qa._linked_legal_citations('Điều 115 quy định nghỉ kết hôn.',
                               [{'article': 138, 'doc_number': '45/2019/QH14'}], ['L1'], issues=issues)
    assert issues and 'L1' in issues[0]


def test_generation_rejects_bad_draft_and_clears_old_history(monkeypatch):
    state = state_with_history()
    state['_long_term_memory'] = 'OLD_WRONG_MEMORY'
    state['_legal_context'] = '[L1] Điều 137. Bảo vệ thai sản.'

    async def generate(model, messages):
        text = '\n'.join(m.content for m in messages)
        assert 'OLD_WRONG_MEMORY' not in text
        assert not any(m.content == 'Điều 137, 138. Bảo hiểm xã hội.' for m in messages)
        return json.dumps({'answer': 'Bạn phải dùng phép năm.', 'needs_clarification': False})

    async def reject(*args):
        return 'Không có căn cứ buộc dùng phép năm.'

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', generate)
    monkeypatch.setattr(qa, '_grounding_feedback', reject)
    result = asyncio.run(qa._generate_node(state))
    assert result['_parse_ok'] is False and 'messages' not in result
    state.update(result)
    state['generate_attempts'] = qa._MAX_GENERATE_RETRIES
    assert qa._route_after_generate(state) == 'finalize'
    finalized = asyncio.run(qa._finalize_node(state))
    assert finalized['messages'][0].content == qa._GENERATION_FAILED_ANSWER
    assert asyncio.run(qa._remember_node(state)) == {}


@pytest.mark.parametrize('streaming', [False, True])
@pytest.mark.parametrize('question,good', [
    (QUESTION, 'Kết hôn được nghỉ 3 ngày hưởng nguyên lương, thông báo cho công ty, không trừ phép năm theo Điều 115 [L1].'),
    ('còn nghỉ đám ma chay thì sao', 'Theo Điều 115 [L1], cha, mẹ, vợ, chồng, con chết: nghỉ 3 ngày hưởng nguyên lương; ông, bà, anh chị em ruột chết: nghỉ 1 ngày không lương; trường hợp khác thỏa thuận.'),
])
def test_logged_report_drift_is_repaired_before_checkpoint_and_memory(coverage_partition, monkeypatch, streaming, question, good, checker_review):
    from langgraph.checkpoint.memory import MemorySaver

    report = {'summary': {'risks': [{'issue': 'OLD_REPORT: chấm dứt vì kết hôn, sửa Điều 4 và khởi kiện.'}]}}
    context = {'thread_id': 'scope-regression', 'version_id': 'c-scope:original', 'report_context': report}
    bad = (good + '\nNgoài ra cần sửa quyền chấm dứt vì kết hôn theo Điều 137 [L2].' if question == QUESTION
           else 'Không có quy định riêng về nghỉ đám ma; cha, mẹ, ông bà, anh chị em chết đều chỉ nghỉ 1 ngày không lương theo Điều 115 [L1].')
    memory, calls = [], []
    source = LAW if question == QUESTION else DEATH_LAW
    documents = [Document(page_content=source, metadata={'article': 115, 'doc_number': '45/2019/QH14', 'score': .95,
                 'evidence_chunks': [(DEATH_LAW, f'law.D115.K{k}') for k in (1, 2, 3)] if question != QUESTION else []}),
                 Document(page_content='Điều 137. Không được chấm dứt vì kết hôn.', metadata={'article': 137, 'doc_number': '45/2019/QH14', 'score': .95})]

    def planner(query, provider, contract_docs=None, reference_attachment=""):
        assert 'OLD_REPORT' not in query and 'chấm dứt' not in query
        calls.append('plan')
        return {'instrument_names': ['Bộ luật Lao động'], 'query': 'nghỉ việc riêng', 'relevant_contract_clauses': []}

    def legal_search(*args, **kwargs):
        calls.append('search')
        return documents

    async def model(_model, messages, **kwargs):
        text = '\n'.join(m.content for m in messages)
        assert 'OLD_REPORT' not in text
        assert 'Công ty chấm dứt khi kết hôn.' not in text
        if messages[0].content.startswith(qa.QA_GROUNDING_CHECK_PROMPT):
            payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0].strip())
            supported = payload['answer'] == good
            return json.dumps(checker_review({'contract_facts_supported': True, 'in_scope': supported or question != QUESTION, 'supported': supported,
                               'provision_checks': coverage_partition([{'provision_id': key, 'relevant': True, 'covered': supported}
                                                    for key in payload.get('provisions') or {}]),
                               'issues': [] if supported else ['Chấm dứt không được hỏi.' if question == QUESTION else 'Gộp sai đối tượng, thiếu nhóm nghỉ hưởng nguyên lương tại khoản 1.'],
                               'legal_claims': [{'claim_id': 'A1', 'source_id': 'L1', 'quote': 'a) Kết hôn: nghỉ 03 ngày;' if question == QUESTION else DEATH_LAW,
                                                 'provision_ids': list(payload.get('provisions') or {}),
                                                 'comparison': 'Đúng chủ thể, sự kiện và chế độ nghỉ trong nguồn.'}]}, messages))
        calls.append('generate')
        return json.dumps(checker_review({'answer': bad if calls.count('generate') == 1 else good,
                           'needs_clarification': False, 'cited_legal_sources': ['L1', 'L2'] if calls.count('generate') == 1 else ['L1'],
                           'proposals': []}, messages))

    async def save(_id, question, answer, clauses):
        memory.append(answer)

    monkeypatch.setattr(qa, '_compiled_graph', None)
    monkeypatch.setattr(qa, 'get_checkpointer', lambda: MemorySaver())
    monkeypatch.setattr(qa, '_general_legal_query', planner)
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *a: [Document(
        page_content='Hợp đồng lao động. Công ty chấm dứt khi kết hôn.', metadata={'clause_number': '4', 'score': .95})])
    monkeypatch.setattr(qa, 'retrieve_general_legal', legal_search)
    monkeypatch.setattr(qa, 'augment_legal_evidence', lambda docs, *a, **k: docs)
    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', model)
    monkeypatch.setattr(qa, '_grounding_feedback', _real_grounding_feedback)
    monkeypatch.setattr(qa, 'save_qa_memory', save)

    async def run():
        if streaming:
            events = [e async for e in qa.stream_answer_events(question, 'c-scope', 'groq', context=context)]
            done = next(json.loads(e.split('data: ', 1)[1]) for e in events if e.startswith('event: done'))
            answer = done['answer']
        else:
            answer = (await qa.answer_question(question, 'c-scope', 'groq', context=context)).answer
        history = await qa.get_conversation_history('c-scope', context['thread_id'])
        snapshot = await qa._get_graph().aget_state(qa._qa_config(context['thread_id']))
        assert history[-1].answer == answer == snapshot.values['messages'][-1].content
        assert good.split(' [L1]')[0] in answer and 'chấm dứt' not in answer and 'OLD_REPORT' not in answer
        if question != QUESTION:
            body = answer.split('## Nguồn pháp luật đối chiếu')[0]
            assert '3 ngày hưởng nguyên lương' in body and '1 ngày không lương' in body
            assert 'Không có quy định riêng' not in body
        assert memory == [answer]
        assert calls.count('plan') == calls.count('search') == 1
        assert calls.count('generate') == 2
        assert 'BLLĐ · Điều' not in snapshot.values['_legal_context']

    asyncio.run(run())


@pytest.mark.parametrize('question', [
    QUESTION, 'Hợp đồng ghi mức lương của tôi bao nhiêu?', 'Tôi được nghỉ mấy ngày?',
    'Trách nhiệm của bên bán khi hàng hóa không đúng thỏa thuận?',
])
def test_every_current_question_searches_law_without_report_topics(monkeypatch, question):
    searches = []
    state = qa._qa_input(question, 'c', 'groq', context={'report_context': {'summary': {'risks': ['OLD_REPORT']}}})
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *a: [Document(
        page_content='Hợp đồng lao động: chấm dứt vì mang thai.', metadata={'clause_number': '4'})])
    monkeypatch.setattr(qa, '_general_legal_query', lambda *a: {})
    monkeypatch.setattr(qa, 'retrieve_legal', lambda query, **k: searches.append(query) or [])
    monkeypatch.setattr(qa, 'augment_legal_evidence', lambda docs, *a, **k: docs)
    result = asyncio.run(qa._retrieve_node(state))
    assert len(searches) == 1 and 'OLD_REPORT' not in searches[0] and 'mang thai' not in searches[0]
    assert 'BLLĐ ·' not in result['_legal_context']


@pytest.mark.parametrize('requested', [True, False, 'true'])
def test_planner_report_opt_in_requires_boolean_true(monkeypatch, requested):
    monkeypatch.setattr(qa, 'chat_completion', lambda *a, **k: json.dumps({
        'instrument_names': ['Bộ luật Lao động'], 'query': 'nghỉ việc riêng', 'use_report_context': requested}))
    plan = _real_planner('Giải thích nhận xét trong báo cáo', 'groq')
    assert (plan.get('use_report_context') is True) == (requested is True)


def test_explicit_report_question_keeps_requested_item_for_generation(monkeypatch):
    state = qa._qa_input('Giải thích nhận xét này trong báo cáo', 'c', 'groq', context={
        'report_context': {'item': {'issue': 'REQUESTED_REPORT_ITEM'}}})
    state['_general_query_plan'] = {'use_report_context': True}
    seen = []

    async def generate(_model, messages):
        seen.append('\n'.join(m.content for m in messages))
        return '{"answer":"Chưa đủ căn cứ để xác nhận nhận xét trong báo cáo.","needs_clarification":false,"proposals":[]}'

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', generate)
    result = asyncio.run(qa._generate_node(state))
    assert result['_parse_ok'] and 'REQUESTED_REPORT_ITEM' in seen[0]


@pytest.mark.parametrize('selection,expected', [(['2', '999'], ['2']), ([], []), ('2', []), (None, [])])
def test_planner_contract_selection_is_grounded_in_candidate_ids(monkeypatch, selection, expected):
    docs = [Document(page_content='Điều 2. Nghỉ việc riêng.', metadata={'clause_number': '2'}),
            Document(page_content='Điều 4. Chấm dứt khi kết hôn.', metadata={'clause_number': '4'})]
    monkeypatch.setattr(qa, 'chat_completion', lambda *a, **k: json.dumps({
        'instrument_names': ['Bộ luật Lao động'], 'query': 'nghỉ việc riêng', 'relevant_contract_clauses': selection}))
    assert _real_planner(QUESTION, 'groq', docs)['relevant_contract_clauses'] == expected


@pytest.mark.parametrize('claim_id,quote,accepted', [
    ('A1', 'Người lao động được nghỉ việc riêng ... a) Kết hôn: nghỉ 03 ngày;', True),
    ('A1', 'a) Kết hôn: nghỉ 03 ngày; ... Người lao động được nghỉ việc riêng', False),
    ('A99', 'a) Kết hôn: nghỉ 03 ngày;', False),
])
def test_grounding_checks_statement_identity_and_ordered_quote_fragments(monkeypatch, claim_id, quote, accepted, checker_review):
    state = state_with_history()
    state['_legal_context'] = '[L1] ' + LAW

    async def verifier(*args):
        return json.dumps(checker_review({'contract_facts_supported': True, 'supported': True, 'in_scope': True, 'issues': [], 'legal_claims': [{
            'claim_id': claim_id, 'quote': quote, 'source_id': 'L1', 'comparison': 'Cùng quyền nghỉ kết hôn.'}]}, args[-1]))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', verifier)
    feedback = asyncio.run(_real_grounding_feedback({'answer': 'Nghỉ 3 ngày theo Điều 115 [L1].'}, state))
    assert (not feedback) == accepted


def test_failed_planner_does_not_restore_unrelated_contract_context(monkeypatch):
    monkeypatch.setattr(qa, 'chat_completion', lambda *a, **k: 'invalid JSON')
    docs = [Document(page_content='Điều 4. Chấm dứt khi kết hôn.', metadata={'clause_number': '4'})]
    plan = _real_planner(QUESTION, 'groq', docs)
    assert plan['relevant_contract_clauses'] == []
    assert not plan['instrument_names'] and plan['query'] == QUESTION


def test_logged_funeral_fallback_is_completed_before_generation(monkeypatch):
    from app.agents import qa_evidence
    from types import SimpleNamespace

    partial = Document(page_content='Điều 115. Nghỉ việc riêng\n2. Nghỉ không lương 01 ngày.', metadata={
        'doc_id': 'law', 'path': 'law.C7.D115.K2', 'role': 'labor_scope', 'doc_number': '45/2019/QH14'})
    calls = []

    def parts(doc_id, regex, limit):
        calls.append((doc_id, regex))
        return [(DEATH_LAW, 'law.C7.D115.K1.c')]

    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *a: [])
    monkeypatch.setattr(qa, '_general_legal_query', lambda *a: {})
    monkeypatch.setattr(qa, 'retrieve_legal', lambda *a, **k: [partial])
    monkeypatch.setattr(qa, 'augment_legal_evidence', lambda docs, *a, **k: docs)
    monkeypatch.setattr(qa_evidence, 'get_legal_chunks', lambda: SimpleNamespace(find_article_chunks=parts))
    state = qa._qa_input('còn nghỉ đám ma chay thì sao', 'c', 'groq')
    result = asyncio.run(qa._retrieve_node(state))
    assert 'nguyên lương' in result['_legal_context'] and '03 ngày' in result['_legal_context']
    assert '01 ngày' in result['_legal_context'] and result['_legal_evidence'][0]['article'] == 115
    assert calls == [('law', r'\.D115(\.|$)')]
    assert '03 ngày' in result['_legal_provisions']['L1.1']['text']
    assert '2. Ông' not in result['_legal_provisions']['L1.1']['text']


@pytest.mark.parametrize('reviews', [None, [], [{'provision_id': 'L1.1', 'relevant': True, 'covered': False}]])
def test_source_coverage_rejects_omitted_relevant_rule(coverage_partition, monkeypatch, reviews, checker_review):
    state = state_with_history()
    state['_legal_context'] = '[L1] ' + DEATH_LAW
    state['_legal_provisions'] = {'L1.1': {'source_id': 'L1', 'path': 'law.D115.K1.c', 'text': DEATH_LAW}}

    async def check(*args):
        return json.dumps(checker_review({'contract_facts_supported': True, 'in_scope': True, 'supported': True, 'issues': [], 'legal_claims': [], 'provision_checks': coverage_partition(reviews)}, args[-1]))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', check)
    feedback = asyncio.run(_real_grounding_feedback({'answer': 'Chỉ nghỉ 1 ngày không lương [L1].'}, state))
    assert feedback
    if reviews:
        assert DEATH_LAW in feedback


@pytest.mark.parametrize('part_ids,accepted', [(['L1.1'], True), (['L99.1'], False), ([], False)])
def test_claim_binds_to_real_provision_instead_of_model_copied_quote(coverage_partition, monkeypatch, part_ids, accepted, checker_review):
    state = state_with_history()
    state['_legal_context'] = '[L1] ' + DEATH_LAW
    state['_legal_provisions'] = {'L1.1': {'source_id': 'L1', 'path': 'law.D115.K1.c', 'text': DEATH_LAW}}

    async def check(*args):
        return json.dumps(checker_review({'contract_facts_supported': True, 'in_scope': True, 'supported': True, 'issues': [],
            'provision_checks': coverage_partition([{'provision_id': 'L1.1', 'relevant': True, 'covered': True}]),
            'legal_claims': [{'claim_id': 'A1', 'source_id': 'L1', 'provision_ids': part_ids,
                             'comparison': 'Cùng nhóm người thân và chế độ hưởng nguyên lương.'}]}, args[-1]))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', check)
    feedback = asyncio.run(_real_grounding_feedback({'answer': 'Nghỉ hưởng nguyên lương 3 ngày [L1].'}, state))
    assert (not feedback) == accepted


def test_resolved_question_keeps_original_and_is_not_treated_as_legal_source(monkeypatch):
    state = state_with_history()
    state['_general_query_plan'] = {'resolved_question': 'Người lao động có quyền nghỉ khi người thân qua đời như thế nào?'}
    seen = []

    async def check(_model, messages):
        payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0].strip())
        seen.append(payload)
        return '{"in_scope":true,"supported":true,"issues":[],"legal_claims":[]}'

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', check)
    assert not asyncio.run(_real_grounding_feedback({'answer': 'Chưa đủ căn cứ để xác định trường hợp cụ thể.'}, state))
    assert seen[0]['question'] == QUESTION and seen[0]['resolved_question'] == state['_general_query_plan']['resolved_question']
    assert not seen[0]['legal_sources']
