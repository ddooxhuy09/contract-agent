"""Preamble «Căn cứ …» citation parsing + validation helpers."""

from pathlib import Path
from unittest.mock import patch

from app.agents.preamble_citations import (
    check_preamble_citations,
    parse_can_cu_citations,
)
from app.schemas.contract import RiskItem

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

    def fake_lookup(doc_num: str):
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

    def fake_lookup(doc_num: str):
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


def test_preamble_ok_when_docs_valid():
    text = SAMPLE.read_text(encoding="utf-8")

    def fake_lookup(doc_num: str):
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

    def fake_lookup(doc_num: str):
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

    def fake_lookup(doc_num: str):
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

    def fake_lookup(doc_num: str):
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
