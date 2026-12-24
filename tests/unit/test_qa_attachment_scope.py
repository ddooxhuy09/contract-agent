import asyncio
import json

import pytest
from langchain_core.documents import Document
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import MemorySaver

from app.agents import qa_agent as qa
from app.infrastructure.retrieval.query_rewrite import split_qa_turn, revision_review_context

REQUEST = 'Tôi muốn thảo luận và tìm phương án sửa cho Điều 5.'
REFERENCE = ('OLD_REFERENCE: Câu chữ gợi ý: Điều 5. Bản mới.\n'
             'Đối chiếu Điều 179: tranh chấp trong quá trình chấm dứt quan hệ lao động.\n'
             'Người lao động được thôi việc theo Điều 35.')
RAW = REQUEST + '\n\nTrích đoạn đính kèm:\n' + REFERENCE
_real_grounding_feedback = qa._grounding_feedback


def test_ui_attachment_cannot_turn_discussion_into_review_of_a_new_draft():
    request, attachment = split_qa_turn(RAW)
    assert request == REQUEST and attachment == REFERENCE
    assert revision_review_context(request) == ''
    assert qa._qa_input(RAW, 'c', 'groq')['query'] == REQUEST
    state = {'messages': [HumanMessage(content=RAW)], 'contract_id': 'c'}
    assert qa._revision_messages(state)[0].content == REQUEST
    assert state['messages'][0].content == RAW


@pytest.mark.parametrize('answer,has_issue', [
    ('Điều 5 hợp đồng hạn chế quyền khởi kiện [L1].', False),
    ('Điều 5 hợp đồng cần sửa theo Điều 4 Bộ luật Tố tụng dân sự [L1].', False),
    ('Điều 5 Bộ luật Lao động [L1].', True),
    ('Điều 188 Bộ luật Lao động [L1].', True),
])
def test_contract_article_number_is_not_a_statutory_citation(answer, has_issue):
    issues = []
    qa._linked_legal_citations(answer, [{'article': 4, 'doc_number': '92/2015/QH13'}],
                               ['L1'], issues=issues, contract_articles={'5'})
    assert bool(issues) == has_issue


@pytest.mark.parametrize('streaming', [False, True])
@pytest.mark.parametrize('checker_fails', [False, True])
@pytest.mark.parametrize('user_request', [REQUEST, 'Tôi muốn sửa Điều 5 cụ thể hơn nữa.'])
@pytest.mark.parametrize('proposal_number', ['5', 'Điều 5'])
def test_report_discussion_scope_and_final_persistence(coverage_partition, monkeypatch, streaming, checker_fails, user_request, proposal_number, checker_review):
    raw = user_request + '\n\nTrích đoạn đính kèm:\n' + REFERENCE
    context = {'thread_id': 'report-discussion-regression', 'version_id': 'c:original',
               'report_context': {'item': {'clause_ref': '5', 'issue': 'Cấm khởi kiện'}}}
    law = 'Điều 4. Quyền yêu cầu Tòa án bảo vệ quyền và lợi ích hợp pháp.'
    answer = 'Bỏ hạn chế khởi kiện, dẫn chiếu cơ chế pháp luật theo Điều 4 [L1].'
    saved, calls = [], []

    def planner(query, provider, docs=None, reference_attachment=''):
        assert 'OLD_REFERENCE' not in query and '179' not in query and not reference_attachment
        calls.append('plan')
        return {'instrument_names': ['Bộ luật Tố tụng dân sự'], 'query': 'quyền yêu cầu Tòa án',
                'relevant_contract_clauses': []}

    def anchors(docs, focus, *args, **kwargs):
        assert 'OLD_REFERENCE' not in focus and 'chấm dứt' not in focus
        return docs

    async def model(_model, messages, **kwargs):
        text = '\n'.join(m.content for m in messages)
        assert 'OLD_REFERENCE' not in text
        if messages[0].content.startswith(qa.QA_GROUNDING_CHECK_PROMPT):
            payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0].strip())
            assert payload['question'] == user_request
            assert payload['check_source_coverage'] is True
            if checker_fails:
                raise RuntimeError('json_validate_failed')
            return json.dumps(checker_review({'in_scope': True, 'supported': True, 'contract_facts_supported': True, 'issues': [],
                'legal_claims': [{'claim_id': 'A1', 'source_id': 'L1', 'provision_ids': ['L1.1'],
                                 'comparison': 'Quyền yêu cầu Tòa án được nguồn trực tiếp quy định.'}],
                'proposal_claims': {'P1': {'conditions_preserved': True, 'claims': [
                    {'source_id': 'L1', 'provision_ids': ['L1.1'],
                     'comparison': 'Dẫn chiếu chung, không tự đặt trình tự bắt buộc.'}]}},
                'provision_checks': coverage_partition([{'provision_id': 'L1.1', 'relevant': True, 'covered': True}])}, messages))
        assert 'Đánh giá bản sửa' not in messages[0].content
        if 'cụ thể' in user_request:
            assert 'Người dùng yêu cầu câu chữ cụ thể' in text
            assert 'Phương án sửa chung:' not in messages[-1].content
        calls.append('generate')
        return json.dumps(checker_review({'answer': answer, 'needs_clarification': False, 'cited_clauses': ['5'],
            'cited_legal_sources': ['L1'], 'proposals': [{'kind': 'replace', 'clause_number': proposal_number,
                'revised_text': 'Điều 5. Các Bên giải quyết tranh chấp theo pháp luật Việt Nam.',
                'after_clause': None, 'rationale': 'Bỏ hạn chế quyền khởi kiện.'}]}, messages))

    async def save(*args):
        saved.append(args[2])

    monkeypatch.setattr(qa, '_compiled_graph', None)
    monkeypatch.setattr(qa, 'get_checkpointer', lambda: MemorySaver())
    monkeypatch.setattr(qa, '_general_legal_query', planner)
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *a: [Document(
        page_content='Điều 5. NLĐ không được khởi kiện ra Tòa án.', metadata={'clause_number': '5', 'score': .95})])
    monkeypatch.setattr(qa, 'retrieve_general_legal', lambda *a, **k: [Document(page_content=law,
        metadata={'article': 4, 'doc_number': '92/2015/QH13', 'evidence_chunks': [(law, 'law.D4.K1')]})])
    monkeypatch.setattr(qa, 'augment_legal_evidence', anchors)
    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', model)
    monkeypatch.setattr(qa, '_grounding_feedback', _real_grounding_feedback)
    monkeypatch.setattr(qa, 'save_qa_memory', save)

    async def run():
        if streaming:
            events = [e async for e in qa.stream_answer_events(raw, 'c', 'groq', context=context)]
            terminal = 'error' if checker_fails else 'done'
            final = next(json.loads(e.split('data: ', 1)[1]) for e in events if e.startswith('event: ' + terminal))
            text = final['message'] if checker_fails else final['answer']
            if checker_fails:
                assert final['recoverable'] is True
                assert not any(e.startswith('event: done') for e in events)
        else:
            text = (await qa.answer_question(raw, 'c', 'groq', context=context)).answer
        history = await qa.get_conversation_history('c', context['thread_id'])
        snapshot = await qa._get_graph().aget_state(qa._qa_config(context['thread_id']))
        assert history[-1].question == raw
        assert history[-1].answer == text == snapshot.values['messages'][-1].content
        assert snapshot.values['_revision_context'] == ''
        assert snapshot.values['_valid_clause_numbers'] == ['5']
        assert 'NLĐ không được khởi kiện' in snapshot.values['_contract_context']
        assert calls.count('plan') == 1
        if checker_fails:
            assert text == qa._GENERATION_FAILED_ANSWER and not saved
            assert calls.count('generate') == qa._MAX_GENERATE_RETRIES
        else:
            assert saved == [text] and answer.split(' [L1]')[0] in text
            assert history[-1].proposals[0]['clause_number'] == '5'

    asyncio.run(run())


