"""Laws in force today but scheduled to lapse / be replaced / be amended within a year."""

from datetime import date

from app.agents import effectivity
from app.agents.effectivity import check_upcoming_changes, upcoming_change_risk, upcoming_changes

TODAY = date(2026, 12, 1)
LAW = {"doc_id": "A", "doc_num": "45/2019/QH14", "title": "Bộ luật Lao động", "status_flag": 1, "eff_from": "2021-01-01"}


def _rel(doc_id, eff_from, rel="thay_the"):
    return {"base_doc_id": "A", "doc_id": doc_id, "doc_num": f"{doc_id}/2026/QH15", "title": "Luật mới",
            "eff_from": eff_from, "source_url": None, "relation_type": rel}


def test_own_eff_to_bucketed_by_horizon():
    for eff_to, label in (("2026-12-20", "1 tháng"), ("2027-04-01", "6 tháng"), ("2027-10-01", "1 năm")):
        [c] = upcoming_changes({**LAW, "eff_to": eff_to}, [], TODAY)
        assert (c["loai"], c["trong_vong"]) == ("het_hieu_luc", label)


def test_beyond_a_year_or_already_expired_is_silent():
    assert upcoming_changes({**LAW, "eff_to": "2028-01-01"}, [], TODAY) == []
    assert upcoming_changes({**LAW, "eff_to": "2026-11-01"}, [], TODAY) == []
    assert upcoming_changes({**LAW, "status_flag": 2}, [_rel("B", "2027-01-01")], TODAY) == []


def test_newer_replacing_and_amending_docs():
    out = upcoming_changes(LAW, [_rel("B", "2027-07-01"), _rel("C", "2027-01-01", "sua_doi_bo_sung")], TODAY)
    assert [(c["loai"], c["van_ban_moi"]) for c in out] == [("sua_doi", "C/2026/QH15"), ("thay_the", "B/2026/QH15")]


def test_eff_to_same_day_as_successor_is_one_line():
    [c] = upcoming_changes({**LAW, "eff_to": "2027-01-01"}, [_rel("B", "2027-01-01")], TODAY)
    assert c["loai"] == "thay_the"


def test_older_related_doc_is_not_a_successor():
    # The base law came into force after this "related" one: it is the predecessor, not a change ahead.
    assert upcoming_changes({**LAW, "eff_from": "2027-03-01", "status_flag": 1, "eff_to": None},
                            [_rel("B", "2027-02-01")], date(2027, 3, 2)) == []


def test_risk_severity_and_status_wording():
    soon = upcoming_change_risk(upcoming_changes({**LAW, "eff_to": "2026-12-20"}, [], TODAY))
    later = upcoming_change_risk(upcoming_changes(LAW, [_rel("B", "2027-07-01")], TODAY))
    assert soon.severity == "warning" and later.severity == "info"
    assert "hết hiệu lực" not in soon.legal_citations[0].status.lower()
    assert "B/2026/QH15" in later.reasons[0] and "[Trong vòng 1 năm]" in later.reasons[0]
    assert upcoming_change_risk([]) is None


def test_check_upcoming_changes_survives_db_failure(monkeypatch):
    def boom():
        raise RuntimeError("no db")

    monkeypatch.setattr("app.infrastructure.retrieval.context.get_legal_docs", boom)
    [risk] = check_upcoming_changes([{**LAW, "eff_to": "2027-02-01"}], TODAY)
    assert risk.reasons[0].startswith("[Trong vòng 6 tháng]")
    assert effectivity.check_upcoming_changes([], TODAY) == []
