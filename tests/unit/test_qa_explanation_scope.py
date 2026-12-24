import asyncio
import json

import pytest
from langchain_core.documents import Document
from langgraph.checkpoint.memory import MemorySaver

from app.agents import qa_agent as qa


_real_checker = qa._grounding_feedback


@pytest.mark.parametrize('question', [
    'Trong bản hợp đồng hiện hành, Điều 2 còn quy định người lao động bị phạt 200.000 đồng khi vi phạm nội quy không? Chỉ trả lời theo nguyên văn Điều 2 đang áp dụng.',
    'Tiền lương trả ngày nào? Chỉ trả lời theo nội dung hợp đồng.',
])
def test_contract_only_answer_keeps_scope_and_grounding(monkeypatch, question, checker_review):
    state = qa._qa_input(question, 'synthetic', 'standard', context={'version_id': 'new'})
    state['_contract_context'] = '[Điều 2] Không áp dụng phạt tiền hoặc cắt lương thay việc xử lý kỷ luật lao động.'
    state['_valid_clause_numbers'] = ['2']
    checked = []

    async def model(_model, messages, **kwargs):
        if messages[0].content.startswith(qa.QA_GROUNDING_CHECK_PROMPT):
            checked.append(json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0]))
            return json.dumps(checker_review({'contract_facts_supported': True, 'in_scope': True, 'supported': True, 'issues': [], 'legal_claims': []}, messages))
        for message in (messages[0], messages[-1]):
            assert 'chỉ hỏi nội dung đang ghi trong hợp đồng' in message.content
            assert 'cited_legal_sources=[]; proposals=[]' in message.content
        return json.dumps(checker_review({'answer': 'Không. Điều 2 ghi: “Không áp dụng phạt tiền hoặc cắt lương thay việc xử lý kỷ luật lao động.”',
                           'cited_clauses': ['Điều 2'], 'cited_legal_sources': [], 'proposals': []}, messages))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', model)
    monkeypatch.setattr(qa, '_grounding_feedback', _real_checker)
    result = asyncio.run(qa._generate_node(state))
    assert result['_parse_ok']
    assert result['source_clauses'] == ['2']
    assert len(checked) == 1
    assert checked[0]['contract'] == state['_contract_context']
    assert checked[0]['question'] == question


@pytest.mark.parametrize('question', [
    'Điều 2 có trái luật không?',
    'Chỉ trả lời theo nguyên văn Điều 127 Bộ luật Lao động: có được phạt tiền không?',
    'Hãy sửa Điều 2. Chỉ trả lời theo nội dung hợp đồng.',
])
def test_legal_or_drafting_question_keeps_its_scope(question):
    assert 'chỉ hỏi nội dung đang ghi trong hợp đồng' not in qa._focused_answer_note(question)


@pytest.mark.parametrize('streaming', [False, True])
@pytest.mark.parametrize('reject_first', [False, True])
@pytest.mark.parametrize('amendment', [False, True])
@pytest.mark.parametrize('proposal_field', ['included', 'missing', 'null'])
def test_insurance_question_with_contract_context_stays_an_explanation(coverage_partition,
    monkeypatch, streaming, reject_first, amendment, proposal_field, checker_review,
):
    question = 'công ty phải đóng bảo hiểm bao nhiêu'
    # Synthetic rate: this regression checks scope and verification, not legal advice.
    law = 'Điều 1. Mức đóng bảo hiểm thử nghiệm của công ty là 12%.'
    answer = 'Công ty đóng bảo hiểm 12% theo nguồn thử nghiệm [L1].'
    if amendment:
        law = ('Điều 1. Sửa đổi, bổ sung luật giả lập\n'
               '11. Sửa đổi, bổ sung Điều 13 như sau:\n'
               '"Điều 13. Mức đóng bảo hiểm thử nghiệm của công ty là 12%."')
        answer = 'Công ty đóng bảo hiểm 12% theo Điều 13 được sửa đổi trong nguồn thử nghiệm [L1].'
    generated, checked, saved = [], [], []

    async def model(_model, messages, **kwargs):
        if messages[0].content.startswith(qa.QA_GROUNDING_CHECK_PROMPT):
            payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0])
            checked.append(payload)
            assert payload['check_source_coverage'] is True
            assert payload['proposals'] == []
            if reject_first and len(checked) == 1:
                return json.dumps(checker_review({'contract_facts_supported': True, 'in_scope': True, 'supported': False,
                                   'issues': ['Kiểm lại mức đóng theo nguồn thử nghiệm.'],
                                   'legal_claims': [],
                                   'provision_checks': {'covered': [], 'uncovered': ['L1.1'], 'irrelevant': []}}, messages))
            return json.dumps(checker_review({'contract_facts_supported': True,
                'in_scope': True, 'supported': True, 'issues': [],
                'legal_claims': [{'claim_id': 'A1', 'source_id': 'L1',
                                  'provision_ids': ['L1.1'], 'comparison': 'Đúng mức đóng trong nguồn thử nghiệm.'}],
                'provision_checks': coverage_partition([{'provision_id': 'L1.1', 'relevant': True, 'covered': True}]),
            }, messages))
        generated.append(messages)
        assert messages[0].content.startswith(qa.QA_DIRECT_LEGAL_SYSTEM_PROMPT)
        assert 'Văn bản hợp đồng cần sửa' not in messages[-1].content
        assert 'Đây là tìm phương án sửa chung' not in messages[-1].content
        assert 'chưa có Điều hợp đồng hợp lệ' not in messages[0].content
        result = {'answer': answer, 'needs_clarification': False,
                  'cited_clauses': ['3'], 'cited_legal_sources': ['L1']}
        if proposal_field != 'missing':
            result['proposals'] = None if proposal_field == 'null' else []
        return json.dumps(checker_review(result, messages))

    async def save(*args):
        saved.append(args[2])

    async def no_memory(*args):
        return ''

    monkeypatch.setattr(qa, '_compiled_graph', None)
    monkeypatch.setattr(qa, 'get_checkpointer', lambda: MemorySaver())
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *a: [Document(
        page_content='Điều 3. Công ty hỗ trợ bảo hiểm theo thỏa thuận.',
        metadata={'clause_number': '3', 'score': .95},
    )])
    monkeypatch.setattr(qa, 'retrieve_legal', lambda *a, **k: [Document(
        page_content=law, metadata={'article': 1, 'doc_number': 'synthetic-insurance',
                                    'evidence_chunks': [(law, 'synthetic.D1')]},
    )])
    monkeypatch.setattr(qa, 'augment_legal_evidence', lambda docs, *a, **k: docs)
    monkeypatch.setattr(qa, 'load_qa_memory', no_memory)
    monkeypatch.setattr(qa, 'save_qa_memory', save)
    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', model)
    monkeypatch.setattr(qa, '_grounding_feedback', _real_checker)

    async def run():
        context = {'thread_id': 'explanation-scope', 'version_id': 'c:original'}
        if streaming:
            events = [event async for event in qa.stream_answer_events(question, 'c', context=context)]
            final = next(json.loads(event.split('data: ', 1)[1])
                         for event in events if event.startswith('event: done'))
            assert not any(event.startswith('event: error') for event in events)
        else:
            final = (await qa.answer_question(question, 'c', context=context)).model_dump()
        assert 'bảo hiểm 12%' in final['answer']
        assert final['source_clauses'] == ['3'] and final['proposals'] == []
        assert final['legal_sources'][0]['article'] == 1
        history = await qa.get_conversation_history('c', context['thread_id'])
        assert history[-1].answer == final['answer']
        assert saved == [final['answer']]
        assert len(generated) == len(checked) == (2 if reject_first else 1)

    asyncio.run(run())