@pytest.mark.parametrize('proposal_review', [None, False, True])
def test_draft_must_be_checked_separately_and_preserve_conditions(monkeypatch, proposal_review, checker_review):
    state = qa._qa_input(REQUEST, 'c', 'groq')
    law = 'Điều 4. Quyền yêu cầu Tòa án bảo vệ quyền và lợi ích hợp pháp.'
    state['_legal_context'] = '[L1] ' + law
    state['_legal_provisions'] = {'L1.1': {'source_id': 'L1', 'text': law, 'path': 'law.D4.K1'}}

    async def check(*args):
        claims = [{'claim_id': 'A1', 'source_id': 'L1', 'provision_ids': ['L1.1'], 'comparison': 'Quyền yêu cầu Tòa án.'}]
        if proposal_review is not None:
            claims.append({'claim_id': 'P1', 'source_id': 'L1', 'provision_ids': ['L1.1'],
                           'conditions_preserved': proposal_review, 'comparison': 'Kiểm riêng câu chữ sửa.'})
        return json.dumps(checker_review({'supported': True, 'in_scope': True, 'contract_facts_supported': True, 'issues': [], 'legal_claims': claims}, args[-1]))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', check)
    result = {'answer': 'Bỏ cấm khởi kiện theo Điều 4 [L1].', 'cited_legal_sources': ['L1'],
              'proposals': [{'revised_text': 'Điều 5. Tranh chấp giải quyết theo pháp luật áp dụng.'}]}
    feedback = asyncio.run(_real_grounding_feedback(result, state, False))
    assert (not feedback) == (proposal_review is True)


@pytest.mark.parametrize('wording,expected', [
    ('Điều 5. 5.1. Tranh chấp giải quyết theo pháp luật.', 'làm mất khoản 5.2.'),
    ('Điều 5. 5.1. Phải hòa giải trước; nếu không thành thì khởi kiện. 5.2. Mỗi bên giữ một bản.', 'nguồn có trường hợp không bắt buộc'),
])
def test_draft_cannot_drop_untouched_paragraph_or_mediation_exception(monkeypatch, wording, expected):
    state = qa._qa_input(REQUEST, 'c', 'groq', context={'report_context': {'item': {'clause_ref': '5'}}})
    state.update({'_contract_context': '[Điều 5] Điều 5. 5.1. NLĐ không được khởi kiện. 5.2. Mỗi bên giữ một bản.',
                  '_valid_clause_numbers': ['5'], '_legal_context': 'Điều 188. Các trường hợp không bắt buộc hòa giải.'})

    async def generate(*args):
        return json.dumps({'answer': 'Bỏ cấm khởi kiện.', 'needs_clarification': False, 'proposals': [{
            'kind': 'replace', 'clause_number': '5', 'revised_text': wording}]})

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', generate)
    result = asyncio.run(qa._generate_node(state))
    assert result['_parse_ok'] is False and 'messages' not in result
    assert expected in result['_collaboration_feedback']
