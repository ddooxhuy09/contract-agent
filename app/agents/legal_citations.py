"""Normalize legal citations into complete document entities (never split on /)."""

from __future__ import annotations

import re
import unicodedata
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

from app.schemas.contract import LegalCitation

# Atomic VN legal document number, e.g. 20/2023/TT-BCT, 145/2020/NĐ-CP, 45/2019/QH14
# (?<!\d) prevents matching "0/2023/..." inside "20/2023/..."
_DOC_NUM = r"(?<!\d)\d{1,4}/\d{4}/[A-ZĐ0-9.-]+"

_PREFIX = (
    r"(?:Thông\s*tư|Nghị\s*định|Quyết\s*định|Luật|Bộ\s*luật|Chỉ\s*thị|"
    r"Nghị\s*quyết|Thông\s*báo|Công\s*văn)\s+"
)

# Start of a citation entity in free text
_CITATION_START = re.compile(
    rf"(?:{_PREFIX})?{_DOC_NUM}|Điều\s+\d+(?:\s+(?:Bộ\s+)?luật[^\n\[\]:;.]{{0,40}})?",
    re.IGNORECASE,
)

_CHUNK_REF_IN_BRACKETS = re.compile(r"\[\s*([^\]|]+?)\s*\|\s*[^\]]+\]")
_BARE_CHUNK_REF = re.compile(r"\b\d{3,}:[A-Za-z0-9.]+\b")


def strip_internal_refs(text: str) -> str:
    """Remove chunk_ref / internal ids; keep human-readable doc numbers."""
    s = _CHUNK_REF_IN_BRACKETS.sub(lambda m: m.group(1).strip(), text or "")
    s = _BARE_CHUNK_REF.sub("", s)
    s = re.sub(r"\s{2,}", " ", s)
    s = re.sub(r"\s+([,.;:])", r"\1", s)
    return s.strip()


def _as_str_list(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        out: list[str] = []
        for item in value:
            if isinstance(item, str) and item.strip():
                out.append(item.strip())
            elif isinstance(item, dict):
                t = item.get("text") or item.get("point") or item.get("summary")
                if isinstance(t, str) and t.strip():
                    out.append(t.strip())
        return out
    return []


def citations_from_llm(value: Any) -> list[LegalCitation]:
    """Map LLM legal_citations array → LegalCitation(title, summary)."""
    if not value or not isinstance(value, list):
        return []
    out: list[LegalCitation] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        title = (
            item.get("title")
            or item.get("label")
            or item.get("name")
            or item.get("doc_number")
            or ""
        )
        title = strip_internal_refs(str(title)).strip()
        if not title:
            continue
        summary = item.get("summary")
        if summary is None:
            points = _as_str_list(item.get("points") or item.get("bullets") or [])
            summary = " ".join(points)
        summary = strip_internal_refs(str(summary or "")).strip()
        out.append(
            LegalCitation(
                title=title,
                summary=summary,
                doc_number=str(item.get("doc_number") or "").strip() or None,
                location=str(item.get("location") or "").strip() or None,
            )
        )
    return out


def citations_from_legal_basis_text(raw: str | None) -> list[LegalCitation]:
    """
    Structure a free-text legal_basis into complete citation entities.

    Uses document-number boundaries that cannot split inside '20/2023/TT-BCT'
    (unlike a naive \\d{1,3}/\\d{4}/ lookahead).
    """
    text = strip_internal_refs(raw or "")
    if not text:
        return []

    matches = list(_CITATION_START.finditer(text))
    if not matches:
        return [LegalCitation(title="Căn cứ pháp lý", summary=text)]

    citations: list[LegalCitation] = []
    for i, m in enumerate(matches):
        title = m.group(0).strip().rstrip(" :—–-")
        start_body = m.end()
        end_body = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start_body:end_body].strip()
        body = re.sub(r"^[\s:.—–\-]+", "", body).strip()
        # Drop trailing separators before next citation
        body = re.sub(r"[\s.;]+$", "", body).strip()
        citations.append(LegalCitation(title=title, summary=body))

    return citations


