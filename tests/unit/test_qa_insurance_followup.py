import asyncio
import json

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver

from app.agents import qa_agent as qa

_real_checker = qa._grounding_feedback


@pytest.mark.parametrize('streaming', [False, True])
@pytest.mark.parametrize('question', [
    'đóng tối ta bao nhiêu phần trăm',
    'đóng tối đa bao nhiêu phần trăm',
])
def test_insurance_followup_keeps_context_through_graph_and_rewrite(coverage_partition, monkeypatch, streaming, question, checker_review):
    thread = 'synthetic-insurance'
    previous = 'công ty phải đóng bảo hiểm bao nhiêu'
    # Synthetic source: this test checks context flow, not a real contribution rate.
    law = 'Điều 1. Mức đóng bảo hiểm thử nghiệm của công ty là 12%.'
    good = 'Theo nguồn thử nghiệm, công ty đóng bảo hiểm 12% [L1].'
    checked, retrieved, saved, loaded = [], [], [], []

    def planner(query, *args):
        assert 'công ty' in query and 'bảo hiểm' in query and 'OLD_' not in query
        return {}

    def contracts(query, contract_id):
        assert previous in query and 'OLD_' not in query
        return []

    def legal(query, **kwargs):
        assert 'công ty' in query and 'bảo hiểm' in query and 'OLD_' not in query
        retrieved.append(query)
        return [Document(page_content=law, metadata={
            'doc_number': 'synthetic-insurance', 'article': 1,
            'score': .1 if len(retrieved) == 1 else .95,
            'evidence_chunks': [(law, 'synthetic.D1')],
        })]

    async def memory(*args):
        loaded.append(args)
        return 'SYNTHETIC_MEMORY'

    async def model(_model, messages, **kwargs):
        if messages[0].content.startswith(qa.QA_GROUNDING_CHECK_PROMPT):
            payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0])
            assert payload['question'] == question
            assert payload['followup_context'] == previous
            assert payload['answer'] == good
            checked.append(payload)
            return json.dumps(checker_review({'in_scope': True, 'supported': True, 'issues': [],
                'contract_facts_supported': True,
                'legal_claims': [{'claim_id': 'A1', 'source_id': 'L1',
                                  'provision_ids': ['L1.1'], 'comparison': 'Đúng chủ thể và mức đóng thử nghiệm.'}],
                'provision_checks': coverage_partition([{'provision_id': 'L1.1', 'relevant': True, 'covered': True}])}, messages))
        assert previous in messages[-1].content
        assert 'SYNTHETIC_MEMORY' in messages[-1].content
        assert any(isinstance(m, HumanMessage) and m.content == previous for m in messages[:-1])
        return json.dumps(checker_review({'answer': good, 'needs_clarification': False,
                           'cited_legal_sources': ['L1'], 'proposals': []}, messages))

    async def remember(_id, request, answer, _clauses):
        saved.append((request, answer))

    monkeypatch.setattr(qa, '_compiled_graph', None)
    monkeypatch.setattr(qa, 'get_checkpointer', lambda: MemorySaver())
    monkeypatch.setattr(qa, '_retrieve_contract_docs', contracts)
    monkeypatch.setattr(qa, '_general_legal_query', planner)
    monkeypatch.setattr(qa, 'retrieve_legal', legal)
    monkeypatch.setattr(qa, 'augment_legal_evidence', lambda docs, *a, **k: docs)
    monkeypatch.setattr(qa, 'scope_header', lambda docs: '')
    monkeypatch.setattr(qa, 'load_qa_memory', memory)
    monkeypatch.setattr(qa, 'save_qa_memory', remember)
    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', model)
    monkeypatch.setattr(qa, '_grounding_feedback', _real_checker)

    async def run():
        graph = qa._get_graph()
        await graph.aupdate_state(qa._qa_config(thread), {'messages': [
            HumanMessage(content='Lương làm thêm giờ tính thế nào?'),
            AIMessage(content='OLD_TOPIC: làm thêm giờ.'),
            HumanMessage(content=previous),
            AIMessage(content='OLD_WRONG_ANSWER: tỷ lệ trái phiếu ngân hàng.'),
        ]}, as_node='remember')
        context = {'thread_id': thread, 'version_id': thread + ':original'}
        if streaming:
            events = [event async for event in qa.stream_answer_events(question, thread, 'groq', context=context)]
            answer = next(json.loads(event.split('data: ', 1)[1])['answer']
                          for event in events if event.startswith('event: done'))
        else:
            answer = (await qa.answer_question(question, thread, 'groq', context=context)).answer
        snapshot = await graph.aget_state(qa._qa_config(thread))
        history = await qa.get_conversation_history(thread, thread)
        assert 'bảo hiểm 12%' in answer and 'ngân hàng' not in answer
        assert answer == snapshot.values['messages'][-1].content == history[-1].answer
        assert saved == [(question, answer)] and len(checked) == 1
        assert len(retrieved) == len(loaded) == 2
        assert snapshot.values['attempts'] == 1

    asyncio.run(run())
