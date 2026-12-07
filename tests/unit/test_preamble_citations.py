"""Preamble «Căn cứ …» citation parsing + validation helpers."""

from pathlib import Path
from datetime import date
from unittest.mock import patch

import pytest

from app.agents.preamble_citations import (
    check_preamble_citations,
    parse_can_cu_citations,
)
from app.schemas.contract import RiskItem


def _replacement_case(monkeypatch, *, relation="thay_the", status=1, effective="2025-01-01", multiple=False,
                      old_title="Luật thử nghiệm", new_title="Luật thử nghiệm"):
    import app.agents.preamble_citations as pre
    import app.infrastructure.retrieval.context as ctx

    old = dict(doc_id="old", doc_num="1/2020/QH14", title=old_title,
               status_flag=2, eff_from="2020-07-01", eff_to="2025-01-01", issue_date="2020-01-01")
    new = dict(doc_id="new", doc_num="2/2024/QH15", title=new_title,
               status_flag=status, eff_from=effective, issue_date="2024-06-01", source_url="https://example.org/new")

    class Docs:
        def find_related_effective_after(self, ids, after):
            assert ids == ["old"] and after == date(2020, 7, 1)
            rows = [{**new, "base_doc_id": "old", "relation_type": relation}]
            if multiple:
                rows.append({**new, "doc_id": "other", "doc_num": "3/2024/QH15", "relation_type": relation})
            return rows

    monkeypatch.setattr(ctx, "get_legal_docs", lambda: Docs())
    monkeypatch.setattr(pre, "_lookup_doc", lambda number, **kw: old if number == old["doc_num"] else
                        {**new, "doc_id": "other", "doc_num": number} if number.startswith("3/") else new)
    return pre.check_preamble_citations(
        "Căn cứ Luật thử nghiệm số 1/2020/QH14;\nCăn cứ Quyết định số 11/2026/QĐ-KT/ABC của Giám đốc Công ty;",
        as_of_date="2026-11-16",
    )[0]


def test_preamble_supplies_verified_replacement_and_copyable_draft(monkeypatch):
    risk = _replacement_case(monkeypatch)
    assert "2/2024/QH15 ngày 01/06/2024" in risk.revised_clause
    assert "1/2020/QH14" not in risk.revised_clause
    assert "11/2026/QĐ-KT/ABC" in risk.revised_clause
    assert any(c.doc_number == "2/2024/QH15" and c.source_url for c in risk.legal_citations)
    assert any("Thay căn cứ" in a for a in risk.actions)


@pytest.mark.parametrize("kwargs", [
    {"relation": "AMENDS"}, {"relation": "REPEALS"}, {"status": 2},
    {"status": 0}, {"effective": "2027-01-01"}, {"effective": "2019-01-01"}, {"multiple": True},
])
def test_preamble_does_not_guess_unverified_or_ambiguous_replacement(monkeypatch, kwargs):
    risk = _replacement_case(monkeypatch, **kwargs)
    assert risk.revised_clause is None
    assert any("Chưa xác minh được văn bản thay thế" in a for a in risk.actions)


def test_employment_law_cannot_replace_social_insurance_law_even_with_supersedes_edge(monkeypatch):
    risk = _replacement_case(monkeypatch, old_title="Luật Bảo hiểm xã hội số 41/2024/QH15",
                             new_title="Luật Việc làm số 74/2025/QH15")
    assert risk.severity == "warning"
    assert risk.revised_clause is None
    assert not any("Thay căn cứ" in action for action in risk.actions)
    assert not any(c.doc_number == "2/2024/QH15" for c in risk.legal_citations)
    assert any("dữ liệu hiệu lực mâu thuẫn" in c.status for c in risk.legal_citations)
    assert any("chưa đủ căn cứ xác nhận hết hiệu lực toàn bộ" in reason for reason in risk.reasons)


