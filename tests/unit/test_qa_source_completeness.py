import asyncio
import json
from datetime import date

import pytest

from langchain_core.documents import Document

from app.agents import qa_agent as qa
from app.agents import qa_evidence
from app.domain.entities.search import RetrievedChunk
from app.infrastructure.legal_corpus.assemble import load_document_folder
from app.vectorstore import retriever

_real_grounding_feedback = qa._grounding_feedback


@pytest.mark.parametrize('failure', ['missing', 'duplicate', 'invented', 'uncovered', 'format_echo', None])
def test_structured_coverage_still_rejects_incomplete_or_unverified_checks(monkeypatch, failure):
    state = qa._qa_input('Quy tắc cho tình huống này là gì?', 'c', 'standard', '2026-12-15')
    state['_legal_context'] = '[L1] Quy tắc và ngoại lệ áp dụng.'
    state['_legal_provisions'] = {'L1.1': {'source_id': 'L1', 'text': 'Quy tắc'},
                                  'L1.2': {'source_id': 'L1', 'text': 'Ngoại lệ'}}
    checks = [{'provision_id': key, 'relevant': True, 'covered': True} for key in state['_legal_provisions']]
    verdict = dict(supported=True, in_scope=True, issues=[], provision_checks=checks,
                   legal_claims=[{'claim_id': 'A1', 'source_id': 'L1', 'provision_ids': ['L1.1', 'L1.2'],
                                  'comparison': 'Kết luận phản ánh quy tắc và ngoại lệ.'}])
    if failure == 'missing':
        checks.pop()
    elif failure == 'duplicate':
        checks[1] = dict(checks[0])
    elif failure == 'invented':
        checks[1]['provision_id'] = 'L1.999'
    elif failure == 'uncovered':
        checks[1]['covered'] = False
    elif failure == 'format_echo':
        verdict = {'type': 'json_object'}

    async def verifier(model, messages):
        assert 'output_schema' in messages[-1].content
        return json.dumps(verdict)

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', verifier)
    feedback = asyncio.run(_real_grounding_feedback({'answer': 'Quy tắc kèm ngoại lệ [L1].'}, state, require_coverage=True))
    assert bool(feedback) is (failure is not None)


def test_article_lead_preserved_for_clause_and_point_without_next_article(tmp_path):
    (tmp_path / 'thuoc_tinh.json').write_text(json.dumps({'doc_id': 'lead', 'title': 'Nguồn thử',
                                                       'doc_type': 'Luật'}), encoding='utf-8')
    (tmp_path / 'van_ban.md').write_text('''## **Điều 7. Quy tắc**
<!-- article_id: a7 -->
Mỗi đối tượng chỉ thực hiện một lần trong cùng phạm vi.
1. Nhóm thứ nhất. <!-- clause_id: c71 -->
a) Ngoại lệ có điều kiện.
b) Trường hợp khác.
2. Nhóm thứ hai. <!-- clause_id: c72 -->
## **Điều 8. Quy định khác**
<!-- article_id: a8 -->
Nội dung Điều tiếp theo.
''', encoding='utf-8')
    chunks = load_document_folder(tmp_path)['chunks']
    relevant = [c for c in chunks if '.D7.' in c['path']]
    assert len(relevant) >= 2
    assert all('Mỗi đối tượng chỉ thực hiện một lần' in c['chunk_text'] for c in relevant)
    assert all('Nhóm thứ nhất' not in c['chunk_text'] for c in relevant if '.K2' in c['path'])


def test_coverage_schema_requires_all_known_parts_and_keeps_validation():
    parts = {'L3.1': {'source_id': 'L3'}, 'L3.2': {'source_id': 'L3'}}
    schema = qa._draft_check_schema({'A1': 'Một kết luận'}, parts, require_coverage=True)
    checks = schema['properties']['provision_checks']
    assert checks['minItems'] == checks['maxItems'] == 2
    assert checks['items']['properties']['provision_id']['enum'] == list(parts)
    assert schema['additionalProperties'] is False
    assert 'supported' in schema['required'] and 'provision_checks' in schema['required']


