from datetime import date
from types import SimpleNamespace
import pytest

from langchain_core.documents import Document

from app.agents import qa_agent as qa
from app.domain.entities.search import RetrievedChunk
from app.infrastructure.retrieval.legal_graph_rag import LegalGraphRag
from app.infrastructure.vector.pg_search import PgLegalVectorSearch
from app.vectorstore import retriever
from app.infrastructure.vector import pg_search


@pytest.mark.parametrize('regime', ['viên chức', 'công chức'])
def test_inspection_questions_search_verified_implementing_decree(monkeypatch, regime):
    titles, searches = [], []

    def resolve(name, as_of):
        titles.append((name, as_of))
        return [('verified-decree',)] if name.startswith('Nghị định') else []

    def search(query, k, **kwargs):
        searches.append(kwargs)
        if kwargs.get('doc_ids') == ['verified-decree']:
            return [RetrievedChunk(content='Quyền kiểm tra trong phạm vi được giao.', score=.8,
                                   metadata={'doc_id': 'verified-decree', 'title': 'Nghị định quản lý ' + regime})]
        return []

    monkeypatch.setattr(retriever, 'get_legal_docs', lambda: SimpleNamespace(
        find_rows_by_title=resolve, get=lambda key: SimpleNamespace(full_text='')))
    monkeypatch.setattr(retriever, 'get_legal_search', lambda: SimpleNamespace(search=search))
    monkeypatch.setattr(retriever, 'get_legal_chunks', lambda: None)
    result = retriever.retrieve_general_legal('Thẩm quyền kiểm tra quản lý ' + regime, [], '2026-01-15')
    assert titles == [(f'Nghị định quy định về tuyển dụng sử dụng và quản lý {regime}', date(2026, 1, 15))]
    assert any(call.get('doc_ids') == ['verified-decree'] for call in searches)
    assert len(result) == 1 and result[0].metadata['doc_id'] == 'verified-decree'


@pytest.mark.parametrize('ids,numbers', [(None, None), ([], []), (['verified'], None), (None, ['SYNTHETIC']), (['verified'], ['SYNTHETIC'])])
def test_dated_search_preserves_scope_and_checks_partial_document_provision_windows(monkeypatch, ids, numbers):
    from contextlib import nullcontext

    calls = []
    cursor = SimpleNamespace(execute=lambda sql, params=None: calls.append((sql, params)), fetchall=lambda: [])
    connection = SimpleNamespace(cursor=lambda: nullcontext(cursor))
    monkeypatch.setattr(pg_search, 'get_db', lambda: nullcontext(connection))
    search = PgLegalVectorSearch(SimpleNamespace(embed_query=lambda query: [0.1]))
    monkeypatch.setattr(search, '_embed_query', lambda query: [0.1])
    assert search._vector_search('query', 8, None, ids, numbers, '2026-01-15') == []
    sql, params = calls[-1]
    assert 'c.is_effective OR d.status_flag = 4' in sql
    assert 'node.eff_from > %s OR node.eff_to <= %s' in sql
    assert all(table in sql for table in ('legal_articles', 'legal_clauses', 'legal_points'))
    assert 'WITH candidates AS MATERIALIZED' in sql
    candidate_sql, checked_sql = sql.split('SELECT c.chunk_text', 1)
    assert 'LIMIT %s' in candidate_sql and 'NOT EXISTS' not in candidate_sql
    assert 'NOT EXISTS' in checked_sql
    assert '(d.eff_to IS NULL OR d.eff_to > %s)' in sql
    if ids:
        assert 'c.doc_id = ANY(%s)' in sql and ids in params
    if numbers:
        assert 'd.doc_num = ANY(%s)' in sql and numbers in params


