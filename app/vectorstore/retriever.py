
import re

from langchain_core.documents import Document

from app.core.settings import get_settings
from app.infrastructure.retrieval.context import get_contract_search, get_graph_rag, get_legal_search, get_legal_docs, get_legal_chunks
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


def retrieve_general_legal(query: str, instrument_names: list[str], as_of_date: str | None, *, requested_articles: tuple[int, ...] = ()) -> list[Document]:
    """Resolve model-suggested names in the corpus; never accept invented article IDs."""
    repo = get_legal_docs()
    resolved = [repo.find_rows_by_title(name, parse_as_of(as_of_date)) for name in instrument_names[:2]]
    instruments = [row for group in resolved for row in group]
    doc_ids = list(dict.fromkeys(row[0] for row in instruments))
    search = get_legal_search()
    hits = search.search(query, k=8, min_score=0.0, doc_ids=doc_ids, as_of_date=as_of_date) if doc_ids else []
    # A verified title can still be the planner's wrong choice of legal regime.
    # Keep an independent statutory search so that choice cannot exclude the governing law.
    recovered = search.search(query, k=4, min_score=0.0, doc_type_hint="Luật", as_of_date=as_of_date)
    hits = recovered + hits
    docs = _as_documents(hits)
    chunks = get_legal_chunks()
    if chunks is None:
        return docs
    expanded, seen = [], set()
    # A user's explicit article reference is looked up in a corpus-verified instrument, never from gold.
    for row in instruments:
        for number in requested_articles[:4]:
            parts = chunks.find_article_chunks(row[0], rf"\.D{number}(\.|$)", 64)
            if parts and len(row) >= 10:
                key = (row[0], str(number))
                if key in seen:
                    continue
                seen.add(key)
                expanded.append(Document(page_content="\n".join(dict.fromkeys(t for t, _ in parts)), metadata={
                    **dict(zip(("doc_id", "doc_num", "title", "doc_type", "status_flag", "eff_flag", "eff_from", "eff_to", "issue_date", "source_url"), row)),
                    "doc_number": row[1], "path": parts[0][1], "article": number, "role": "requested_article",
                    "evidence_paths": [p for _, p in parts], "evidence_chunks": parts,
                }))
    # Calendar calculations need the general counting rule as well as the sector's duration.
    if (re.search(r"thời\s*hạn", query, re.I) and re.search(r"\d{1,2}/\d{1,2}/\d{4}", query)
            and re.search(r"Bộ\s*luật\s*Dân\s*sự|\bBLDS\b|(?:hợp\s*đồng|giao\s*dịch)\s*dân\s*sự", query, re.I)):
        for row in repo.find_rows_by_title("Bộ luật Dân sự", parse_as_of(as_of_date)):
            if len(row) < 10 or row[1] != "91/2015/QH13":
                continue
            for number in (145, 147, 148):
                parts = chunks.find_article_chunks(row[0], rf"\.D{number}(\.|$)", 64)
                if parts and len(row) >= 10:
                    key = (row[0], str(number))
                    if key in seen:
                        continue
                    seen.add(key)
                    expanded.append(Document(page_content="\n".join(dict.fromkeys(t for t, _ in parts)), metadata={
                        **dict(zip(("doc_id", "doc_num", "title", "doc_type", "status_flag", "eff_flag", "eff_from", "eff_to", "issue_date", "source_url"), row)),
                        "doc_number": row[1], "path": parts[0][1], "article": number, "role": "time_calculation",
                        "evidence_paths": [p for _, p in parts], "evidence_chunks": parts,
                    }))
    # Hydrate only articles found by search, never a model-invented article ID.
    for doc in docs:
        meta = doc.metadata
        article = re.search(r"(?:^|\.)D(\d+)(?:\.|$)", meta.get("path") or "", re.I)
        key = (meta.get("doc_id"), article[1] if article else None)
        if not all(key):
            expanded.append(doc)
            continue
        if key in seen:
            continue
        seen.add(key)
        parts = chunks.find_article_chunks(key[0], rf"\.D{key[1]}(\.|$)", 64)
        if parts:
            doc = Document(page_content="\n".join(dict.fromkeys(text for text, _ in parts)), metadata={
                **meta, "article": int(key[1]), "evidence_paths": [path for _, path in parts],
                "evidence_chunks": parts,
            })
        expanded.append(doc)
    # Follow one hop of explicit same-instrument references, with a small evidence budget.
    for doc in list(expanded):
        for number in re.findall(r"Điều\s+(\d+)\s+của\s+(?:Bộ\s+luật|Luật)\s+này", doc.page_content, re.I)[:4]:
            key = (doc.metadata.get("doc_id"), number)
            if not key[0] or key in seen:
                continue
            seen.add(key)
            parts = chunks.find_article_chunks(key[0], rf"\.D{number}(\.|$)", 64)
            if parts:
                expanded.append(Document(page_content="\n".join(dict.fromkeys(t for t, _ in parts)), metadata={
                    **doc.metadata, "path": parts[0][1], "article": int(number), "role": "cross_reference",
                    "evidence_paths": [p for _, p in parts], "evidence_chunks": parts,
                }))
            if sum(d.metadata.get("role") == "cross_reference" for d in expanded) >= 4:
                return expanded
    return expanded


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
