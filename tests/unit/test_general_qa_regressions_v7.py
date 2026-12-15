from types import SimpleNamespace

from app.agents.qa_evidence import topic_articles
from app.vectorstore import retriever


def test_monthly_payment_supplies_pay_period_law():
    assert topic_articles('Thỏa thuận\nLương tháng được thanh toán mỗi tháng vào ngày 05 kỳ tiếp theo.')[:3] == (97, 95, 94)


def test_planner_scope_cannot_exclude_independently_retrieved_law(monkeypatch):
    class Repo:
        def find_rows_by_title(self, *args):
            return [('wrong-scope',)]

    class Search:
        def search(self, query, **kwargs):
            doc_id = 'wrong-scope' if kwargs.get('doc_ids') else 'governing-law'
            return [SimpleNamespace(content=doc_id, metadata={'doc_id': doc_id})]

    monkeypatch.setattr(retriever, 'get_legal_docs', lambda: Repo())
    monkeypatch.setattr(retriever, 'get_legal_search', lambda: Search())
    monkeypatch.setattr(retriever, 'get_legal_chunks', lambda: None)
    docs = retriever.retrieve_general_legal('quyền cung cấp thông tin', ['Luật sai phạm vi'], '2026-01-15')
    assert [d.page_content for d in docs] == ['governing-law', 'wrong-scope']


def test_same_instrument_reference_supplies_capacity_condition(monkeypatch):
    class Repo:
        def find_rows_by_title(self, *args): return [('civil',)]

    class Search:
        def search(self, *args, **kwargs):
            return [SimpleNamespace(content='partial', metadata={'doc_id': 'civil', 'path': 'civil.D140.K3'})]

    class Chunks:
        def find_article_chunks(self, doc_id, pattern, limit, *, as_of_date=None):
            assert as_of_date is not None
            assert doc_id == 'civil'
            if pattern == r'\.D140(\.|$)':
                return [('Người đại diện không đủ điều kiện khoản 3 Điều 134 của Bộ luật này', 'civil.D140.K3.e')]
            assert pattern == r'\.D134(\.|$)'
            return [('Người đại diện phải có năng lực phù hợp.', 'civil.D134.K3')]

    monkeypatch.setattr(retriever, 'get_legal_docs', lambda: Repo())
    monkeypatch.setattr(retriever, 'get_legal_search', lambda: Search())
    monkeypatch.setattr(retriever, 'get_legal_chunks', lambda: Chunks())
    docs = retriever.retrieve_general_legal('đại diện', ['Bộ luật Dân sự'], '2026-01-15')
    assert len(docs) == 2
    assert docs[-1].metadata['role'] == 'cross_reference'
    assert docs[-1].metadata['evidence_paths'] == ['civil.D134.K3']


def test_dated_duration_keeps_weekend_rule_in_source_context(monkeypatch):
    class Repo:
        def find_rows_by_title(self, name, as_of):
            assert as_of.isoformat() == '2024-04-01'
            return [
                ('old-civil', '33/2005/QH11', 'Bộ luật Dân sự', 'Bộ luật', None, None, None, None, None, 'https://example.org'),
                ('civil', '91/2015/QH13', 'Bộ luật Dân sự', 'Bộ luật', None, None, None, None, None, 'https://example.org'),
            ] if name == 'Bộ luật Dân sự' else []
    class Search:
        def search(self, *args, **kwargs): return []
    class Chunks:
        def find_article_chunks(self, doc_id, pattern, limit, *, as_of_date=None):
            assert as_of_date is not None
            assert doc_id == 'civil'
            number = next(n for n in (145, 147, 148) if pattern == rf'\.D{n}(\.|$)')
            return [(f'Điều {number}. Quy tắc thời hạn', f'civil.D{number}.K1')]
    monkeypatch.setattr(retriever, 'get_legal_docs', lambda: Repo())
    monkeypatch.setattr(retriever, 'get_legal_search', lambda: Search())
    monkeypatch.setattr(retriever, 'get_legal_chunks', lambda: Chunks())
    docs = retriever.retrieve_general_legal('Theo Bộ luật Dân sự, thời hạn từ 1/4/2024?', [], '2024-04-01')
    assert [d.metadata['article'] for d in docs] == [145, 147, 148]
    assert all(d.metadata['role'] == 'time_calculation' for d in docs)


