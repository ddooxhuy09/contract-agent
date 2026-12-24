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


def test_lookup_indices_preserve_evidence_and_do_not_repair_a_wrong_source(monkeypatch, checker_review):
    state = qa._qa_input('Đối chiếu bản sửa.', 'c', 'standard')
    state['_contract_context'] = '[Điều 2] Văn bản hợp đồng đầy đủ.'
    state['_legal_context'] = '[L1] Quy tắc thứ nhất.\n\n[L2] Quy tắc thứ hai và ngoại lệ.'
    state['_legal_provisions'] = {
        'L1.1': {'source_id': 'L1', 'text': 'Quy tắc thứ nhất.'},
        'L2.1': {'source_id': 'L2', 'text': 'Quy tắc thứ hai và ngoại lệ.'},
    }
    result = {'answer': 'Một nhận định [L2] [L1] [L2].\nNhận định chưa ghi mã.',
              'cited_legal_sources': ['L1', 'L2'], 'proposals': [{'revised_text': 'Câu chữ cần kiểm.'}]}

    async def verifier(model, messages):
        payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0])
        assert payload['contract'] == state['_contract_context']
        assert payload['legal_sources'] == state['_legal_context']
        assert payload['provisions'] == state['_legal_provisions']
        assert payload['answer'] == result['answer'] and payload['proposals'] == result['proposals']
        assert payload['statement_source_ids'] == {'A1': ['L2', 'L1'], 'A2': [], 'P1': []}
        assert payload['source_provision_ids'] == {'L1': ['L1.1'], 'L2': ['L2.1']}
        return json.dumps(checker_review({'supported': True, 'in_scope': True, 'issues': [], 'contract_facts_supported': True,
                           'legal_claims': [{'claim_id': 'A1', 'source_id': 'L1', 'provision_ids': ['L2.1'],
                                             'comparison': 'Không được tự sửa source_id.'}],
                           'proposal_claims': {'P1': {'conditions_preserved': True, 'claims': [
                               {'source_id': 'L1', 'provision_ids': ['L1.1'], 'comparison': 'Đã đối chiếu.'}]}}}, messages))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **kw: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', verifier)
    assert asyncio.run(_real_grounding_feedback(result, state, False))


