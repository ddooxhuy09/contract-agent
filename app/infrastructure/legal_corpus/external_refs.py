"""Resolve explicit cross-document citations without guessing an instrument's edition."""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Callable

from app.infrastructure.legal_corpus.internal_refs import (
    citation_body,
    normalize_citation_text,
    external_list_spans,
    parse_internal_refs,
    resolve_structural_ref,
)
from app.infrastructure.legal_corpus.muc_luc_paths import MucLucIndex

_TYPE = r"(?:Bộ\s+luật|Luật|Nghị\s+định|Thông\s+tư(?:\s+liên\s+tịch)?|Nghị\s+quyết|Quyết\s+định|Pháp\s+lệnh|Chỉ\s+thị)"
_NUMBER = r"\d{1,5}/\d{4}/[\wĐđ]+(?:[-.][\wĐđ]+)*"
_INSTRUMENT = re.compile(
    rf"{_TYPE}\b(?:(?!\b(?:{_TYPE}|điều|khoản|điểm)\b)[^\n.;:]){{0,100}}?(?:\bsố\s+)?(?P<number>{_NUMBER})",
    re.I,
)
_LINK = re.compile(
    r"\[(?P<label>[^\]\n]+)\]\(https?://(?:[\w-]+\.)?vbpl\.vn/[^\s)]*?[?&](?:ItemID|id)=(?P<id>\d+)[^\s)]*\)",
    re.I,
)
_TOKEN = r"(?:\b(?:các|từ|đến|và|hoặc|của|này|điều|khoản|điểm|chương|[ivxlc]+|\d+|[a-zđ])\b|[, \t])"
_TAIL = re.compile(rf"(?P<refs>{_TOKEN}+)\s*$", re.I)
_LEVEL = re.compile(r"\b(?:điều|khoản|điểm|chương)\b", re.I)
_NAMED = re.compile(
    rf"{_TYPE}\b(?!\s+(?:này|trên)\b)(?:(?!\b(?:{_TYPE}|điều|khoản|điểm)\b)[^\n.;:]){{0,100}}",
    re.I,
)