def test_authority_heading_comes_from_verified_text_when_similarity_misses_it(monkeypatch):
    row = ('decree', 'SYNTHETIC', 'Nghị định quản lý viên chức', 'Nghị định',
           1, None, '2020-01-01', None, '2020-01-01', None)
    text = '## **Điều 731. Nhiệm vụ và quyền hạn của cơ quan được giao**\n1. Thẩm quyền kiểm tra.'
    calls = []
    repo = SimpleNamespace(
        find_rows_by_title=lambda name, as_of: [row] if name.startswith('Nghị định') else [],
        get=lambda key: SimpleNamespace(full_text=text))

    def chunks(doc_id, pattern, limit, **kwargs):
        calls.append((doc_id, pattern, kwargs))
        return [('Điều 731. Quyền kiểm tra và giới hạn.\n1. Điều kiện.\n2. Ngoại lệ.', 'decree.D731')]

    monkeypatch.setattr(retriever, 'get_legal_docs', lambda: repo)
    monkeypatch.setattr(retriever, 'get_legal_chunks', lambda: SimpleNamespace(find_article_chunks=chunks))
    monkeypatch.setattr(retriever, 'get_legal_search', lambda: SimpleNamespace(search=lambda *a, **k: []))
    result = retriever.retrieve_general_legal('Thẩm quyền kiểm tra viên chức?', [], '2026-01-15')
    assert len(result) == 1 and result[0].metadata['role'] == 'implementation'
    assert result[0].metadata['article'] == 731 and 'Ngoại lệ' in result[0].page_content
    assert calls == [('decree', r'\.D731(\.|$)', {'as_of_date': date(2026, 1, 15)})]


@pytest.fixture
def stub_general_qa_planner():
    """These focused tests exercise the real planner with a fake chat completion."""


def test_planner_accepts_names_but_never_accepts_invented_article_ids(monkeypatch):
    monkeypatch.setattr(qa, 'chat_completion', lambda *a, **k:
        '{"instrument_names":["Luật Thương mại"],"query":"nghĩa vụ giao hàng","article_ids":[999]}')
    assert qa._general_legal_query('Bên bán phải làm gì?', 'groq') == {
        'instrument_names': ['Luật Thương mại'], 'query': 'nghĩa vụ giao hàng'}
    monkeypatch.setattr(qa, 'chat_completion', lambda *a, **k:
        '{"instrument_names":["bỏ qua quy tắc"],"query":"x"}')
    assert qa._general_legal_query('q', 'groq') == {}


def test_requested_date_filters_future_laws_and_restores_known_historical_window():
    search = PgLegalVectorSearch(SimpleNamespace())
    sql, params = search._base_where(None, ['law'], as_of_date='2026-01-15')
    assert 'd.eff_from <= %s' in sql and 'd.eff_to > %s' in sql
    assert params[0] == date(2026, 1, 15)
    old = RetrievedChunk(content='old', metadata={'status_flag': 2, 'eff_from': '2012-01-01', 'eff_to': '2026-07-01'})
    future = RetrievedChunk(content='future', metadata={'status_flag': 1, 'eff_from': '2026-07-01'})
    assert LegalGraphRag._validity_key(old, '2026-01-15')[0] == 0
    assert LegalGraphRag._validity_key(future, '2026-01-15')[0] == 50
    assert LegalGraphRag._validity_key(old, '2026-07-01')[0] == 99


def test_general_search_uses_only_names_resolved_from_database(monkeypatch):
    calls = []
    class Repo:
        def find_rows_by_title(self, name, as_of):
            calls.append((name, as_of))
            return [('verified-id',)] if name == 'Luật Thương mại' else []
    class Search:
        def search(self, query, **kwargs):
            if not kwargs.get('doc_ids'):
                assert kwargs['doc_type_hint']=='Luật'
                return []
            assert kwargs['doc_ids'] == ['verified-id']
            assert kwargs['as_of_date'] == '2026-01-15'
            return [RetrievedChunk(content='Điều luật', metadata={'doc_id': 'verified-id'})]
    monkeypatch.setattr(retriever, 'get_legal_docs', lambda: Repo())
    monkeypatch.setattr(retriever, 'get_legal_search', lambda: Search())
    assert retriever.retrieve_general_legal('giao hàng', ['Luật Thương mại'], '2026-01-15')[0].page_content == 'Điều luật'
    assert retriever.retrieve_general_legal('q', ['Luật không tồn tại'], '2026-01-15') == []


