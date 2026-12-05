"""Shared document effectivity checks (status_flag 0..5 + date window).

Used by preamble «Căn cứ…», red-flag hydrate, completeness, and GraphRAG
grounding so every citation either proves it is ok to rely on as of the
contract date, or is explicitly marked unverified / not citable.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from app.core.dates import parse_as_of

_STATUS_LABEL = {
    0: "Chưa xác định",
    1: "Còn hiệu lực",
    2: "Hết hiệu lực toàn bộ",
    3: "Chưa có hiệu lực",
    4: "Hết hiệu lực một phần",
    5: "Có hiệu lực một phần",
}


@dataclass(frozen=True, slots=True)
class Effectivity:
    """Result of checking one legal_documents row against an analysis date."""

    ok_to_cite: bool
    """False → do not rely on this instrument when drafting / judging."""

    verified: bool
    """True when checked against a DB row + as_of (not a blind fallback)."""

    status_label: str
    """Short label for UI (citation.status)."""

    detail: str
    """Human reason (for risk reasons / citation.summary notes)."""

    status_flag: int = 0


def _as_date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    text = str(value)[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def evaluate_document_effectivity(
    row: dict[str, Any] | None,
    as_of: str | date | None = None,
) -> Effectivity:
    """Decide whether a document may be used as a living legal basis on ``as_of``."""
    as_of_d = parse_as_of(as_of)
    as_of_s = as_of_d.isoformat()

    if not row:
        return Effectivity(
            ok_to_cite=False,
            verified=False,
            status_label="Chưa đối chiếu kho",
            detail=(
                f"Chưa tra được văn bản trong kho pháp điển tại ngày {as_of_s} "
                "— không xác nhận được hiệu lực để nêu làm căn cứ soạn hợp đồng."
            ),
            status_flag=0,
        )

    sf = int(row.get("status_flag") or 0)
    cached = (row.get("eff_flag") or _STATUS_LABEL.get(sf, "Chưa xác định")).strip()
    eff_from = _as_date(row.get("eff_from"))
    eff_to = _as_date(row.get("eff_to"))
    doc = str(row.get("doc_num") or row.get("title") or "VB").strip()

    if sf == 2 and eff_to and eff_to > as_of_d and not (eff_from and eff_from > as_of_d):
        # status_flag is today's state; a known eff_to says it was still in force on as_of
        # (e.g. the signing date). Judging a past date by today's flag would be wrong.
        return Effectivity(
            ok_to_cite=True,
            verified=True,
            status_label=f"Đã đối chiếu · Còn hiệu lực · {as_of_s}",
            detail=(
                f"{doc}: còn hiệu lực tại {as_of_s}; đã hết hiệu lực từ ngày {eff_to.isoformat()}."
            ),
            status_flag=sf,
        )
    if sf == 2:
        return Effectivity(
            ok_to_cite=False,
            verified=True,
            status_label="Hết hiệu lực",
            detail=f"{doc}: hết hiệu lực toàn bộ ({cached}) — không dùng làm căn cứ tại {as_of_s}.",
            status_flag=sf,
        )
    if sf == 3 and eff_from and eff_from <= as_of_d:
        # Stale flag: the start date has arrived but nothing refreshed the status yet.
        sf, cached = 1, _STATUS_LABEL[1]
    if sf == 3 or (eff_from and eff_from > as_of_d):
        return Effectivity(
            ok_to_cite=False,
            verified=True,
            status_label="Chưa có hiệu lực",
            detail=f"{doc}: chưa có hiệu lực tại {as_of_s} ({cached}).",
            status_flag=sf,
        )
    if eff_to and eff_to <= as_of_d:
        return Effectivity(
            ok_to_cite=False,
            verified=True,
            status_label="Hết hiệu lực",
            detail=(
                f"{doc}: đã hết hiệu lực từ ngày {eff_to.isoformat()} "
                f"(ngày phân tích {as_of_s})."
            ),
            status_flag=sf,
        )
    if sf == 4:
        return Effectivity(
            ok_to_cite=True,
            verified=True,
            status_label=f"Đã đối chiếu · Còn hiệu lực (có sửa đổi) · {as_of_s}",
            detail=(
                f"{doc}: còn áp dụng tại {as_of_s} nhưng đã hết hiệu lực một phần — "
                "khi nêu làm căn cứ soạn HĐ, đối chiếu điều còn hiệu lực / văn bản sửa đổi."
            ),
            status_flag=sf,
        )
    if sf in (1, 5):
        part = " (một phần)" if sf == 5 else ""
        return Effectivity(
            ok_to_cite=True,
            verified=True,
            status_label=f"Đã đối chiếu · Còn hiệu lực{part} · {as_of_s}",
            detail=f"{doc}: còn hiệu lực tại {as_of_s} ({cached}).",
            status_flag=sf,
        )
    # sf == 0 or unknown — soft-allow but mark uncertainty
    return Effectivity(
        ok_to_cite=True,
        verified=True,
        status_label=f"Đã đối chiếu · Chưa rõ trạng thái · {as_of_s}",
        detail=f"{doc}: trạng thái kho chưa xác định ({cached}) tại {as_of_s} — cần rà soát thêm.",
        status_flag=sf,
    )


def citation_status_for_labor(
    labor: dict[str, Any] | None,
    as_of: str | date | None = None,
) -> Effectivity:
    """Effectivity of the resolved Bộ luật Lao động used to ground red-flags."""
    return evaluate_document_effectivity(labor, as_of)


# ---------------------------------------------------------------------------
# Which date the law is judged at (signing vs today) — made explicit in the report
# ---------------------------------------------------------------------------

_BASIS_LABEL = {
    "ngay_ky": "ngày ký",
    "ngay_bat_dau": "ngày bắt đầu hiệu lực",
    "hom_nay": "ngày phân tích",
}


def legal_timeline(
    execution_date: str | None,
    start_date: str | None,
    end_date: str | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """The date legal grounds are checked at, why, and whether the law moved since.

    Contract terms are judged under the law in force when they were agreed (signing date,
    else start date, else today). Today's date is reported next to it, and the Labor Code
    status is compared at both dates so a later change is called out instead of silent.
    """
    from app.core.dates import parse_vn_date

    today = today or date.today()
    signing, start = parse_vn_date(execution_date), parse_vn_date(start_date)
    basis, as_of = ("ngay_ky", signing) if signing else ("ngay_bat_dau", start) if start else ("hom_nay", today)
    out: dict[str, Any] = {
        "ngay_doi_chieu": as_of.isoformat(),
        "co_so": basis,
        "ngay_ky": signing.isoformat() if signing else None,
        "ngay_bat_dau": start.isoformat() if start else None,
        "ngay_ket_thuc": (parse_vn_date(end_date).isoformat() if parse_vn_date(end_date) else None),
        "ngay_phan_tich": today.isoformat(),
        "thay_doi_sau_ky": None,
    }
    note = f"Căn cứ pháp luật được đối chiếu tại {_BASIS_LABEL[basis]} ({as_of.isoformat()})"
    if basis == "hom_nay":
        note += " vì không đọc được ngày ký / ngày bắt đầu của hợp đồng"
    out["ghi_chu"] = note + f"; báo cáo được lập ngày {today.isoformat()}."
    if as_of != today:
        out["thay_doi_sau_ky"] = _law_change_note(as_of, today)
    return out


def _law_change_note(then: date, now: date) -> str | None:
    try:
        from app.agents.labor_code_resolver import resolve_labor_code_document

        a, b = resolve_labor_code_document(then), resolve_labor_code_document(now)
    except Exception:
        return None
    if not a or not b:
        return None
    if (a["doc_id"], a["status_flag"]) == (b["doc_id"], b["status_flag"]):
        return (
            f"Bộ luật Lao động {a['doc_num']} giữ nguyên trạng thái giữa {then.isoformat()} và {now.isoformat()} "
            "trong kho pháp điển. Nội dung điều khoản được trích là bản còn hiệu lực hiện tại."
        )
    # No status labels here: status_flag describes today, not the state on ``then``.
    return (
        f"Văn bản đối chiếu đã thay đổi: tại {then.isoformat()} là {a['doc_num']}, "
        f"tại {now.isoformat()} là {b['doc_num']} — cần rà soát lại các điều khoản trích dẫn."
    )


def stamp_legal_basis(risks: list, timeline: dict[str, Any]) -> list:
    """Make every citation status say which date it was checked at («· tại ngày ký 2026-07-15»)."""
    iso, label = timeline["ngay_doi_chieu"], _BASIS_LABEL[timeline["co_so"]]
    old, new = f"· {iso}", f"· tại {label} {iso}"

    def fix(text):
        return text.replace(old, new) if isinstance(text, str) and old in text and new not in text else text

    def fix_cites(cites):
        return [c.model_copy(update={"status": fix(c.status)}) for c in cites] if cites else cites

    out = []
    for r in risks:
        upd: dict[str, Any] = {"legal_basis": fix(r.legal_basis), "legal_citations": fix_cites(r.legal_citations)}
        if r.findings:
            upd["findings"] = [f.model_copy(update={"legal_citations": fix_cites(f.legal_citations)}) for f in r.findings]
        out.append(r.model_copy(update=upd))
    return out


# ---------------------------------------------------------------------------
# Laws still in force today but scheduled to lapse / be replaced / be amended soon
# ---------------------------------------------------------------------------

_HORIZONS = ((30, "1 tháng"), (183, "6 tháng"), (365, "1 năm"))
UPCOMING_CHANGES_REF = "Văn bản pháp luật áp dụng"
_REPLACING = {"thay_the", "van_ban_bi_bai_bo", "REPEALS", "SUPERSEDES"}


def upcoming_changes(
    row: dict[str, Any],
    related: list[dict[str, Any]],
    today: date,
) -> list[dict[str, Any]]:
    """Scheduled changes to ``row`` within a year of ``today`` (soonest first).

    Two sources: the document's own ``eff_to``, and a newer related document (replacing /
    repealing / amending) whose ``eff_from`` is still ahead. Nothing is reported for a
    document that is not in force today: that is the effectivity check's job.
    """
    if not evaluate_document_effectivity(row, today).ok_to_cite:
        return []
    horizon = today.toordinal() + _HORIZONS[-1][0]
    doc = str(row.get("doc_num") or row.get("title") or "VB").strip()
    base_from = _as_date(row.get("eff_from")) or _as_date(row.get("issue_date"))
    found: dict[tuple, dict[str, Any]] = {}

    def add(when: date, kind: str, other: dict[str, Any] | None) -> None:
        days = (when - today).days
        if days <= 0 or when.toordinal() > horizon:
            return
        key = (when, (other or {}).get("doc_id"))
        found.setdefault(
            key,
            {
                "doc_num": doc,
                "title": row.get("title"),
                "ngay_thay_doi": when.isoformat(),
                "so_ngay": days,
                "trong_vong": next(label for limit, label in _HORIZONS if days <= limit),
                "loai": kind,
                "van_ban_moi": (other or {}).get("doc_num"),
                "van_ban_moi_title": (other or {}).get("title"),
                "source_url": (other or {}).get("source_url") or row.get("source_url"),
            },
        )

    eff_to = _as_date(row.get("eff_to"))
    if eff_to:
        add(eff_to, "het_hieu_luc", None)
    for other in related:
        when = _as_date(other.get("eff_from"))
        if not when or (base_from and when <= base_from) or other.get("doc_id") == row.get("doc_id"):
            continue
        add(when, "thay_the" if other.get("relation_type") in _REPLACING else "sua_doi", other)
    # A bare eff_to on the day a named successor takes over says nothing more: keep the successor.
    replaced_on = {c["ngay_thay_doi"] for c in found.values() if c["loai"] == "thay_the"}
    out = [c for c in found.values() if not (c["loai"] == "het_hieu_luc" and c["ngay_thay_doi"] in replaced_on)]
    return sorted(out, key=lambda c: c["so_ngay"])


def past_changes(
    row: dict[str, Any],
    related: list[dict[str, Any]],
    since: date,
    today: date,
) -> list[dict[str, Any]]:
    """``row`` was citable on ``since`` (signing) but no longer is ``today``: the lapse in between.

    The preamble check judges at signing and ``upcoming_changes`` only looks ahead, so without
    this a law that lapsed while the contract runs would go unreported.
    """
    if since >= today or not evaluate_document_effectivity(row, since).ok_to_cite:
        return []
    if evaluate_document_effectivity(row, today).ok_to_cite:
        return []
    successors = sorted(
        (
            o
            for o in related
            if o.get("relation_type") in _REPLACING
            and (w := _as_date(o.get("eff_from")))
            and since < w <= today
            and o.get("doc_id") != row.get("doc_id")
        ),
        key=lambda o: _as_date(o["eff_from"]),
    )
    other = successors[0] if successors else {}
    eff_to = _as_date(row.get("eff_to"))
    when = eff_to if eff_to and since < eff_to <= today else _as_date(other.get("eff_from"))
    return [
        {
            "doc_num": str(row.get("doc_num") or row.get("title") or "VB").strip(),
            "title": row.get("title"),
            "ngay_thay_doi": when.isoformat() if when else None,
            "so_ngay": (when - today).days if when else 0,
            "trong_vong": None,
            "loai": "da_het_hieu_luc",
            "van_ban_moi": other.get("doc_num"),
            "van_ban_moi_title": other.get("title"),
            "source_url": other.get("source_url") or row.get("source_url"),
        }
    ]


def _change_sentence(c: dict[str, Any]) -> str:
    if c.get("clause_refs"):
        return _change_sentence({key: value for key, value in c.items() if key != "clause_refs"}) + " Áp dụng tại: " + "; ".join(c["clause_refs"]) + "."
    if c.get("provision_location"):
        return _change_sentence({**c, "provision_location": None, "doc_num": f"{c['doc_num']} — {c['provision_location']}"})
    if c["loai"] == "phan_trich_da_het_hieu_luc":
        return f"[Phần trích dẫn đã hết hiệu lực] {c['doc_num']} từ ngày {c['ngay_thay_doi']}; cần đối chiếu quy định thay thế."
    if c["loai"] == "da_het_hieu_luc":
        when = f"từ ngày {c['ngay_thay_doi']}" if c["ngay_thay_doi"] else "(kho không ghi ngày)"
        by = f", được thay thế bởi {c['van_ban_moi']}" if c["van_ban_moi"] else ""
        return (
            f"[Đã thay đổi sau ngày ký] {c['doc_num']} còn hiệu lực lúc ký nhưng đã hết hiệu lực "
            f"{when}{by} — hợp đồng còn thời hạn nên cần rà soát lại theo quy định mới."
        )
    if c["loai"] == "het_hieu_luc":
        what = "hết hiệu lực"
    elif c["loai"] == "thay_the":
        what = f"bị thay thế / bãi bỏ bởi {c['van_ban_moi']}"
    else:
        what = f"được sửa đổi, bổ sung bởi {c['van_ban_moi']}"
    return (
        f"[Trong vòng {c['trong_vong']}] {c['doc_num']} còn hiệu lực hôm nay nhưng sẽ {what} "
        f"từ ngày {c['ngay_thay_doi']} (còn {c['so_ngay']} ngày)."
    )


def upcoming_change_risk(changes: list[dict[str, Any]]) -> Any:
    """One RiskItem listing every lapsed-since-signing / scheduled change, or ``None``."""
    if not changes:
        return None
    from app.schemas.contract import LegalCitation, RiskItem

    soonest = min(c["so_ngay"] for c in changes)
    return RiskItem(
        clause_ref=UPCOMING_CHANGES_REF,
        title="Văn bản pháp luật đã / sắp thay đổi hiệu lực",
        issue=(
            "Một số văn bản làm căn cứ cho hợp đồng đã hết hiệu lực sau ngày ký, hoặc vẫn còn hiệu lực "
            "hôm nay nhưng đã có lịch hết hiệu lực / bị thay thế / được sửa đổi trong vòng 1 năm tới."
        ),
        severity="warning" if soonest <= _HORIZONS[0][0] else "info",
        summary_topics=["Hiệu lực văn bản"],
        reasons=[_change_sentence(c) for c in changes],
        impact=[
            "Điều khoản đang dẫn chiếu văn bản cũ có thể không còn phù hợp sau ngày thay đổi.",
            "Hợp đồng còn thời hạn qua ngày thay đổi cần rà soát lại theo quy định mới.",
        ],
        actions=[
            "Đọc văn bản mới và đối chiếu các điều khoản đang dẫn chiếu văn bản cũ.",
            "Cân nhắc phụ lục điều chỉnh hoặc điều khoản «áp dụng quy định pháp luật hiện hành».",
        ],
        recommendation=(
            "- Đọc văn bản mới và đối chiếu các điều khoản đang dẫn chiếu văn bản cũ.\n"
            "- Cân nhắc phụ lục điều chỉnh hoặc điều khoản «áp dụng quy định pháp luật hiện hành»."
        ),
        legal_citations=[
            LegalCitation(
                title=str(c["van_ban_moi_title"] or c["title"] or c["doc_num"]),
                summary=_change_sentence(c),
                doc_number=str(c["van_ban_moi"] or c["doc_num"]),
                source_url=c["source_url"],
                # Frontend formatCitationStatus collapses any «hết hiệu lực» status to "Hết hiệu lực".
                status=(
                    f"Văn bản mới · hiệu lực từ {c['ngay_thay_doi'] or '?'}"
                    if c["van_ban_moi"]
                    else f"Hết hiệu lực {c['ngay_thay_doi'] or ''}".strip()
                    if c["loai"] == "da_het_hieu_luc"
                    else f"Hiệu lực đến {c['ngay_thay_doi']}"
                ),
            )
            for c in changes
        ],
        confidence=0.8,
    )


def check_upcoming_changes(
    rows: list[dict[str, Any]],
    today: date | None = None,
    until: date | None = None,
    since: date | None = None,
) -> list:
    """``[RiskItem]`` warning about changes to the given legal_documents rows while the contract runs.

    ``since`` = the date the law was judged at (signing): lapses between it and ``today`` are
    reported too. ``until`` = the contract's end date: a change after it does not concern it.
    """
    today = today or date.today()
    rows = [r for r in rows if r and r.get("doc_id")]
    if not rows or (until and until <= today):
        return []
    try:
        from app.infrastructure.retrieval.context import get_legal_docs

        related = get_legal_docs().find_related_effective_after(
            [r["doc_id"] for r in rows], min(since or today, today)
        )
    except Exception as e:
        from app.core.logging import logger

        logger.warning("upcoming law changes lookup failed: %s", e)
        related = []
    changes: list[dict[str, Any]] = []
    seen: set[str] = set()
    for r in rows:
        if r["doc_id"] in seen:
            continue
        seen.add(r["doc_id"])
        mine = [x for x in related if x["base_doc_id"] == r["doc_id"]]
        changes += upcoming_changes(r, mine, today)
        if since:
            changes += past_changes(r, mine, since, today)
    if until:  # a past lapse is before today, hence before ``until`` (> today here)
        changes = [c for c in changes if c["loai"] == "da_het_hieu_luc" or c["ngay_thay_doi"] <= until.isoformat()]
    risk = upcoming_change_risk(sorted(changes, key=lambda c: c["so_ngay"]))
    return [risk] if risk else []
