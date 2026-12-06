
from langchain_core.documents import Document

from app.core.settings import get_settings
from app.infrastructure.retrieval.context import get_contract_search, get_graph_rag, get_legal_search, get_legal_docs
from app.core.dates import parse_as_of


def _as_documents(hits) -> list[Document]:
    """Convert RetrievedChunk -> Document, preserving score in metadata so graph
    nodes can rerank / decide whether retrieval is strong enough."""
    docs = []
    for h in hits:
        meta = dict(h.metadata or {})
        if getattr(h, "score", None) is not None:
            meta["score"] = h.score
        docs.append(Document(page_content=h.content, metadata=meta))
    return docs


def retrieve_contract(query: str, contract_id: str, k: int | None = None) -> list[Document]:
    settings = get_settings()
    hits = get_contract_search().search(query, contract_id, k or settings.top_k_retrieval)
    return _as_documents(hits)


def retrieve_general_legal(query: str, instrument_names: list[str], as_of_date: str | None) -> list[Document]:
    """Resolve model-suggested names in the corpus; never accept invented article IDs."""
    repo = get_legal_docs()
    doc_ids = list(dict.fromkeys(row[0] for name in instrument_names[:2]
        for row in repo.find_rows_by_title(name, parse_as_of(as_of_date))))
    if not doc_ids:
        return []
    hits = get_legal_search().search(query, k=8, min_score=0.0, doc_ids=doc_ids, as_of_date=as_of_date)
    return _as_documents(hits)


def retrieve_legal(
    query: str,
    k: int = 3,
    *,
    title: str | None = None,
    summary: str | None = None,
    contract_type: str | None = None,
    as_of_date: str | None = None,
) -> list[Document]:
    """Hybrid PG + optional GraphRAG hydrate. Prefer title/summary for rewrite.

    ``as_of_date`` is the date whose law applies (ISO ``YYYY-MM-DD`` or ``dd/mm/yyyy``);
    ``None`` means today.
    """
    rag = get_graph_rag()
    if rag is not None:
        hits = rag.retrieve_for_clause(
            title or query,
            summary,
            contract_type=contract_type,
            k_seed=k,
            max_total=max(k * 2, 8),
            as_of_date=as_of_date,
        )
        return _as_documents(hits)

    settings = get_settings()
    hits = get_legal_search().search(query, k, min_score=settings.similarity_threshold)
    if not hits:
        hits = get_legal_search().search(query, k, min_score=0.0)
    return _as_documents(hits)


def format_legal_context(docs: list[Document], max_chars: int = 7000) -> str:
    """Structured context when GraphRAG metadata roles are present."""
    from app.domain.entities.search import RetrievedChunk
    from app.infrastructure.retrieval.legal_graph_rag import LegalGraphRag

    chunks = [
        RetrievedChunk(content=d.page_content, score=None, metadata=dict(d.metadata or {}))
        for d in docs
    ]
    if any(c.metadata.get("role") for c in chunks):
        return LegalGraphRag.format_context(chunks, max_chars=max_chars)
    return "\n\n".join(d.page_content for d in docs)[:max_chars]