def test_replacement_subject_does_not_include_secondary_amending_instrument():
    from app.agents.preamble_citations import _instrument_subject
    assert _instrument_subject("Luật Việc làm số 38/2013/QH13 đã được sửa đổi bởi Luật số 41/2024/QH15") == "luật việc làm"
    assert _instrument_subject("Luật Bảo hiểm xã hội năm 2024") == "luật bảo hiểm xã hội"

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "demo_contracts" / "CÔNG TY CỔ PHẦN CÔNG NGHỆ TƯƠNG LAI_SAI.md"


def test_parse_can_cu_from_sample():
    text = SAMPLE.read_text(encoding="utf-8")
    cites = parse_can_cu_citations(text)
    nums = {c.doc_num for c in cites}
    assert "45/2019/QH14" in nums
    assert "91/2015/QH13" in nums
    # Boilerplate "nhu cầu và khả năng" skipped
    assert all("nhu cầu" not in c.raw.lower() for c in cites)
    bl = next(c for c in cites if c.doc_num == "45/2019/QH14")
    assert bl.cited_date is not None
    assert bl.cited_date.isoformat() == "2019-11-20"


def test_preamble_flags_expired_doc():
    text = SAMPLE.read_text(encoding="utf-8")

    def fake_lookup(doc_num: str, **kwargs):
        if doc_num.startswith("45/"):
            return {
                "doc_id": "1",
                "doc_num": "45/2019/QH14",
                "title": "Bộ luật Lao động",
                "doc_type": "Bộ luật",
                "status_flag": 1,
                "eff_flag": "Còn hiệu lực",
                "eff_from": "2021-01-01",
                "eff_to": None,
                "issue_date": "2019-11-20",
                "source_url": None,
            }
        return {
            "doc_id": "2",
            "doc_num": "91/2015/QH13",
            "title": "Bộ luật Dân sự",
            "doc_type": "Bộ luật",
            "status_flag": 2,
            "eff_flag": "Hết hiệu lực toàn bộ",
            "eff_from": "2017-01-01",
            "eff_to": "2020-01-01",
            "issue_date": "2015-11-24",
            "source_url": None,
        }

    with patch("app.agents.preamble_citations._lookup_doc", side_effect=fake_lookup):
        risks = check_preamble_citations(text, as_of_date="15/07/2026")
    assert len(risks) == 1
    assert isinstance(risks[0], RiskItem)
    assert risks[0].severity == "critical"
    assert any("91/2015/QH13" in r for r in (risks[0].reasons or []))
    assert any("hết hiệu lực" in r.lower() for r in (risks[0].reasons or []))


def test_preamble_flags_date_mismatch():
    text = (
        "HỢP ĐỒNG LAO ĐỘNG\n"
        "- Căn cứ Bộ luật Lao động số 45/2019/QH14 ngày 01/01/2018;\n"
        "Hôm nay ngày 15 tháng 07 năm 2026\n"
        "Điều 1\n"
    )

    def fake_lookup(doc_num: str, **kwargs):
        return {
            "doc_id": "1",
            "doc_num": "45/2019/QH14",
            "title": "Bộ luật Lao động",
            "doc_type": "Bộ luật",
            "status_flag": 1,
            "eff_flag": "Còn hiệu lực",
            "eff_from": "2021-01-01",
            "eff_to": None,
            "issue_date": "2019-11-20",
            "source_url": None,
        }

    with patch("app.agents.preamble_citations._lookup_doc", side_effect=fake_lookup):
        risks = check_preamble_citations(text, as_of_date="2026-07-15")
    assert risks
    assert any("không khớp ngày ban hành" in r for r in (risks[0].reasons or []))
    assert "ngày 20/11/2019" in risks[0].revised_clause