def normalize_doc_number(value: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", value)).upper()


def document_number_index(
    documents: list[tuple[str, str | None]],
) -> dict[str, list[str]]:
    by_number: dict[str, set[str]] = defaultdict(set)
    for root, number in documents:
        if number:
            by_number[normalize_doc_number(number)].add(root)
    return {number: sorted(roots) for number, roots in by_number.items()}


def citation_targets(text: str, *, details: bool = False) -> list[tuple]:
    """Return (identifier kind, identifier, provision phrase), keeping each span local."""
    text = normalize_citation_text(text)
    markers = [
        (m.start(), m.end(), "id", m.group("id"), m.group("label"))
        for m in _LINK.finditer(text)
    ]
    markers += [
        (m.start(), m.end(), "number", m.group("number"), m.group(0))
        for m in _INSTRUMENT.finditer(text)
        if not any(a <= m.start() < b for a, b, *_ in markers)
    ]
    markers += [
        (m.start(), m.end(), "named", m.group(0).strip(), m.group(0))
        for m in _NAMED.finditer(text)
        if not any(a <= m.start() < b for a, b, *_ in markers)
    ]
    markers.sort()
    list_spans = external_list_spans(text)
    result = []
    previous_end = 0
    for start, end, kind, identifier, label in markers:
        prefix = text[max(previous_end, start - 512) : start].rstrip(" *[")
        # A linked label may itself contain the provision before the instrument name.
        if label and kind == "id":
            instrument = re.search(_TYPE, label, re.I)
            prefix += " " + (label[: instrument.start()] if instrument else label)
        tail = _TAIL.search(prefix)
        if tail and _LEVEL.search(tail.group("refs")):
            phrase = tail.group("refs")
            if parse_internal_refs("theo " + phrase, allow_external=True) or re.search(
                r"\b(?:điều|khoản|điểm|chương)\s+(?:\d+\w*|[ivxlc]+|[a-zđ])\b",
                phrase,
                re.I,
            ):
                if not re.match(rf"^{_TYPE}\s+này\b", identifier, re.I):
                    result.append(
                        (kind, identifier, phrase, label)
                        if details
                        else (kind, identifier, phrase)
                    )
        for a, b in list_spans:
            if (
                end <= a
                and a - end < 120
                and re.fullmatch(r"[^.\n;:]*tại\s*:\s*\n", text[end:a], re.I)
            ):
                for line in text[a:b].splitlines():
                    head = re.match(
                        rf"^\s*(?:[a-zđ]\)\s*)?(?P<refs>{_TOKEN}+)", line, re.I
                    )
                    if head and parse_internal_refs(
                        "theo " + head["refs"], allow_external=True
                    ):
                        result.append(
                            (kind, identifier, head["refs"], label)
                            if details
                            else (kind, identifier, head["refs"])
                        )
        previous_end = end
    return result


def _name_key(text: str) -> str:
    text = re.split(
        r"\bsố\b|\bngày\s+\d|\bnăm\s+\d{4}\b|\b(?:19|20)\d{2}\b",
        normalize_citation_text(text),
        maxsplit=1,
        flags=re.I,
    )[0]
    return " ".join(re.findall(r"\w+", text.casefold()))


def _instrument_family(text: str) -> str | None:
    match = re.match(_TYPE, text, re.I)
    if not match:
        return None
    return (
        _name_key(match[0])
        .removeprefix("bộ ")
        .replace("thông tư liên tịch", "thông tư")
    )


def document_name_index(metadata: dict[str, dict]) -> dict[str, list[str]]:
    names: dict[str, list[str]] = defaultdict(list)
    for root, meta in metadata.items():
        key = _name_key(meta.get("title") or "")
        if len(key.split()) >= 3 and not re.search(r"\bsửa đổi\b|\bbổ sung\b", key):
            names[key].append(root)
    return dict(names)


def extract_external_relations(
    chunks: list[dict],
    by_number: dict[str, list[str]],
    by_id: dict[str, str],
    load_index: Callable[[str], MucLucIndex],
    *,
    metadata: dict[str, dict] | None = None,
    by_name: dict[str, list[str]] | None = None,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    metadata = metadata or {}
    by_name = by_name if by_name is not None else document_name_index(metadata)
    rows: dict[tuple[str, str], dict[str, str]] = {}
    unresolved = []
    for chunk in chunks:
        if (chunk.get("chunk_type") or "body") not in ("body", "effectivity"):
            continue
        source = chunk.get("path") or ""
        for kind, identifier, phrase, label in citation_targets(
            citation_body(chunk.get("chunk_text") or "", source), details=True
        ):
            roots = (
                ([by_id[identifier]] if identifier in by_id else [])
                if kind == "id"
                else by_number.get(normalize_doc_number(identifier), [])
            )
            had_number_match = kind == "number" and bool(roots)
            if kind == "named":
                # A longer law name must never fall back to a shorter named law.
                name = re.split(
                    r",\s*(?:nhà đầu tư|người|doanh nghiệp|cơ quan|thì)\b",
                    identifier,
                    maxsplit=1,
                    flags=re.I,
                )[0]
                name = re.split(
                    r"\s+và\s+(?:các nhiệm vụ|các quyền hạn|không vượt quá)\b",
                    name,
                    maxsplit=1,
                    flags=re.I,
                )[0]
                name = re.sub(r"\s+(?:và|hoặc|của)\s*$", "", name, flags=re.I)
                roots = by_name.get(_name_key(name), [])
                year = re.search(r"\b(?:năm\s+)?((?:19|20)\d{2})\b", identifier)
                if year:
                    roots = [
                        r
                        for r in roots
                        if f"/{year[1]}/"
                        in normalize_doc_number(metadata.get(r, {}).get("doc_num", ""))
                    ]
            elif kind == "number" and roots and metadata:
                family = _instrument_family(label)
                if family:
                    roots = [
                        r
                        for r in roots
                        if (
                            _instrument_family(metadata.get(r, {}).get("doc_type", ""))
                            or _instrument_family(metadata.get(r, {}).get("title", ""))
                        )
                        in (None, family)
                    ]
            reason = ""
            if kind == "named" and not roots:
                reason = "insufficient_identifier"
            elif not roots:
                reason = (
                    "document_metadata_mismatch"
                    if had_number_match
                    else "missing_document"
                )
            elif len(roots) != 1:
                reason = "ambiguous_document"
            elif roots[0] == source.split(".")[0]:
                continue
            else:
                root = roots[0]
                index = load_index(root)
                refs = parse_internal_refs("theo " + phrase, allow_external=True)
                if not index.nodes:
                    reason = "missing_content"
                elif not refs:
                    reason = "unsupported_reference"
                else:
                    for ref in refs:
                        # "Điều này" cannot borrow the source document's numbering.
                        structural = (
                            None
                            if ref.use_source_article or ref.use_source_clause
                            else resolve_structural_ref(
                                ref, source_path=root, index=index
                            )
                        )
                        if structural:
                            target = root + "." + structural
                            rows[source, target] = {
                                "source_path": source,
                                "target_path": target,
                                "ref_type": "dan_chieu",
                            }
                        else:
                            unresolved.append(
                                {
                                    "source_path": source,
                                    "identifier": identifier,
                                    "reference": phrase,
                                    "reason": "missing_provision",
                                }
                            )
            if reason:
                unresolved.append(
                    {
                        "source_path": source,
                        "identifier": identifier,
                        "reference": phrase,
                        "reason": reason,
                    }
                )
    return list(rows.values()), unresolved