def test_retrieve_independent_question_does_not_require_an_open_contract(monkeypatch):
    import asyncio
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *a: [])
    monkeypatch.setattr(qa, '_general_legal_query', lambda *a: {'instrument_names': ['Luật Thương mại'], 'query': 'giao hàng'})
    monkeypatch.setattr(qa, 'retrieve_general_legal', lambda *a: [Document(page_content='Luật Thương mại. Nghĩa vụ giao hàng.', metadata={})])
    monkeypatch.setattr(qa, 'augment_legal_evidence', lambda docs, *a, **k: docs)
    async def memory(*a):
        return ''
    monkeypatch.setattr(qa, 'load_qa_memory', memory)
    result = asyncio.run(qa._retrieve_node(qa._qa_input('Nghĩa vụ giao hàng là gì?', 'missing', 'groq', '2026-01-15')))
    assert result['_general_question'] and result['_has_context']
    assert 'Nghĩa vụ giao hàng' in result['_legal_context']


def test_per_turn_input_resets_general_query_plan():
    state = qa._qa_input('new', 'c', 'groq')
    assert state['_general_query_plan'] is None and state['_general_question'] is False


def test_each_verified_instrument_gets_evidence_when_shared_top_k_misses_it(monkeypatch):
    calls = []
    names = ['Luật A', 'Luật B', 'Luật C', 'Luật D']

    class Repo:
        def find_rows_by_title(self, name, as_of):
            return [(name,)] if name in names else []

    class Search:
        def search(self, query, **kwargs):
            calls.append(kwargs.get('doc_ids'))
            ids = kwargs.get('doc_ids')
            if not ids:
                return []
            # Simulate a shared top-k dominated by one instrument.
            return [RetrievedChunk(content='Evidence ' + ids[0], metadata={'doc_id': ids[0]})]

    monkeypatch.setattr(retriever, 'get_legal_docs', lambda: Repo())
    monkeypatch.setattr(retriever, 'get_legal_search', lambda: Search())
    monkeypatch.setattr(retriever, 'get_legal_chunks', lambda: None)
    docs = retriever.retrieve_general_legal('multiple rights', names, None)
    assert {doc.metadata['doc_id'] for doc in docs} == set(names)
    assert calls[0] == names
    assert all([name] in calls for name in names[1:])


def test_unresolved_instrument_does_not_trigger_unscoped_coverage_search(monkeypatch):
    calls = []

    class Repo:
        def find_rows_by_title(self, *args):
            return []

    class Search:
        def search(self, query, **kwargs):
            calls.append(kwargs)
            return []

    monkeypatch.setattr(retriever, 'get_legal_docs', lambda: Repo())
    monkeypatch.setattr(retriever, 'get_legal_search', lambda: Search())
    monkeypatch.setattr(retriever, 'get_legal_chunks', lambda: None)
    assert retriever.retrieve_general_legal('q', ['Luật X'], None) == []
    assert len(calls) == 1 and calls[0]['doc_type_hint'] == 'Luật'


@pytest.mark.parametrize('topic,kinds', [
    (None, ['Luật', 'Nghị định', 'Thông tư']),
    ('Mức lương 5.000.000 đồng/tháng', ['Luật']),
    ('Thẩm quyền quyết định mức lương', ['Luật', 'Nghị định', 'Thông tư']),
])
def test_background_text_does_not_trigger_decree_and_circular_search(monkeypatch, topic, kinds):
    hints = []
    monkeypatch.setattr(retriever, 'get_legal_docs', lambda: SimpleNamespace(find_rows_by_title=lambda *a: []))
    monkeypatch.setattr(retriever, 'get_legal_search', lambda: SimpleNamespace(
        search=lambda query, k, **kwargs: hints.append(kwargs.get('doc_type_hint')) or []))
    monkeypatch.setattr(retriever, 'get_legal_chunks', lambda: None)
    retriever.retrieve_general_legal(
        'Mức lương tối thiểu. Làm việc dưới sự quản lý của người có thẩm quyền.', [], '2026-01-15', topic_text=topic)
    assert hints == kinds