def test_preamble_ok_when_docs_valid():
    text = SAMPLE.read_text(encoding="utf-8")

    def fake_lookup(doc_num: str, **kwargs):
        if doc_num.startswith("45/"):
            title, issue = "Bộ luật Lao động", "2019-11-20"
        else:
            title, issue = "Bộ luật Dân sự", "2015-11-24"
        return {
            "doc_id": doc_num,
            "doc_num": doc_num,
            "title": title,
            "doc_type": "Bộ luật",
            "status_flag": 1,
            "eff_flag": "Còn hiệu lực",
            "eff_from": "2017-01-01",
            "eff_to": None,
            "issue_date": issue,
            "source_url": None,
        }

    with patch("app.agents.preamble_citations._lookup_doc", side_effect=fake_lookup):
        risks = check_preamble_citations(text, as_of_date="2026-07-15")
    assert risks == []


def test_preamble_partial_effect_alone_is_not_a_risk():
    """status_flag=4 still in force: no concrete defect in the contract → no warning (false positive)."""
    text = SAMPLE.read_text(encoding="utf-8")

    def fake_lookup(doc_num: str, **kwargs):
        return {
            "doc_id": doc_num,
            "doc_num": doc_num,
            "title": "Bộ luật Lao động" if doc_num.startswith("45/") else "Bộ luật Dân sự",
            "doc_type": "Bộ luật",
            "status_flag": 4 if doc_num.startswith("45/") else 1,
            "eff_flag": "Hết hiệu lực một phần" if doc_num.startswith("45/") else "Còn hiệu lực",
            "eff_from": "2021-01-01",
            "eff_to": None,
            "issue_date": "2019-11-20" if doc_num.startswith("45/") else "2015-11-24",
            "source_url": None,
        }

    with patch("app.agents.preamble_citations._lookup_doc", side_effect=fake_lookup):
        risks = check_preamble_citations(text, as_of_date="2026-07-15")
    assert risks == []


def test_preamble_partial_effect_is_context_next_to_a_real_problem():
    text = SAMPLE.read_text(encoding="utf-8")

    def fake_lookup(doc_num: str, **kwargs):
        expired = doc_num.startswith("91/")
        return {
            "doc_id": doc_num, "doc_num": doc_num, "title": "Bộ luật Lao động" if not expired else "Bộ luật Dân sự",
            "doc_type": "Bộ luật", "status_flag": 2 if expired else 4,
            "eff_flag": "Hết hiệu lực toàn bộ" if expired else "Hết hiệu lực một phần",
            "eff_from": "2021-01-01", "eff_to": None,
            "issue_date": "2019-11-20" if not expired else "2015-11-24", "source_url": None,
        }

    with patch("app.agents.preamble_citations._lookup_doc", side_effect=fake_lookup):
        risks = check_preamble_citations(text, as_of_date="2026-07-15")
    assert len(risks) == 1
    assert risks[0].severity == "critical"
    assert any("một phần" in r.lower() for r in risks[0].reasons or [])


def test_lookup_doc_maps_row_and_passes_spelling_variants(monkeypatch):
    import app.agents.preamble_citations as pre
    import app.infrastructure.retrieval.context as ctx

    seen = {}

    class Docs:
        def find_row_by_doc_num(self, variants):
            seen["variants"] = variants
            return ("D1", "145/2020/NĐ-CP", "Nghị định", "Nghị định", 1, "ok", None, None, None, "u")

    monkeypatch.setattr(ctx, "get_legal_docs", lambda: Docs())
    out = pre._lookup_doc("145/2020/NĐ-CP")
    assert out["doc_id"] == "D1" and out["status_flag"] == 1
    assert seen["variants"][0] == "145/2020/NĐ-CP"
    assert "145/2020/ND-CP" in seen["variants"]


def test_lookup_doc_returns_none_when_missing_or_repository_fails(monkeypatch):
    import app.agents.preamble_citations as pre
    import app.infrastructure.retrieval.context as ctx

    class Missing:
        def find_row_by_doc_num(self, variants):
            return None

    class Broken:
        def find_row_by_doc_num(self, variants):
            raise RuntimeError("db down")

    monkeypatch.setattr(ctx, "get_legal_docs", lambda: Missing())
    assert pre._lookup_doc("1/2020/NĐ-CP") is None
    monkeypatch.setattr(ctx, "get_legal_docs", lambda: Broken())
    assert pre._lookup_doc("1/2020/NĐ-CP") is None


