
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
    dated = {"as_of_date": parse_as_of(as_of_date)} if as_of_date else {}
    repo = get_legal_docs()
    resolved = [repo.find_rows_by_title(name, parse_as_of(as_of_date)) for name in instrument_names[:4]]
    resolved = [group[:1] if group and len(group[0]) >= 4 and group[0][3] == 'Văn bản hợp nhất'
                else group for group in resolved]
    instruments = [row for group in resolved for row in group]
    doc_ids = list(dict.fromkeys(row[0] for row in instruments))
    search = get_legal_search()
    hits = search.search(query, k=8, min_score=0.0, doc_ids=doc_ids, as_of_date=as_of_date) if doc_ids else []
    # A shared top-k must not exclude an instrument requested for a separate right.
    for group in resolved:
        group_ids = list(dict.fromkeys(row[0] for row in group))
        if group_ids and group_ids != doc_ids and not any(
                (hit.metadata or {}).get('doc_id') in group_ids for hit in hits):
            hits += search.search(query, k=1, min_score=0.0, doc_ids=group_ids, as_of_date=as_of_date)

    # A verified title can still be the planner's wrong choice of legal regime.
    # Keep an independent statutory search so that choice cannot exclude the governing law.
    recovered = search.search(query, k=4, min_score=0.0, doc_type_hint="Luật", as_of_date=as_of_date)
    # A framework statute alone may omit coercive powers or implementation/transition rules.
    if re.search(r'cưỡng\s*chế|áp\s*giải|thẩm\s*quyền|chuyển\s*tiếp|tên\s*gọi|thuật\s*ngữ', query, re.I):
        for kind in ("Nghị định", "Thông tư"):
            recovered += search.search(query, k=2, min_score=0.0, doc_type_hint=kind, as_of_date=as_of_date)
            if (re.search(r'xét\s*nghiệm', query, re.I) and re.search(r'ma\s*túy', query, re.I)
                    and re.search(r'cưỡng\s*chế|áp\s*giải|không\s*(?:đồng\s*ý|chấp\s*hành)|từ\s*chối', query, re.I)):
                recovered += search.search(
                    'Trình tự thủ tục xét nghiệm chất ma túy người không chấp hành yêu cầu áp giải',
                    k=2, min_score=0.0, doc_type_hint=kind, as_of_date=as_of_date)
    regimes = {re.sub(r'\s+', ' ', name.casefold()) for name in re.findall(r'\b(?:viên|công)\s*chức\b', query, re.I)}
    if regimes and re.search(r'không\s*hoàn\s*thành\s*nhiệm\s*vụ|xếp\s*loại|phân\s*loại\s*đánh\s*giá', query, re.I):
        # Evaluation consequences may be contractual termination, not disciplinary dismissal.
        recovered += search.search(
            query + '\nHậu quả đánh giá không hoàn thành nhiệm vụ và đơn phương chấm dứt hợp đồng làm việc',
            k=2, min_score=0.0, **({'doc_ids': doc_ids} if doc_ids else {'doc_type_hint': 'Luật'}), as_of_date=as_of_date)
    authority_articles = []
    if regimes and re.search(r'thẩm\s*quyền|thanh\s*tra|kiểm\s*tra', query, re.I):
        # Framework statutes can leave management/inspection powers to implementing decrees.
        for regime in sorted(regimes):
            rows = repo.find_rows_by_title(
                f'Nghị định quy định về tuyển dụng sử dụng và quản lý {regime}', parse_as_of(as_of_date))
            ids = list(dict.fromkeys(row[0] for row in rows))
            if ids:
                recovered += search.search(query, k=4, min_score=0.0, doc_ids=ids, as_of_date=as_of_date)
                for row in rows:
                    stored = repo.get(row[0])
                    # One similarity ranking can miss another authority's powers in the same decree.
                    numbers = re.findall(
                        r'(?im)^\s*(?:#{1,3}\s*)?(?:\*\*)?Điều\s+(\d+)\.\s*Nhiệm\s*vụ\s*và\s*quyền\s*hạn\b',
                        (stored.full_text or '') if stored else '',
                    )
                    authority_articles.extend((row, int(number)) for number in dict.fromkeys(numbers))
    if regimes:
        # Independent recovery must not substitute a different public-service regime.
        # Mixed amendment laws and cross-regime questions keep every matching regime.
        recovered = [hit for hit in recovered if not (
            source_regimes := {re.sub(r'\s+', ' ', name.casefold()) for name in re.findall(
                r'\b(?:viên|công)\s*chức\b', (hit.metadata or {}).get('title') or '', re.I)}
        ) or source_regimes & regimes]
    consolidated = [row for row in instruments if len(row) >= 4 and row[3] == 'Văn bản hợp nhất']
    if consolidated:
        def subject(title):
            title = re.sub(r'^Văn bản hợp nhất .*? hợp nhất ', '', title or '', flags=re.I)
            title = re.sub(r'\s+(?:số\s+)?\d.*$', '', title, flags=re.I)
            return re.sub(r'[,\s]+', ' ', title).strip().casefold()
        subjects = {subject(row[2]) for row in consolidated}
        incorporated = {}
        number_pattern = r'\b\d+/\d{4}/[A-ZĐ0-9-]+\b'
        for row in consolidated:
            stored = repo.get(row[0])
            preamble = re.split(r'(?im)^\s*(?:#{1,3}\s*)?(?:\*\*)?(?:Điều\s+\d+|Chương\s+[IVXLCDM\d]+)\b',
                                (stored.full_text or '') if stored else '', maxsplit=1)[0]
            amendments = re.search(r'được\s+sửa\s*đổi,\s*bổ\s*sung\s+bởi\s*:(.*?)(?:\n\s*Căn cứ|\Z)', preamble, re.I | re.S)
            if amendments:
                incorporated[subject(row[2])] = set(re.findall(number_pattern, amendments[1], re.I))

        def incorporated_article(hit):
            meta = hit.metadata or {}
            number = re.search(number_pattern, meta.get('doc_number') or meta.get('doc_num') or '', re.I)
            if not number or number[0].casefold() in query.casefold() or meta.get('doc_id') in doc_ids:
                return False
            heading = re.sub(r'[,\s]+', ' ', hit.content.strip().split('\n', 1)[0]).casefold()
            return bool(re.search(r'sửa\s*đổi|bổ\s*sung', heading) and any(
                name in heading and number[0].casefold() in {n.casefold() for n in numbers}
                for name, numbers in incorporated.items()))

        recovered = [hit for hit in recovered if subject((hit.metadata or {}).get('title')) not in subjects
                     or (hit.metadata or {}).get('doc_id') in doc_ids]
        # Drop only an amendment article explicitly incorporated by this complete consolidated text.
        recovered = [hit for hit in recovered if not incorporated_article(hit)]
    hits = hits + recovered if consolidated else recovered + hits
    docs = _as_documents(hits)
    chunks = get_legal_chunks()
    if chunks is None:
        return docs
    expanded, seen = [], set()
    # A user's explicit article reference is looked up in a corpus-verified instrument, never from gold.
    article_requests = [(row, number, 'requested_article') for row in instruments for number in requested_articles[:4]]
    article_requests += [(row, number, 'implementation') for row, number in authority_articles]
    for row, number, role in article_requests:
        parts = chunks.find_article_chunks(row[0], rf"\.D{number}(\.|$)", 64, **dated)
        if parts and len(row) >= 10:
            key = (row[0], str(number))
            if key in seen:
                continue
            seen.add(key)
            expanded.append(Document(page_content="\n".join(dict.fromkeys(t for t, _ in parts)), metadata={
                **dict(zip(("doc_id", "doc_num", "title", "doc_type", "status_flag", "eff_flag", "eff_from", "eff_to", "issue_date", "source_url"), row)),
                "doc_number": row[1], "path": parts[0][1], "article": number, "role": role,
                "evidence_paths": [p for _, p in parts], "evidence_chunks": parts,
            }))
    # Calendar calculations need the general counting rule as well as the sector's duration.
    if (re.search('thời\\s*hạn', query, re.I) and re.search('Bộ\\s*luật\\s*Dân\\s*sự|\\bBLDS\\b|(?:hợp\\s*đồng|giao\\s*dịch)\\s*dân\\s*sự|thỏa\\s*thuận\\s+(?:có\\s+)?thời\\s*hạn|thỏa\\s*thuận(?:(?!lao\\s*động|bảo\\s*hiểm)[^.?!\\n]){0,180}\\bcó\\s*thời\\s*hạn', query, re.I)):
        for row in repo.find_rows_by_title("Bộ luật Dân sự", parse_as_of(as_of_date)):
            if len(row) < 10 or row[1] != "91/2015/QH13":
                continue
            for number in (145, 147, 148):
                parts = chunks.find_article_chunks(row[0], rf"\.D{number}(\.|$)", 64, **dated)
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
        parts = chunks.find_article_chunks(key[0], rf"\.D{key[1]}(\.|$)", 64, **dated)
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
            parts = chunks.find_article_chunks(key[0], rf"\.D{number}(\.|$)", 64, **dated)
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
    hits = get_legal_search().search(query, k, min_score=settings.similarity_threshold, as_of_date=as_of_date)
    if not hits:
        hits = get_legal_search().search(query, k, min_score=0.0, as_of_date=as_of_date)
    return _as_documents(hits)


def format_legal_context(docs: list[Document], max_chars: int | None = 7000) -> str:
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
