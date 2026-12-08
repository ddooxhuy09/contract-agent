import asyncio
import json

import pytest
from langchain_core.documents import Document
from langgraph.checkpoint.memory import MemorySaver

from app.agents import qa_agent as qa


_real_checker = qa._grounding_feedback


@pytest.mark.parametrize('streaming', [False, True])
@pytest.mark.parametrize('reject_first', [False, True])
@pytest.mark.parametrize('amendment', [False, True])
@pytest.mark.parametrize('proposal_field', ['included', 'missing', 'null'])
def test_insurance_question_with_contract_context_stays_an_explanation(
    monkeypatch, streaming, reject_first, amendment, proposal_field,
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
        if messages[0].content == qa.QA_GROUNDING_CHECK_PROMPT:
            payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0])
            checked.append(payload)
            assert payload['check_source_coverage'] is True
            assert payload['proposals'] == []
            if reject_first and len(checked) == 1:
                return json.dumps({'in_scope': True, 'supported': False,
                                   'issues': ['Kiểm lại mức đóng theo nguồn thử nghiệm.']})
            return json.dumps({
                'in_scope': True, 'supported': True, 'issues': [],
                'legal_claims': [{'claim_id': 'A1', 'source_id': 'L1',
                                  'provision_ids': ['L1.1'], 'comparison': 'Đúng mức đóng trong nguồn thử nghiệm.'}],
                'provision_checks': [{'provision_id': 'L1.1', 'relevant': True, 'covered': True}],
            })
        generated.append(messages)
        assert messages[0].content.startswith(qa.QA_DIRECT_LEGAL_SYSTEM_PROMPT)
        assert 'Văn bản hợp đồng cần sửa' not in messages[-1].content
        assert 'Đây là tìm phương án sửa chung' not in messages[-1].content
        assert 'chưa có Điều hợp đồng hợp lệ' not in messages[0].content
        result = {'answer': answer, 'needs_clarification': False,
                  'cited_clauses': ['3'], 'cited_legal_sources': ['L1']}
        if proposal_field != 'missing':
            result['proposals'] = None if proposal_field == 'null' else []
        return json.dumps(result)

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