def test_rewritten_labor_words_do_not_change_general_question_regime(monkeypatch):
    import asyncio
    from langchain_core.documents import Document
    from app.agents import qa_agent as qa
    original = 'Nguyên đơn vắng mặt trong phiên giải quyết tranh chấp thì thế nào?'
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *a: [])
    seen = []
    def augment(docs, focus, *args, **kwargs):
        seen.append(focus)
        return docs
    monkeypatch.setattr(qa, 'augment_legal_evidence', augment)
    monkeypatch.setattr(qa, 'retrieve_general_legal', lambda *a: [Document(page_content='Điều 56. Việc vắng mặt của các bên.')])
    async def memory(*a): return ''
    monkeypatch.setattr(qa, 'load_qa_memory', memory)
    state = qa._qa_input(original, 'none', 'groq', '2026-01-15')
    state.update(query=original + ' Bộ luật lao động', _general_query_plan={'instrument_names': ['Luật Trọng tài thương mại'], 'query': 'vắng mặt'})
    result = asyncio.run(qa._retrieve_node(state))
    assert seen == [original]
    assert result['_general_question']


def test_period_prompt_does_not_supply_a_verdict_or_skip_other_violations(monkeypatch):
    import json
    from app.agents import risk_flagger as rf
    seen = []
    def completion(prompt, **kwargs):
        seen.append(prompt)
        return json.dumps({'severity': 'ok', 'issue': ''})
    monkeypatch.setattr(rf, 'chat_completion', completion)
    rf._judge('nguồn và hợp đồng', 'groq', '2')
    assert 'không thêm chỉ, duy nhất, sau đó ngừng' in seen[0]
    assert 'Vẫn kiểm riêng mọi hành vi trái luật' in seen[0]


def test_calendar_facts_keep_weekend_and_invalid_dates_separate_from_legal_deadline():
    from app.agents.qa_agent import _calendar_facts
    facts = _calendar_facts('Hồ sơ ngày 1/4/2024, kết thúc 21/4/2024?')
    assert facts.startswith('1/4/2024: Thứ Hai; 21/4/2024: Chủ nhật')
    assert 'Khoảng cách lịch 1/4/2024 → 21/4/2024: 20 ngày' in facts
    assert 'chưa xác định quy tắc pháp lý tính hạn' in facts
    assert _calendar_facts('31/2/2024 và 29/2/2024') == '29/2/2024: Thứ Năm'
    assert _calendar_facts('Không nêu ngày') == ''


def test_period_guard_rejects_invented_limit_but_keeps_explicit_exclusion():
    from app.agents.risk_flagger import _period_exclusion_feedback
    claim = {'severity': 'critical', 'issue': 'Chỉ đóng BHXH trong 06 tháng đầu, giới hạn thời gian đóng.'}
    text = 'Trong 06 tháng đầu làm việc hưởng đủ lương, công ty đóng BHXH bắt buộc.'
    assert _period_exclusion_feedback(claim, text)
    assert not _period_exclusion_feedback(claim, 'Chỉ ' + text)
    assert not _period_exclusion_feedback(claim, text + '\nSau giai đoạn này công ty ngừng đóng BHXH.')
    assert not _period_exclusion_feedback({'severity': 'info', 'loai': 'gop_y', 'issue': 'Nên làm rõ giới hạn thời gian.'}, text)
    assert not _period_exclusion_feedback({'severity': 'critical', 'issue': 'Mức trả lương thấp hơn mức tối thiểu.'}, text)
    assert not _period_exclusion_feedback({'severity': 'ok'}, text)


def test_period_guard_uses_existing_retry_without_silently_clearing_finding(monkeypatch):
    import json
    import pytest
    from app.agents import risk_flagger as rf
    calls=[]
    def completion(prompt, **kwargs):
        calls.append(prompt)
        return json.dumps({'severity': 'critical', 'issue': 'Chỉ đóng BHXH trong 06 tháng đầu.'})
    monkeypatch.setattr(rf, 'chat_completion', completion)
    with pytest.raises(rf.JudgeUnparsable):
        rf._judge('nguồn', 'groq', '2', contract_text='Trong 06 tháng đầu, công ty đóng BHXH.')
    assert len(calls)==2
    assert 'Phải trích nguyên văn câu loại trừ' in calls[-1]