@pytest.mark.parametrize('has_proposal', [False, True])
def test_contract_verification_fields_only_apply_to_actual_proposals(has_proposal):
    statements = {'A1': 'Một nhận định pháp luật'}
    if has_proposal:
        statements['P1'] = 'Một câu chữ đề xuất'
    schema = qa._draft_check_schema(statements, {'L1.1': {'source_id': 'L1'}}, require_coverage=True)
    for key in ('contract_facts_supported', 'proposal_claims'):
        assert (key in schema['properties']) is has_proposal
        assert (key in schema['required']) is has_proposal
    assert schema['properties']['provision_checks']['minItems'] == 1
    assert schema['properties']['legal_claims']['items']['properties']['source_id']['enum'] == ['L1']
    assert schema['additionalProperties'] is False


def test_partial_amendment_citation_requires_explicit_heading():
    evidence = [{'article': 1, 'doc_number': 'amending-law', 'quote': 'Sửa đổi có phạm vi', 'deep_link': 'https://example.org/law'}]
    context = '[L1]\n2. Sửa đổi, bổ sung một số khoản của Điều 12 như sau:\n1. Nội dung thay thế.'
    issues = []
    qa._linked_legal_citations('Theo Điều 12 [L1].', evidence, issues=issues, legal_context=context)
    assert not issues
    qa._linked_legal_citations('Theo Điều 13 [L1].', evidence, issues=issues, legal_context=context)
    assert issues


def test_hydration_passes_historical_date_to_repository(monkeypatch):
    class Chunks:
        def find_article_chunks(self, doc_id, pattern, limit, *, as_of_date):
            assert as_of_date == date(2020, 4, 5)
            return [('Quy tắc tại ngày được hỏi', 'law.D7.K1')]
    monkeypatch.setattr(qa_evidence, 'get_legal_chunks', Chunks)
    docs = qa_evidence.complete_legal_articles([Document(page_content='partial',
        metadata={'doc_id': 'law', 'path': 'law.D7.K1'})], '2020-04-05')
    assert docs[0].page_content == 'Quy tắc tại ngày được hỏi'


def test_consolidation_search_prefers_current_text_and_keeps_independent_other_regime(monkeypatch):
    current_title = 'Văn bản hợp nhất số 9/VBHN-X năm 2026 hợp nhất Luật Ví dụ'
    class Docs:
        def get(self, doc_id):
            return None

        def find_rows_by_title(self, name, as_of):
            return [('new', '9/VBHN-X', current_title, 'Văn bản hợp nhất'),
                    ('old', '1/2010/QH', 'Luật Ví dụ', 'Luật')]
    class Search:
        def search(self, query, **kwargs):
            if kwargs.get('doc_ids'):
                assert kwargs['doc_ids'] == ['new']
                return [RetrievedChunk(content='new text', metadata={'doc_id': 'new', 'title': current_title})]
            return [RetrievedChunk(content='old text', metadata={'doc_id': 'old', 'title': 'Luật Ví dụ'}),
                    RetrievedChunk(content='other regime', metadata={'doc_id': 'other', 'title': 'Luật Khác'})]
    monkeypatch.setattr(retriever, 'get_legal_docs', Docs)
    monkeypatch.setattr(retriever, 'get_legal_search', Search)
    monkeypatch.setattr(retriever, 'get_legal_chunks', lambda: None)
    docs = retriever.retrieve_general_legal('tình huống mới', ['Luật Ví dụ'], '2026-12-15')
    assert [d.page_content for d in docs] == ['new text', 'other regime']


def test_older_consolidation_cannot_discard_newer_governing_statute(monkeypatch):
    class Docs:
        def get(self, doc_id):
            return None

        def find_rows_by_title(self, name, as_of):
            return [('successor', '2/2030/QH', 'Luật Ví dụ', 'Luật'),
                    ('older', '1/VBHN-X', 'Văn bản hợp nhất số 1 hợp nhất Luật Ví dụ', 'Văn bản hợp nhất')]
    class Search:
        def search(self, query, **kwargs):
            if 'doc_ids' in kwargs:
                assert 'successor' in kwargs['doc_ids']
            return []
    monkeypatch.setattr(retriever, 'get_legal_docs', Docs)
    monkeypatch.setattr(retriever, 'get_legal_search', Search)
    monkeypatch.setattr(retriever, 'get_legal_chunks', lambda: None)
    assert retriever.retrieve_general_legal('thắc mắc', ['Luật Ví dụ'], '2031-01-01') == []