@pytest.mark.parametrize('failure', ['missing', 'duplicate', 'invented', 'uncovered', 'format_echo', None])
def test_structured_coverage_still_rejects_incomplete_or_unverified_checks(coverage_partition, monkeypatch, failure, checker_review):
    state = qa._qa_input('Quy tắc cho tình huống này là gì?', 'c', 'standard', '2026-12-15')
    state['_legal_context'] = '[L1] Quy tắc và ngoại lệ áp dụng.'
    state['_legal_provisions'] = {'L1.1': {'source_id': 'L1', 'text': 'Quy tắc'},
                                  'L1.2': {'source_id': 'L1', 'text': 'Ngoại lệ'}}
    checks = [{'provision_id': key, 'relevant': True, 'covered': True} for key in state['_legal_provisions']]
    verdict = dict(contract_facts_supported=True, supported=True, in_scope=True, issues=[], provision_checks=checks,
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
        if 'provision_checks' in verdict:
            verdict['provision_checks'] = coverage_partition(verdict['provision_checks'])
        return json.dumps(checker_review(verdict, messages))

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
    assert set(checks['properties']) == set(checks['required']) == set(parts)
    assert checks['additionalProperties'] is False
    assert all(value == {'type': 'string', 'enum': ['covered', 'uncovered', 'irrelevant']}
               for value in checks['properties'].values())
    assert 'supported' in schema['required'] and 'provision_checks' in schema['required']


@pytest.mark.parametrize('has_proposal', [False, True])
def test_legal_checker_proposal_fields_only_apply_to_proposals(has_proposal):
    statements = {'A1': 'Một nhận định pháp luật'}
    if has_proposal:
        statements['P1'] = 'Một câu chữ đề xuất'
    schema = qa._draft_check_schema(statements, {'L1.1': {'source_id': 'L1'}}, require_coverage=True)
    for key in ('contract_facts_supported', 'proposal_claims'):
        assert (key in schema['properties']) is has_proposal
        assert (key in schema['required']) is has_proposal
    assert schema['properties']['provision_checks']['required'] == ['L1.1']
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
    monkeypatch.setattr(qa_evidence, "get_legal_docs", lambda: None)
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


@pytest.mark.parametrize('question,expected', [
    ('Chấm dứt hợp đồng rồi nhưng vẫn cần bàn giao công cụ thì trách nhiệm thế nào?', True),
    ('Tôi thôi việc thì thời hạn thanh toán ra sao?', False),
    ('Xin nghỉ việc riêng để đi đám cưới.', False),
])
def test_handover_retrieves_general_duties_only_when_asked(question, expected):
    assert (5 in qa_evidence.topic_articles(question)) is expected


def test_notice_and_handover_intent_does_not_require_literal_quit_phrase():
    question = 'Hợp đồng không xác định thời hạn, đã báo trước và công ty muốn bàn giao thêm.'
    articles = qa_evidence.topic_articles(question)
    assert {35, 48, 5} <= set(articles)


def test_source_list_lead_is_an_independent_required_coverage_item(monkeypatch):
    lead = 'Điều 7. Điều kiện hỗ trợ\n1. Người còn đăng ký được hỗ trợ khi đủ các điều kiện sau đây:'
    text = lead + '\na) Có đủ thời gian tích lũy.\nb) Nộp hồ sơ đúng hạn.'
    doc = Document(page_content=text, metadata={'doc_number': 'SYNTHETIC', 'article': 7,
        'path': 'synthetic.D7.K1', 'evidence_chunks': [(text, 'synthetic.D7.K1')]})
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *a: [])
    monkeypatch.setattr(qa, '_general_legal_query', lambda *a: {})
    monkeypatch.setattr(qa, 'retrieve_legal', lambda *a, **k: [doc])
    monkeypatch.setattr(qa, 'complete_legal_articles', lambda docs, *a: docs)
    monkeypatch.setattr(qa, 'augment_legal_evidence', lambda docs, *a, **k: docs)
    monkeypatch.setattr(qa, 'augment_insurance_evidence', lambda docs, *a: docs)
    monkeypatch.setattr(qa, 'matching_law_blurbs', lambda *a: [])
    state=qa._qa_input('Muốn nhận khoản hỗ trợ này cần điều kiện nào?', 'lead-regression', 'standard')
    result=asyncio.run(qa._retrieve_node(state))
    parts=result['_legal_provisions']
    assert len(parts)==2
    assert parts['L1.1.lead']['text']==lead
    assert 'Có đủ thời gian tích lũy' in parts['L1.1']['text']
    schema=qa._draft_check_schema({'A1': 'Cần đủ điều kiện [L1].'}, parts, require_coverage=True)
    assert set(schema['properties']['provision_checks']['required']) == {'L1.1', 'L1.1.lead'}
    assert qa._decode_provision_checks({'L1.1': 'covered', 'L1.1.lead': 'irrelevant'}, parts) == {
        'covered': ['L1.1'], 'uncovered': [], 'irrelevant': ['L1.1.lead']}




@pytest.mark.parametrize('has_lead', [True, False])
def test_generator_receives_shared_conditions_without_reference_answers(monkeypatch, has_lead):
    seen=[]
    async def invoke(model,messages):
        seen.append(messages[-1].content)
        return json.dumps(dict(needs_clarification=False,clarification_question=None,
                               answer='Chưa đủ căn cứ để kết luận.',cited_legal_sources=[],cited_clauses=[],proposals=[]))
    monkeypatch.setattr(qa,'get_chat_model',lambda *a,**k: object())
    monkeypatch.setattr(qa,'ainvoke_masked',invoke)
    state=qa._qa_input('Tình huống nhận hỗ trợ cần kiểm tra gì?', 'shared-conditions', 'standard')
    state.update(_legal_context='[L1] Điều7. Người còn đăng ký được hỗ trợ khi đủ điều kiện.',
                 _contract_context='',_legal_provisions={})
    if has_lead:
        state['_legal_provisions']['L1.1.lead']={'source_id':'L1','path':'synthetic.D7.K1',
            'text':'1. Người còn đăng ký được hỗ trợ khi đủ điều kiện sau đây:'}
    asyncio.run(qa._generate_node(state))
    assert seen
    assert ('Lời dẫn chung của các khoản có danh sách điều kiện' in seen[0]) is has_lead
    if has_lead:
        assert state['_legal_provisions']['L1.1.lead']['text'] in seen[0]
        assert 'chưa rõ hoặc không áp dụng' in seen[0]