def resolve_legal_citations(
    llm_citations: Any,
    legal_basis: str | None,
) -> list[LegalCitation]:
    """Prefer structured LLM output; else structure legal_basis on the backend."""
    structured = citations_from_llm(llm_citations)
    if structured:
        return structured
    return citations_from_legal_basis_text(legal_basis)


def citations_to_legal_basis_line(citations: list[LegalCitation]) -> str | None:
    if not citations:
        return None
    parts = []
    for c in citations:
        if c.summary:
            parts.append(f"{c.title}: {c.summary}")
        else:
            parts.append(c.title)
    return "; ".join(parts) or None


_PATH_TOKEN = re.compile(r"^(C|M|TM|D|K)(\d+)$", re.IGNORECASE)
_POINT_TOKEN = re.compile(r"^[a-zđ]+$", re.IGNORECASE)


def format_path_location(path: str | None) -> dict[str, str | None]:
    """Turn the persisted ltree path into human-readable legal coordinates."""
    parts = (path or "").split(".")
    values: dict[str, str | None] = {
        "chapter": None,
        "section": None,
        "article": None,
        "clause": None,
        "point": None,
    }
    labels: list[str] = []
    for token in parts:
        match = _PATH_TOKEN.match(token)
        if match:
            prefix, number = match.groups()
            prefix = prefix.upper()
            if prefix == "C":
                values["chapter"] = f"Chương {number}"
                labels.append(values["chapter"])
            elif prefix == "M":
                values["section"] = f"Mục {number}"
                labels.append(values["section"])
            elif prefix == "TM":
                values["section"] = f"Tiểu mục {number}"
                labels.append(values["section"])
            elif prefix == "D":
                values["article"] = f"Điều {number}"
                labels.append(values["article"])
            elif prefix == "K":
                values["clause"] = f"Khoản {number}"
                labels.append(values["clause"])
        elif values["clause"] and _POINT_TOKEN.match(token):
            values["point"] = f"Điểm {token}"
            labels.append(values["point"])
    values["location"] = " > ".join(labels) or None
    return values


def _clean_quote(text: str) -> str:
    """Remove corpus-only Markdown markers while keeping the legal wording."""
    cleaned = re.sub(r"<!--.*?-->", " ", text or "", flags=re.DOTALL)
    cleaned = cleaned.replace("**", "").replace("__", "").replace("*", "")
    return re.sub(r"\s+", " ", cleaned).strip()


def extract_article_title(text: str | None) -> str | None:
    """Return the visible Điều heading used by VBPL's table of contents."""
    cleaned = re.sub(r"<!--.*?-->", " ", text or "", flags=re.DOTALL)
    cleaned = cleaned.replace("**", "").replace("__", "").replace("*", "")
    for line in cleaned.splitlines():
        line = re.sub(r"^\s*#+\s*", "", line).strip()
        if re.match(r"^Điều\s+\d+\s*[.:)]\s*\S", line, re.IGNORECASE):
            return re.sub(r"\s+", " ", line).strip()
    return None


def _fragment_quote(text: str, max_chars: int = 180) -> str:
    """Choose a short exact visible prefix so links stay within browser URL limits."""
    cleaned = _clean_quote(text)
    if len(cleaned) <= max_chars:
        return cleaned
    cut = cleaned[:max_chars]
    boundary = max(cut.rfind("."), cut.rfind(";"), cut.rfind(" "))
    return cut[: boundary if boundary >= 60 else max_chars].strip()


def build_text_fragment_url(source_url: str | None, quote_text: str | None) -> str | None:
    """Build a standards-based Scroll-to-Text Fragment URL."""
    if not source_url or not quote_text:
        return None
    parsed = urlsplit(source_url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    query = _toan_van_query(parsed.query)
    lines = [_clean_quote(re.sub(r"^\s*#+\s*", "", line)) for line in quote_text.splitlines()]
    lines = [line for line in lines if line]
    if not lines:
        return None
    encode = lambda text: quote(text, safe="").replace("-", "%2D")
    if len(lines) == 1 and len(lines[0]) <= 180:
        selector = encode(lines[0])
    else:
        start = _fragment_quote(lines[0], 80)
        end = lines[-1]
        if len(end) > 80:
            end = end[-80:].split(" ", 1)[-1]
        selector = f"{encode(start)},{encode(end)}"
    return urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, query, f":~:text={selector}")
    )