@pytest.mark.parametrize('use_definition', [False, True])
def test_direct_answer_declares_used_sources_without_bypassing_coverage(coverage_partition, monkeypatch, use_definition, checker_review):
    generated, checked = [], []
    rights = 'Điều 5. Người lao động có quyền nghỉ và quyền tham gia tổ chức đại diện.'
    definition = 'Điều 13. Hợp đồng là thỏa thuận về việc làm có trả công và sự quản lý.'
    state = qa._qa_input('Làm rõ quyền và nghĩa vụ của hai bên', 'c', 'standard')
    state['_legal_context'] = f'[L1] {rights}\n\n[L2] {definition}'
    state['_legal_evidence'] = [
        {'article': 5, 'doc_number': 'synthetic', 'quote': rights},
        {'article': 13, 'doc_number': 'synthetic', 'quote': definition},
    ]
    state['_legal_provisions'] = {
        'L1.1': {'source_id': 'L1', 'path': 'synthetic.D5', 'text': rights},
        'L2.1': {'source_id': 'L2', 'path': 'synthetic.D13', 'text': definition},
    }

    async def model(_model, messages, **kwargs):
        if messages[0].content.startswith(qa.QA_GROUNDING_CHECK_PROMPT):
            payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0])
            checked.append(payload)
            assert payload['check_source_coverage'] is True
            covered = len(checked) > 1
            return json.dumps(checker_review({'contract_facts_supported': True,
                'in_scope': True, 'supported': covered,
                'issues': [] if covered else ['Nguồn định nghĩa được khai báo nhưng chưa được giải thích.'],
                'legal_claims': [{'claim_id': key, 'source_id': source,
                                  'provision_ids': ['L1.1' if source == 'L1' else 'L2.1'],
                                  'comparison': 'Đối chiếu đúng nội dung được viện dẫn.'}
                                 for key, text in payload['statements'].items()
                                 for source in ('L1', 'L2') if '[' + source + ']' in text],
                'provision_checks': coverage_partition([{'provision_id': key, 'relevant': True,
                                      'covered': covered or key == 'L1.1'}
                                     for key in payload['provisions']]),
            }, messages))
        generated.append(messages)
        prompt = messages[0].content
        assert 'không chép toàn bộ bảng nguồn' in prompt
        assert 'đối chiếu từng khoản/điểm liên quan' in prompt
        assert '[L2]: synthetic, Điều 13' in messages[-1].content
        assert 'không phải danh sách nguồn bắt buộc viện dẫn' in messages[-1].content
        answer = 'Người lao động có quyền nghỉ và tham gia tổ chức đại diện [L1].'
        sources = ['L1', 'L2'] if len(generated) == 1 or use_definition else ['L1']
        if len(generated) > 1 and use_definition:
            answer += '\nHợp đồng là thỏa thuận về việc làm có trả công và sự quản lý [L2].'
        return json.dumps(checker_review({'answer': answer, 'cited_legal_sources': sources, 'proposals': []}, messages))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', model)
    monkeypatch.setattr(qa, '_grounding_feedback', _real_checker)
    first = asyncio.run(qa._generate_node(state))
    assert not first['_parse_ok'] and 'messages' not in first
    assert set(checked[0]['provisions']) == {'L1.1', 'L2.1'}
    assert 'Điều 13' in first['_answer_feedback']
    second = asyncio.run(qa._generate_node({**state, **first}))
    assert second['_parse_ok'] and second['generate_attempts'] == 2
    assert set(checked[1]['provisions']) == {'L1.1', 'L2.1'}