@pytest.mark.parametrize('proof,explicit', [(True, False), (False, False), (True, True)])
def test_only_verified_incorporated_amendment_article_is_deduplicated(monkeypatch, proof, explicit):
    from types import SimpleNamespace
    class Docs:
        def find_rows_by_title(self, name, as_of):
            return [('current', '9/VBHN-X', 'Văn bản hợp nhất số 9 hợp nhất Luật Ví dụ', 'Văn bản hợp nhất')]

        def get(self, doc_id):
            return SimpleNamespace(full_text=('Luật Ví dụ, được sửa đổi, bổ sung bởi:\n'
                '1. Luật số 77/2025/QH15 sửa đổi Luật Ví dụ.\nCăn cứ Hiến pháp.\nChương I\nNội dung') if proof else '')
    class Search:
        def search(self, query, **kwargs):
            if 'doc_ids' in kwargs:
                return [RetrievedChunk(content='Current consolidated rule', metadata={'doc_id': 'current'})]
            return [RetrievedChunk(content=heading, metadata={'doc_id': identity, 'doc_number': number}) for identity, number, heading in [
                ('incorporated', 'Luật số 77/2025/QH15', 'Điều 1. Sửa đổi, bổ sung Luật Ví dụ\nQuy tắc đã hợp nhất'),
                ('same_act_other_subject', '77/2025/QH15', 'Điều 2. Sửa đổi Luật Khác\nQuy tắc khác'),
                ('unverified', '88/2025/QH15', 'Điều 1. Sửa đổi Luật Ví dụ\nChưa xác minh hợp nhất')]]
    monkeypatch.setattr(retriever, 'get_legal_docs', Docs)
    monkeypatch.setattr(retriever, 'get_legal_search', Search)
    monkeypatch.setattr(retriever, 'get_legal_chunks', lambda: None)
    docs = retriever.retrieve_general_legal('Hỏi Luật Ví dụ' + (' theo 77/2025/QH15' if explicit else ''), ['Luật Ví dụ'], '2026-12-15')
    ids = {doc.metadata['doc_id'] for doc in docs}
    assert ('incorporated' in ids) is (not proof or explicit)
    assert {'current', 'same_act_other_subject', 'unverified'} <= ids


@pytest.mark.parametrize("question", [
    "Hết hạn hợp đồng rồi, khi nào công ty phải thanh toán sau chấm dứt?",
    "Tôi muốn thôi việc, khoản tiền còn lại được giải quyết thế nào?",
])
def test_termination_evidence_uses_retrieved_labor_identity(monkeypatch, question):
    law = dict(doc_id="labor", doc_num="45/2019/QH14")
    monkeypatch.setattr(qa_evidence, "evaluate_document_effectivity", lambda *a: type("Effect", (), {"ok_to_cite": True})())
    monkeypatch.setattr(qa_evidence, "resolve_labor_code_document", lambda *a: law)
    monkeypatch.setattr(qa_evidence, "get_legal_chunks", object)
    seen = []
    def exact(repo, resolved, articles, as_of_date=None):
        seen.extend(articles)
        return [Document(page_content="Căn cứ thanh toán", metadata={"doc_number": law["doc_num"], "article": 48})]
    monkeypatch.setattr(qa_evidence, "_exact_documents", exact)
    docs = [Document(page_content="Nguồn", metadata={"doc_number": "45/2019/QH14"})]
    assert qa_evidence.augment_legal_evidence(docs, question, "2026-12-15")
    assert 48 in seen
    seen.clear()
    unrelated = [Document(page_content="Nguồn", metadata={"doc_number": "other"})]
    assert qa_evidence.augment_legal_evidence(unrelated, question, "2026-12-15") == unrelated
    assert seen == []


def test_personal_leave_does_not_add_termination_settlement():
    assert 48 not in qa_evidence.topic_articles("Xin nghỉ việc riêng để kết hôn có hưởng lương không?")