def _toan_van_query(query: str) -> str:
    """Always open the rendered full-text tab before applying an anchor."""
    values = [(key, value) for key, value in parse_qsl(query, keep_blank_values=True) if key != "tabs"]
    values.append(("tabs", "toan-van"))
    return urlencode(values)


def build_source_deep_link(
    source_url: str | None,
    source_element_id: str | None,
    quote_text: str | None,
    *,
    evidence_path: str | None = None,
) -> str | None:
    """Keep the DOM anchor as fallback and highlight the cited provision's full range."""
    text = _source_provision_text(quote_text, evidence_path) if quote_text else None
    link = build_text_fragment_url(source_url, text)
    if source_url and source_element_id:
        parsed = urlsplit(source_url.strip())
        if parsed.scheme in {"http", "https"} and parsed.netloc:
            return urlunsplit(
                (
                    parsed.scheme,
                    parsed.netloc,
                    parsed.path,
                    _toan_van_query(parsed.query),
                    quote(str(source_element_id).strip(), safe="-._~") + (urlsplit(link).fragment if link else ""),
                )
            )
    return link


def quote_is_complete_provision(quote: str, text: str, path: str) -> bool:
    """A short quote is sufficient only when it reproduces the entire addressed khoản/điểm."""
    if not re.search(r"(?:^|\.)K\d+(?:\.|$)", path):
        return False
    source = _source_provision_text(text, path)
    body = re.sub(r"^(?:\d+[a-zđ]?\.|(?:[a-zđ]|dd)[.)])\s+", "", source, flags=re.I)
    normalize = lambda value: " ".join(unicodedata.normalize("NFC", value).casefold().split())
    return bool(source.strip() and quote.strip() and normalize(quote) in {normalize(source), normalize(body)})


def _source_provision_text(text: str, path: str | None) -> str:
    """Scope link text only; do not alter the evidence shown to the judge."""
    cleaned = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    lines = [re.sub(r"^\s*#+\s*", "", line).replace("**", "").strip() for line in cleaned.splitlines() if line.strip()]
    location = format_path_location(path)
    for field, pattern in (("article", r"^Điều\s+(\d+[a-zđ]?)\s*[.:)]"),
                           ("clause", r"^(\d+[a-zđ]?)\.\s"),
                           ("point", r"^([a-zđ]|dd)[.)]\s")):
        coordinate = location[field]
        if not coordinate:
            continue
        expected = coordinate.split()[-1].lower().replace("dd", "đ")
        markers = [(i, match[1].lower().replace("dd", "đ")) for i, line in enumerate(lines)
                   if (match := re.match(pattern, line, re.I))]
        start = next((i for i, value in markers if value == expected), None)
        if start is not None:
            end = next((i for i, value in markers if i > start and value != expected), len(lines))
            lines = lines[start:end]
        elif markers:
            return ""
        if field == "clause":
            lines = [line for line in lines if not re.match(r"^Điều\s+\d+", line, re.I)]
    return "\n".join(lines)


def _doc_meta(doc: Any) -> tuple[dict, str]:
    if isinstance(doc, dict):
        meta = dict(doc.get("metadata") or doc)
        content = doc.get("content") or doc.get("page_content") or ""
        return meta, str(content)
    return dict(getattr(doc, "metadata", {}) or {}), str(getattr(doc, "page_content", "") or "")


_SCOPE_ARTICLE = re.compile(r"^\W*Điều\s+\d+\s*\.\s*(?:Phạm\s*vi|Đối\s*tượng)", re.IGNORECASE)


