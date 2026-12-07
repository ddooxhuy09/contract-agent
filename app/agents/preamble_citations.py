"""Validate the contract preamble «Căn cứ …» citations against legal_documents.

Looks up each cited số hiệu, checks status_flag (0..5) as of analysis date,
and flags missing / expired / not-yet-effective / date mismatches.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from app.agents.effectivity import Effectivity, evaluate_document_effectivity
from app.core.dates import parse_as_of
from app.core.logging import logger
from app.schemas.contract import LegalCitation, RiskItem

_DOC_NUM = re.compile(
    r"(?<!\d)(\d{1,4}/\d{4}/[A-ZĐ0-9.\-]+)",
    re.IGNORECASE,
)
_PREFIX = (
    r"(?:Thông\s*tư\s*liên\s*tịch|Thông\s*tư|Nghị\s*định|Quyết\s*định|"
    r"Bộ\s*luật|Luật|Pháp\s*lệnh|Nghị\s*quyết|Chỉ\s*thị|Lệnh)"
)
_CAN_CU_LINE = re.compile(
    rf"(?:^|\n)\s*[-•*]?\s*Căn\s*cứ\s+({_PREFIX}[^;\n]{{0,200}})",
    re.IGNORECASE,
)
_DATE_VN = re.compile(
    r"ngày\s+(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{4})"
    r"|ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})",
    re.IGNORECASE,
)
# Stop preamble once body starts
_BODY_START = re.compile(
    r"(?:^|\n)\s*(?:Hôm\s*nay\s*ngày|Người\s*sử\s*dụng\s*lao\s*động|Điều\s*1\b)",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class PreambleCite:
    raw: str
    doc_num: str | None
    name_hint: str | None
    cited_date: date | None


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "")


def _parse_vn_date(text: str) -> date | None:
    m = _DATE_VN.search(text or "")
    if not m:
        return None
    if m.group(1):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        d, mo, y = int(m.group(4)), int(m.group(5)), int(m.group(6))
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def extract_preamble(text: str) -> str:
    body = _nfc(text)
    m = _BODY_START.search(body)
    return body[: m.start()] if m else body[:2500]


def parse_can_cu_citations(text: str) -> list[PreambleCite]:
    """Parse «Căn cứ Bộ luật … số X/Y/… ngày …» from the contract header."""
    preamble = extract_preamble(text)
    out: list[PreambleCite] = []
    seen: set[tuple] = set()
    for m in _CAN_CU_LINE.finditer(preamble):
        raw = m.group(1).strip().rstrip(".;,")
        # Skip non-instrument boilerplate
        if re.search(r"^vào\s+nhu\s*cầu|^thỏa\s*thuận|^khả\s*năng", raw, re.I):
            continue
        num_m = _DOC_NUM.search(raw)
        doc_num = num_m.group(1).upper().replace("Đ", "Đ") if num_m else None
        if doc_num:
            # Normalize Đ in doc nums carefully — keep as written for DB match variants
            doc_num = num_m.group(1)
        name_hint = None
        pref = re.match(_PREFIX, raw, re.I)
        if pref:
            after = raw[pref.end() :].strip()
            # Name ends where «số …» / «ngày …» starts: (name + date) is the lookup key
            # for laws cited the administrative way, without a số hiệu.
            name_hint = re.split(r"\b(?:số|ngày)\b", after, maxsplit=1, flags=re.I)[0]
            name_hint = re.sub(r"\s+", " ", name_hint[:80]).strip(" ,.-")
        key = ((doc_num or raw).casefold(), pref[0].casefold() if pref else None,
               (name_hint or "").casefold(), _parse_vn_date(raw))
        if key in seen:
            continue
        seen.add(key)
        out.append(
            PreambleCite(
                raw=raw,
                doc_num=doc_num,
                name_hint=name_hint or None,
                cited_date=_parse_vn_date(raw),
            )
        )
    return out


_ISSUER_INTERNAL = re.compile(
    r"\bcủa\s+(?:Tổng\s+)?(?:Giám\s*đốc|Hội\s*đồng\s*(?:quản\s*trị|thành\s*viên)|"
    r"Chủ\s*tịch\s*(?:Hội\s*đồng|công\s*ty)|Công\s*ty|Doanh\s*nghiệp)",
    re.IGNORECASE,
)


def _is_internal(cite: PreambleCite) -> bool:
    """Company rule/decision (e.g. «QĐ-KT/EONTECH»): not a state instrument, nothing to look up.

    State numbers have 3 parts (45/2019/QH14, 145/2020/NĐ-CP); an extra issuer
    segment, or an issuer that is a company body, marks an internal document.
    """
    if cite.doc_num and cite.doc_num.count("/") >= 3:
        return True
    return bool(_ISSUER_INTERNAL.search(cite.raw))


def _row_to_doc(row: tuple) -> dict[str, Any]:
    return {
        "doc_id": row[0],
        "doc_num": row[1],
        "title": row[2],
        "doc_type": row[3],
        "status_flag": int(row[4] if row[4] is not None else 0),
        "eff_flag": row[5],
        "eff_from": row[6],
        "eff_to": row[7],
        "issue_date": row[8],
        "source_url": row[9],
    }


def _lookup_doc_by_name(name: str, issue_date: date) -> dict[str, Any] | None:
    """Laws cited as «Luật X ngày d/m/y» carry no số hiệu: key on (name, issue date)."""
    try:
        from app.infrastructure.retrieval.context import get_legal_docs

        row = get_legal_docs().find_row_by_name_and_date(name, issue_date)
    except Exception as e:
        logger.warning("preamble lookup by name failed for %s: %s", name, e)
        return None
    return _row_to_doc(row) if row else None


def _lookup_doc(doc_num: str, *, cite: PreambleCite | None = None) -> dict[str, Any] | None:
    try:
        from app.infrastructure.retrieval.context import get_legal_docs

        docs = get_legal_docs()
    except Exception as e:
        logger.warning("preamble lookup: no DB (%s)", e)
        return None
    variants = list(
        dict.fromkeys(
            [
                doc_num,
                doc_num.upper(),
                doc_num.replace("Đ", "D").replace("đ", "d"),
                doc_num.replace("D", "Đ"),
            ]
        )
    )
    try:
        hints = {}
        if cite:
            prefix = re.match(_PREFIX, cite.raw, re.I)
            hints = dict(name_hint=cite.name_hint, doc_type=prefix[0] if prefix else None,
                         issue_date=cite.cited_date)
        row = docs.find_row_by_doc_num(variants, **hints)
    except Exception as e:
        logger.warning("preamble lookup failed for %s: %s", doc_num, e)
        return None
    return _row_to_doc(row) if row else None


def _as_date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value)[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _effective_on(row: dict[str, Any], as_of: date) -> Effectivity:
    return evaluate_document_effectivity(row, as_of)


def _dates_match(cited: date | None, issue: date | None) -> bool:
    if not cited or not issue:
        return True
    return cited == issue


def _instrument_subject(title: str) -> str:
    """The primary instrument name, excluding its number and later amendment descriptions."""
    name = re.split(r"\bsố\b|\bđã\s*được\b", _nfc(title).casefold(), maxsplit=1)[0]
    return " ".join(re.sub(r"\b(?:năm\s*)?\d{4}\b", "", name).split()).strip(" .;,")


def _replacement_doc(row: dict[str, Any], as_of: date) -> tuple[dict[str, Any] | None, bool]:
    """Return a verified replacement and whether corpus replacement identities conflict."""
    start = _as_date(row.get("eff_from")) or _as_date(row.get("issue_date"))
    if not start or not row.get("doc_id"):
        return None, False
    try:
        from app.infrastructure.retrieval.context import get_legal_docs

        related = get_legal_docs().find_related_effective_after([row["doc_id"]], start)
        candidates = {}
        conflict = False
        for other in related:
            when = _as_date(other.get("eff_from"))
            if (other.get("relation_type") not in {"thay_the", "SUPERSEDES"}
                    or not when or not start < when <= as_of or not other.get("doc_num")
                    or other.get("doc_id") == row["doc_id"]):
                continue
            cite = PreambleCite(str(other.get("title") or ""), other["doc_num"],
                                str(other.get("title") or "") or None, None)
            candidate = _lookup_doc(other["doc_num"], cite=cite)
            if (candidate and str(candidate.get("doc_id")) == str(other.get("doc_id"))
                    and _effective_on(candidate, as_of).ok_to_cite
                    and candidate.get("status_flag") in {1, 3, 4}
                    and candidate.get("title") and _as_date(candidate.get("issue_date"))):
                # A repeal clause may mention another law only as an amending instrument.
                # A graph edge alone cannot replace that secondary instrument in the preamble.
                if _instrument_subject(candidate["title"]) != _instrument_subject(str(row.get("title") or "")):
                    conflict = True
                    continue
                candidates[str(candidate["doc_id"])] = candidate
        return (next(iter(candidates.values())) if len(candidates) == 1 and not conflict else None), conflict
    except Exception:
        logger.warning("preamble replacement lookup unavailable")
        return None, False


def _basis_line(row: dict[str, Any]) -> str:
    title = str(row["title"]).strip().rstrip(".;")
    number = str(row.get("doc_num") or "")
    if number and number.casefold() not in title.casefold():
        title += f" số {number}"
    issued = _as_date(row.get("issue_date"))
    return f"Căn cứ {title}" + (f" ngày {issued:%d/%m/%Y}" if issued else "") + ";"


def check_preamble_citations(
    text: str,
    *,
    as_of_date: str | date | None = None,
) -> list[RiskItem]:
    return review_preamble(text, as_of_date=as_of_date)[0]


def review_preamble(
    text: str,
    *,
    as_of_date: str | date | None = None,
) -> tuple[list[RiskItem], list[str]]:
    """``(risks, declared_basis)`` from the «Căn cứ» header, in one pass over the store.

    ``declared_basis`` = số hiệu of the cited instruments that exist and may be cited at ``as_of_date``:
    the laws the contract itself stands on. One that is unknown or expired is not trusted just for
    being written there.
    """
    cites = parse_can_cu_citations(text)
    if not cites:
        return [], []

    as_of = parse_as_of(as_of_date)
    problems: list[str] = []
    citations: list[LegalCitation] = []
    basis: list[str] = []
    severity = "warning"
    soft_notes: list[str] = []
    draft: list[str] = []
    unresolved = False
    actions: list[str] = []

    for cite in cites:
        if _is_internal(cite):
            draft.append(f"Căn cứ {cite.raw};")
            continue
        if cite.doc_num:
            row = _lookup_doc(cite.doc_num, cite=cite)
            ref = cite.doc_num
            miss = f"Không tìm thấy hoặc chưa xác định duy nhất văn bản số {cite.doc_num} đúng tên và loại trong kho pháp điển"
        elif cite.name_hint and cite.cited_date:
            row = _lookup_doc_by_name(cite.name_hint, cite.cited_date)
            ref = (row or {}).get("doc_num") or cite.name_hint
            miss = (
                f"Không tìm thấy «{cite.name_hint}» ngày {cite.cited_date.isoformat()} "
                "trong kho pháp điển"
            )
        else:
            unresolved = True
            problems.append(
                f"Câu căn cứ «{cite.raw[:80]}» thiếu cả số hiệu lẫn ngày ban hành "
                "để đối chiếu trong kho."
            )
            continue
        if not row:
            unresolved = True
            problems.append(f"{miss} (căn cứ: «{cite.raw[:100]}»).")
            continue

        eff = _effective_on(row, as_of)
        draft_row = row
        replacement_conflict = False
        if not eff.ok_to_cite:
            replacement, replacement_conflict = _replacement_doc(row, as_of)
            if replacement_conflict:
                eff = Effectivity(
                    ok_to_cite=False, verified=False, status_flag=0,
                    status_label="Chưa xác minh — dữ liệu hiệu lực mâu thuẫn",
                    detail=f"{ref}: kho ghi hết hiệu lực nhưng quan hệ thay thế trỏ sang văn bản khác đối tượng; "
                           "chưa đủ căn cứ xác nhận hết hiệu lực toàn bộ hoặc thay căn cứ này.",
                )
            if replacement:
                draft_row = replacement
                replacement_eff = _effective_on(replacement, as_of)
                actions.append(f"Thay căn cứ {ref} bằng {_basis_line(replacement).removeprefix('Căn cứ ').rstrip(';')}.")
                citations.append(LegalCitation(
                    title=str(replacement["title"]), doc_number=str(replacement["doc_num"]),
                    summary=f"Văn bản thay thế {ref}. {replacement_eff.detail}",
                    source_url=replacement.get("source_url"), status=replacement_eff.status_label,
                ))
            else:
                unresolved = True
                actions.append(f"Chưa xác minh được văn bản thay thế {ref} còn hiệu lực tại {as_of.isoformat()} trong kho; cần kiểm tra nguồn chính thức trước khi sửa.")
        if eff.ok_to_cite and eff.status_flag not in {1, 2, 3, 4}:
            unresolved = True
        draft.append(_basis_line(draft_row))
        if eff.ok_to_cite and row.get("doc_num"):
            basis.append(str(row["doc_num"]))
        citations.append(
            LegalCitation(
                title=str(row.get("title") or cite.raw),
                summary=eff.detail,
                doc_number=str(row.get("doc_num") or ref),
                source_url=row.get("source_url"),
                status=eff.status_label,
            )
        )

        if not eff.ok_to_cite:
            if replacement_conflict:
                problems.append(eff.detail)
            else:
                problems.append(
                    f"{ref} — {row.get('title') or ''}: {eff.detail} "
                    f"Không nên nêu làm căn cứ còn hiệu lực khi soạn / ký hợp đồng tại {as_of.isoformat()}."
                )
            if not replacement_conflict and (eff.status_flag == 2 or "hết hiệu lực" in eff.detail.lower()):
                severity = "critical"
        elif eff.status_flag == 4:
            soft_notes.append(eff.detail)
        elif "chưa rõ" in eff.status_label.lower():
            soft_notes.append(eff.detail)

        issue = _as_date(row.get("issue_date"))
        if cite.cited_date and issue and not _dates_match(cite.cited_date, issue):
            problems.append(
                f"{ref}: ngày ghi trên HĐ ({cite.cited_date.isoformat()}) "
                f"không khớp ngày ban hành trong kho ({issue.isoformat()})."
            )

        # Soft check: name hint vs title
        if cite.name_hint and row.get("title"):
            hint = cite.name_hint.lower()
            title = str(row["title"]).lower()
            tokens = [t for t in re.split(r"\s+", hint) if len(t) > 3]
            if tokens and not any(t in title for t in tokens[:3]):
                problems.append(
                    f"{ref}: tên gọi trên HĐ («{cite.name_hint}») "
                    f"không khớp tiêu đề trong kho («{row['title'][:80]}»)."
                )

    # A partly-amended instrument that is still in force is not a defect by itself: the
    # preamble cites the whole act and nothing says which provision is affected. It is
    # only context next to a real problem (expired / unknown number / wrong date).
    basis = list(dict.fromkeys(basis))
    if not problems:
        return [], basis
    problems.extend(soft_notes)

    return [
        RiskItem(
            clause_ref="Phần căn cứ (đầu hợp đồng)",
            title="Căn cứ pháp lý đầu HĐ cần rà soát",
            issue=(
                "Các văn bản nêu tại mục «Căn cứ…» đã được đối chiếu với kho pháp điển "
                f"tại ngày {as_of.isoformat()}. Phát hiện vấn đề về hiệu lực / số hiệu / ngày ban hành "
                "— cần xác nhận trước khi dùng làm căn cứ soạn hợp đồng."
            ),
            severity=severity,
            summary_topics=["Căn cứ pháp lý", "Hiệu lực văn bản"],
            original_clause="\n".join(f"Căn cứ {c.raw};" for c in cites),
            reasons=problems,
            impact=[
                "Căn cứ sai hoặc hết hiệu lực làm suy giảm giá trị đối chiếu khi tranh chấp / thanh tra.",
                "Nên thay bằng văn bản còn hiệu lực (hoặc bản sửa đổi, bổ sung đang áp dụng).",
            ],
            revised_clause="\n".join(draft) if not unresolved else None,
            actions=actions + [
                "Tra cứu lại từng số hiệu trong mục Căn cứ và cập nhật bản còn hiệu lực.",
                "Sửa ngày ban hành / tên văn bản cho khớp văn bản chính thức.",
                "Với văn bản hết hiệu lực một phần: chỉ nêu điều còn áp dụng hoặc dẫn bản sửa đổi.",
            ],
            legal_basis="; ".join(
                f"{c.doc_number or c.title}: {c.status or c.summary}" for c in citations
            )
            or None,
            legal_citations=citations or None,
            recommendation=(
                "- Tra cứu lại từng số hiệu trong mục Căn cứ và cập nhật bản còn hiệu lực.\n"
                "- Sửa ngày ban hành / tên văn bản cho khớp văn bản chính thức.\n"
                "- Với văn bản hết hiệu lực một phần: chỉ nêu điều còn áp dụng hoặc dẫn bản sửa đổi."
            ),
            confidence=0.8 if citations else 0.55,
        )
    ], basis