_ADMIN_PREAMBLE = (
    "HỢP ĐỒNG LAO ĐỘNG\n"
    "- Căn cứ Bộ luật Lao động ngày 20 tháng 11 năm 2019;\n"
    "- Căn cứ Luật Bảo hiểm xã hội ngày 29 tháng 6 năm 2024;\n"
    "- Căn cứ Quyết định số 11/2026/QĐ-KT/EONTECH ngày 05 tháng 11 năm 2026 "
    "của Giám đốc Công ty TNHH EON Tech về quy chế lương;\n"
    "Hôm nay ngày 16 tháng 11 năm 2026\n"
    "Điều 1\n"
)


def test_parse_law_without_so_hieu_gets_name_and_date():
    cites = {c.name_hint: c for c in parse_can_cu_citations(_ADMIN_PREAMBLE)}
    assert cites["Lao động"].doc_num is None
    assert cites["Lao động"].cited_date.isoformat() == "2019-11-20"
    assert cites["Bảo hiểm xã hội"].cited_date.isoformat() == "2024-06-29"


def test_law_without_so_hieu_is_resolved_by_name_and_date_and_internal_decision_skipped():
    seen = []

    def by_name(name, d):
        seen.append((name, d.isoformat()))
        return {
            "doc_id": name, "doc_num": "45/2019/QH14" if "Lao" in name else "41/2024/QH15",
            "title": f"Luật {name}", "doc_type": "Luật", "status_flag": 1,
            "eff_flag": "Còn hiệu lực", "eff_from": "2021-01-01", "eff_to": None,
            "issue_date": d.isoformat(), "source_url": None,
        }

    with (
        patch("app.agents.preamble_citations._lookup_doc_by_name", side_effect=by_name),
        patch("app.agents.preamble_citations._lookup_doc") as by_num,
    ):
        risks = check_preamble_citations(_ADMIN_PREAMBLE, as_of_date="2026-11-16")
    assert risks == []
    assert seen == [("Lao động", "2019-11-20"), ("Bảo hiểm xã hội", "2024-06-29")]
    by_num.assert_not_called()  # the company decision never hits the state-law store


def test_law_without_so_hieu_missing_from_store_reports_name_and_date():
    with patch("app.agents.preamble_citations._lookup_doc_by_name", return_value=None):
        risks = check_preamble_citations(_ADMIN_PREAMBLE, as_of_date="2026-11-16")
    reasons = risks[0].reasons
    assert any("Lao động" in r and "2019-11-20" in r for r in reasons)
    assert not any("EONTECH" in r or "11/2026" in r for r in reasons)
    assert not any("không có số hiệu" in r for r in reasons)


def test_review_preamble_basis_keeps_only_verified_effective_laws():
    from app.agents.preamble_citations import review_preamble

    text = SAMPLE.read_text(encoding="utf-8")

    def fake_lookup(doc_num: str, **kwargs):
        ok = doc_num.startswith("45/")
        return {
            "doc_id": "1", "doc_num": doc_num, "title": "x", "doc_type": "Bộ luật",
            "status_flag": 1 if ok else 2, "eff_flag": "Còn hiệu lực" if ok else "Hết hiệu lực toàn bộ",
            "eff_from": "2021-01-01", "eff_to": None if ok else "2020-01-01",
            "issue_date": "2019-11-20", "source_url": None,
        }

    with patch("app.agents.preamble_citations._lookup_doc", side_effect=fake_lookup) as lookup:
        risks, basis = review_preamble(text, as_of_date="15/07/2026")
    assert basis == ["45/2019/QH14"]
    assert risks and risks[0].severity == "critical"  # the expired 91/2015 is still reported
    assert lookup.call_count == 2  # one store lookup per «Căn cứ» line, shared by risks and basis