def scope_header(docs: list[Any], declared: list[str] | None = None) -> str:
    """«Phạm vi áp dụng» block placed before the law excerpts a judge / QA model reads.

    Lists each instrument once with its title (which names the people / work it governs),
    an excerpt of its Phạm vi / Đối tượng article when retrieved, and whether the contract's own
    «Căn cứ» names it. Evidence is left untouched: some such articles are real rules
    (e.g. who must pay accident insurance), so only the model can tell scope from rule.
    """
    titles: dict[str, str] = {}
    scopes: dict[str, str] = {}
    for doc in docs:
        meta, content = _doc_meta(doc)
        num = str(meta.get("doc_number") or meta.get("title") or "").strip()
        if not num:
            continue
        titles.setdefault(num, str(meta.get("title") or ""))
        if _SCOPE_ARTICLE.match(content.strip()):
            scopes.setdefault(num, re.sub(r"\s+", " ", content.strip())[:350])
    if not titles:
        return ""
    known = set(declared or [])
    lines = []
    for num, title in titles.items():
        tag = " [căn cứ do HĐ nêu, đã kiểm hiệu lực]" if num in known else (" [ngoài mục Căn cứ của HĐ]" if known else "")
        scope = f"\n  Trích phạm vi: {scopes[num]}" if num in scopes else ""
        lines.append(f"- {num}: {title}{tag}{scope}")
    return "### Phạm vi áp dụng của các văn bản bên dưới\n" + "\n".join(lines) + "\n\n"


def _article_key(meta: dict, location: dict) -> str:
    doc = str(meta.get("doc_number") or meta.get("title") or "").strip().lower()
    article = str(location.get("article") or "").strip().lower()
    return f"{doc}|{article}"


