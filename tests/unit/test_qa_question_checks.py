import asyncio
import json

from app.agents import qa_agent as qa
from app.vectorstore import retriever

REAL_CHECKER = qa._grounding_feedback


def test_checker_checks_question_omissions_using_existing_rejection(monkeypatch):
    state = qa._qa_input("Tôi thôi việc, bàn giao và thời hạn thanh toán thế nào?", "fixture", "standard")
    state['_legal_context'] = '[L1] Nghĩa vụ theo hợp đồng.'
    schema = qa._draft_check_schema({'A1': 'Thực hiện hợp đồng [L1].'}, {})

    async def verify(model, messages):
        payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0])
        assert any('bàn giao' in text for text in payload['question_checks'])
        assert any('ngày gửi/ngày nhận' in text for text in payload['question_checks'])
        assert 'issues' in messages[0].content
        return json.dumps(dict(contract_facts_supported=True, in_scope=True, supported=False, issues=['Chưa trả lời bàn giao hợp lý.'], legal_claims=[]))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **kw: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', verify)
    feedback = asyncio.run(REAL_CHECKER({'answer': 'Thực hiện hợp đồng [L1].'}, state))
    assert 'Chưa trả lời bàn giao hợp lý' in feedback
    assert qa._draft_check_schema({'A1': 'Thực hiện hợp đồng [L1].'}, {}) == schema


def test_question_checks_are_not_gold_or_a_required_answer():
    assert any('căn cứ đúng thẩm quyền' in text for text in qa._question_checks('Có được cưỡng chế không?'))
    assert not any('căn cứ đúng thẩm quyền' in text for text in qa._question_checks('Mức lương là bao nhiêu?'))
    assert any('mọi vế' in text for text in qa._question_checks('Chọn gì?\nA. Một\nB. Hai\nC. Ba\nD. Bốn'))


def test_implementing_rule_search_keeps_date_and_does_not_invent_articles(monkeypatch):
    calls = []
    class Docs:
        def find_rows_by_title(self, *args):
            return []
    class Search:
        def search(self, query, **kwargs):
            calls.append(kwargs)
            return []
    monkeypatch.setattr(retriever, 'get_legal_docs', lambda: Docs())
    monkeypatch.setattr(retriever, 'get_legal_search', lambda: Search())
    monkeypatch.setattr(retriever, 'get_legal_chunks', lambda: None)
    assert retriever.retrieve_general_legal('Thẩm quyền áp giải khi từ chối thủ tục?', [], '2026-01-15') == []
    assert [c['doc_type_hint'] for c in calls] == ['Luật', 'Nghị định', 'Thông tư']
    assert all(c['as_of_date'] == '2026-01-15' for c in calls)
    calls.clear()
    retriever.retrieve_general_legal('Lương thử việc bao nhiêu?', [], '2026-01-15')
    assert len(calls) == 1