def _document_row(title, kind, issued="2020-04-20", status=1):
    return (title, "12/2020/QH14", title, kind, status, None,
            date(2021, 1, 1), None, date.fromisoformat(issued), None)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("kind,other", [("Luật", "Nghị quyết"), ("Thông tư", "Quyết định")])
def test_number_collisions_use_type_and_name_not_row_order(kind, other, reverse):
    from app.infrastructure.db.legal_repository import _select_document_row

    wanted = _document_row(f"{kind} Bảo vệ dữ liệu", kind, status=2)
    unrelated = _document_row(f"{other} về chương trình giám sát", other)
    rows = [wanted, unrelated][::-1] if reverse else [wanted, unrelated]
    assert _select_document_row(rows, name_hint="Bảo vệ dữ liệu", doc_type=kind) == wanted
    assert _select_document_row(rows) is None
    assert _select_document_row([unrelated], name_hint="Bảo vệ dữ liệu", doc_type=kind) is None


def test_same_type_collisions_use_name_then_date_and_keep_real_date_mismatches():
    from app.infrastructure.db.legal_repository import _select_document_row

    first = _document_row("Bộ Luật Bảo vệ dữ liệu", "Luật")
    second = _document_row("Bộ luật Bảo vệ dữ liệu", "Bộ luật", "2020-05-20")
    other = _document_row("Luật Quản lý tài sản", "Luật")
    assert _select_document_row([other, first], name_hint="bảo vệ dữ liệu", doc_type="Bộ luật") == first
    assert _select_document_row([first, second], name_hint="Bảo vệ dữ liệu", doc_type="Luật") is None
    assert _select_document_row([first, second], issue_date=date(2020, 5, 20)) == second
    # One matching identity with a wrong cited date must still reach the date-mismatch check.
    assert _select_document_row([first], issue_date=date(2020, 1, 1)) == first


def test_lookup_passes_citation_identity_to_repository(monkeypatch):
    import app.agents.preamble_citations as pre
    import app.infrastructure.retrieval.context as ctx

    seen = {}

    class Docs:
        def find_row_by_doc_num(self, variants, **hints):
            seen.update(hints)
            return _document_row("Luật Bảo vệ dữ liệu", "Luật")

    monkeypatch.setattr(ctx, "get_legal_docs", lambda: Docs())
    cite = parse_can_cu_citations("Căn cứ Luật Bảo vệ dữ liệu số 12/2020/QH14 ngày 20/04/2020;")[0]
    row = pre._lookup_doc(cite.doc_num, cite=cite)
    assert row["title"] == "Luật Bảo vệ dữ liệu"
    assert seen == dict(name_hint="Bảo vệ dữ liệu", doc_type="Luật", issue_date=date(2020, 4, 20))


def test_citations_with_same_number_but_different_identities_are_not_deduplicated():
    text = ("Căn cứ Luật Bảo vệ dữ liệu số 12/2020/QH14 ngày 20/04/2020;\n"
            "Căn cứ Nghị quyết Giám sát số 12/2020/QH14 ngày 12/03/2020;\n")
    assert len(parse_can_cu_citations(text + text)) == 2


def test_governing_documents_preserve_citation_identity(monkeypatch):
    import app.agents.preamble_citations as pre
    from app.agents.workflow import _governing_docs

    seen = []

    def lookup(number, *, cite=None):
        seen.append(cite.name_hint if cite else None)
        return {"doc_id": cite.name_hint} if cite else None

    monkeypatch.setattr(pre, "_lookup_doc", lookup)
    text = ("Căn cứ Luật Bảo vệ dữ liệu số 12/2020/QH14;\n"
            "Căn cứ Nghị quyết Giám sát số 12/2020/QH14;\n")
    assert len(_governing_docs(["12/2020/QH14"], None, text)) == 2
    assert seen == ["Bảo vệ dữ liệu", "Giám sát"]