def ground_citations(
    llm_citations: Any,
    evidence_paths: Any,
    docs: list[Any],
    *,
    contract_text: str | None = None,
    as_of_date: str | None = None,
    max_citations: int = 4,
    strict: bool = False,
) -> list[LegalCitation]:
    """Attach citations only to retrieved documents, preserving legacy fallback.

    Drops sector-mismatched docs, recomputes status vs ``as_of_date``, and
    dedupes by provision in strict mode; legacy callers retain one citation per
    (doc, article) to avoid flooding the UI with sibling points.
    """
    from app.infrastructure.retrieval.scope_match import (
        doc_scope_text,
        is_sector_mismatch,
    )

    parsed = citations_from_llm(llm_citations)
    by_path: dict[str, tuple[dict, str]] = {}
    for doc in docs:
        meta, content = _doc_meta(doc)
        if contract_text and is_sector_mismatch(doc_scope_text(meta, content), contract_text):
            continue
        path = str(meta.get("path") or "").strip()
        if path:
            by_path[path] = (meta, content)
        if meta.get("evidence_chunks"):
            # A topic anchor merges an entire article. Preserve its real per-khoản
            # chunks so requesting K2 does not silently resolve to the first chunk K1.
            for source_text, source_path in meta.get("evidence_chunks") or []:
                source_path = str(source_path).strip()
                if source_path:
                    by_path[source_path] = ({**meta, "path": source_path}, str(source_text))

    requested = [str(p).strip() for p in (evidence_paths or []) if str(p).strip()]
    selected: list[tuple[dict, str, LegalCitation | None]] = []
    for path in requested:
        item = by_path.get(path)
        if item:
            selected.append((item[0], item[1], None))

    if not selected and parsed:
        for citation in parsed:
            needle = (citation.doc_number or citation.title).lower()
            article = re.search(r"điều\s+(\d+)\b", citation.title, re.I)
            clause = re.search(r"khoản\s+(\d+)\b", citation.title, re.I)
            instrument = re.sub(r"^điều\s+\d+\s*", "", needle).strip()
            for meta, content in by_path.values():
                doc_number = str(meta.get("doc_number") or "").lower()
                title = str(meta.get("title") or "").lower()
                location = format_path_location(meta.get("path"))
                if article and location["article"] != f"Điều {article[1]}":
                    continue
                if clause and location["clause"] != f"Khoản {clause[1]}":
                    continue
                if (doc_number and doc_number in needle) or (instrument and instrument in title):
                    selected.append((meta, content, citation))
                    break

    if strict:
        for citation in parsed:
            article = re.search(r"điều\s+(\d+)\b", citation.title, re.I)
            clause = re.search(r"khoản\s+(\d+)\b", citation.title, re.I)
            number_match = re.search(_DOC_NUM, citation.title, re.I)
            number = citation.doc_number or (number_match[0] if number_match else "")
            if (article or clause or number) and not any(
                (not article or format_path_location(meta.get("path"))["article"] == f"Điều {article[1]}")
                and (not clause or format_path_location(meta.get("path"))["clause"] == f"Khoản {clause[1]}")
                and (not number or str(meta.get("doc_number") or "").casefold() == number.casefold())
                for meta, _content, _matched in selected
            ):
                return []

    if not selected:
        if strict:
            return []
        # Still filter parsed LLM cites that name sector-mismatched instruments.
        if contract_text and parsed:
            filtered = []
            for c in parsed:
                blob = f"{c.title or ''} {c.doc_number or ''} {c.summary or ''}"
                if not is_sector_mismatch(blob, contract_text):
                    filtered.append(c)
            return filtered
        return parsed

    grounded: list[LegalCitation] = []
    seen_articles: set[str] = set()
    for meta, content, matched in selected:
        from app.agents.effectivity import evaluate_document_effectivity

        eff = evaluate_document_effectivity(meta, as_of_date)
        if not eff.ok_to_cite:
            # Never ground an answer on an expired / not-yet-effective instrument.
            continue
        path = str(meta.get("path") or "")
        location = format_path_location(path)
        quote_text = _clean_quote(trim_to_provision(content, khoan_of_path(path)))
        if not quote_text:
            continue
        key = path if strict else _article_key(meta, location)
        if key in seen_articles:
            continue
        seen_articles.add(key)
        title = str(meta.get("title") or (matched.title if matched else "Căn cứ pháp lý"))
        summary = matched.summary if matched else ""
        doc_number = str(meta.get("doc_number") or "").strip() or None
        source_url = str(meta.get("source_url") or "").strip() or None
        grounded.append(
            LegalCitation(
                title=title,
                summary=summary,
                doc_number=doc_number,
                location=location["location"],
                article=location["article"],
                clause=location["clause"],
                point=location["point"],
                quote=quote_text,
                source_url=source_url,
                deep_link=build_source_deep_link(
                    source_url,
                    str(meta.get("source_element_id") or "").strip() or None,
                    trim_to_provision(content, khoan_of_path(path), max_chars=10**6),
                    evidence_path=path,
                ),
                source_element_id=str(meta.get("source_element_id") or "").strip() or None,
                evidence_path=path or None,
                status=eff.status_label,
            )
        )
        if len(grounded) >= max_citations:
            break
    return grounded if strict else grounded or parsed


# ---------------------------------------------------------------------------
# Precise provision extraction + citation self-checks
# ---------------------------------------------------------------------------

_KHOAN_IN_PATH = re.compile(r"\.K(\d+)(?:\.|$)")
_MAX_QUOTE_CHARS = 1200


def khoan_of_path(path: str | None) -> int | None:
    m = _KHOAN_IN_PATH.search(path or "")
    return int(m.group(1)) if m else None


