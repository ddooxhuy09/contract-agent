from datetime import date
from types import SimpleNamespace
import pytest

from langchain_core.documents import Document

from app.agents import qa_agent as qa
from app.domain.entities.search import RetrievedChunk
from app.infrastructure.retrieval.legal_graph_rag import LegalGraphRag
from app.infrastructure.vector.pg_search import PgLegalVectorSearch
from app.vectorstore import retriever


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