def trim_to_provision(text: str | None, khoan: int | None = None, *, max_chars: int = _MAX_QUOTE_CHARS) -> str:
    """Cut a corpus chunk down to its own Điều heading + khoản.

    Chunks run on into the next khoản and even the next Điều's ``## Điều N`` heading;
    quoting them verbatim is what produced long, repeated evidence.
    """
    cleaned = re.sub(r"<!--.*?-->", " ", text or "", flags=re.DOTALL).replace("**", "").replace("__", "")
    out: list[str] = []
    provision_started = False
    for raw in cleaned.splitlines():
        line = raw.strip()
        if not line:
            continue
        heading = re.match(r"^(?:#+\s*)?Điều\s+\d+\s*\.", line)
        if heading:
            if provision_started:
                break
            provision_started = True
        elif not re.fullmatch(
            r"(?:Luật|Bộ luật|Hiến pháp|Nghị định|Thông tư|Nghị quyết|Quyết định|Văn bản hợp nhất)\b[^.;:!?]*",
            line,
            re.I,
        ):
            provision_started = True
        m = re.match(r"^(\d+)\.\s", line)
        if khoan and m and int(m.group(1)) > khoan:
            break  # next khoản
        out.append(line)
    quote = "\n".join(out)
    if len(quote) > max_chars:
        cut = quote[:max_chars]
        nl = cut.rfind("\n")
        quote = (cut[:nl] if nl > max_chars // 2 else cut.rsplit(" ", 1)[0]).rstrip() + " …"
    return quote


def build_provision(rows: list[tuple], khoan: int | None = None, point: str | None = None) -> dict[str, str] | None:
    """Merge a provision, retaining uncut source text for its highlight link."""
    lines: list[str] = []
    for text, _path in rows:
        for line in trim_to_provision(text, khoan, max_chars=10**6).splitlines():
            if line not in lines:
                lines.append(line)
    if not lines:
        return None
    path = str(rows[0][1])
    if khoan and not point:
        path = re.sub(rf"(\.K{khoan})\..*$", r"\1", path)  # cite the khoản, not its first điểm
    text = "\n".join(lines)
    return {"quote": trim_to_provision(text, khoan), "path": path,
            "source_quote": trim_to_provision(text, khoan, max_chars=10**6)}


def citation_issues(c: LegalCitation) -> list[str]:
    """Consistency of article / clause / location / evidence_path / quote (empty = consistent)."""
    if not c.evidence_path:
        return ["chưa có evidence_path trong kho pháp điển nên chưa xác minh được vị trí trích dẫn"]
    loc = format_path_location(c.evidence_path)
    issues: list[str] = []
    for name in ("article", "clause", "point", "location"):
        have, want = getattr(c, name), loc.get(name)
        if have and want and have != want:
            issues.append(f"{name} «{have}» không khớp evidence_path ({want})")
    quote = c.quote or ""
    art = re.search(r"\d+", loc["article"] or "")
    head = re.match(r"\s*Điều\s+(\d+)", quote)
    if head and art and head.group(1) != art.group(0):
        issues.append("quote thuộc Điều khác với article")
    if len(re.findall(r"(?:^|\n)\s*#*\s*Điều\s+\d+\s*\.", quote)) > 1:
        issues.append("quote ghép nhiều Điều hoặc lặp tiêu đề")
    k = re.search(r"\d+", loc["clause"] or "")
    # Grounded quotes are whitespace-normalised by _clean_quote, so a khoản
    # marker can follow the article heading on the same line.
    if k and quote and not re.search(rf"(?<!\S){k.group(0)}\.\s", quote):
        issues.append(f"quote không chứa nội dung khoản {k.group(0)}")
    if len(quote) > _MAX_QUOTE_CHARS + 20:
        issues.append("quote quá dài")
    return issues


def evidence_confidence(citations: list[LegalCitation] | None, ceiling: float) -> tuple[float, list[str]]:
    """Cap a confidence by evidence quality: no citation / inconsistent citation → lower."""
    if not citations:
        return min(ceiling, 0.45), ["Không có căn cứ pháp lý đã xác minh trong kho."]
    cap, notes = ceiling, []
    for c in citations:
        issues = citation_issues(c)
        if issues:
            cap -= 0.1
            notes += [f"{c.article or c.title}: {i}" for i in issues]
    if not any(c.evidence_path and c.quote and not citation_issues(c) for c in citations):
        cap = min(cap, 0.45)
        notes.append("Không có căn cứ pháp lý đã xác minh trong kho.")
    return max(0.3, min(cap, ceiling)), notes
