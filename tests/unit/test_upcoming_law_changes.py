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


def test_changes_after_contract_end_are_dropped(monkeypatch):
    monkeypatch.setattr("app.infrastructure.retrieval.context.get_legal_docs", lambda: 1 / 0)
    row = {**LAW, "eff_to": "2027-06-01"}
    assert check_upcoming_changes([row], TODAY, until=date(2027, 3, 1)) == []
    assert check_upcoming_changes([row], TODAY, until=date(2026, 6, 1)) == []  # contract already over
    assert len(check_upcoming_changes([row], TODAY, until=date(2027, 12, 31))) == 1


def test_info_alert_is_in_markdown_report():
    from app.application.use_cases import report

    assert report.UPCOMING_CHANGES_REF == effectivity.UPCOMING_CHANGES_REF
    risk = upcoming_change_risk(upcoming_changes(LAW, [_rel("B", "2027-07-01")], TODAY)).model_dump()
    md = report.render_markdown({
        "contract": {"filename": "x.pdf", "contract_id": "c", "uploaded_at": None},
        "summary": {"clause_count": 0, "clauses_checked": None, "clauses_unchecked": 0,
                    "findings_by_severity": {"critical": 0, "warning": 0, "info": 1, "ok": 0}},
        "generated_at": "2026-12-01", "analysis": {}, "risks": [risk], "usage": None, "disclaimer": "d",
    })
    assert "**Nguồn luật sắp thay đổi hiệu lực:**" in md and "B/2026/QH15" in md


EXPIRED = {"doc_id": "X", "doc_num": "10/2020/NĐ-CP", "title": "Nghị định X", "status_flag": 2,
           "eff_from": "2020-07-01", "eff_to": "2026-07-01"}
SIGNED = date(2025, 3, 1)


def test_status_2_judged_by_eff_to_at_a_past_date():
    assert effectivity.evaluate_document_effectivity(EXPIRED, SIGNED).ok_to_cite
    assert not effectivity.evaluate_document_effectivity(EXPIRED, TODAY).ok_to_cite
    assert not effectivity.evaluate_document_effectivity({**EXPIRED, "eff_to": None}, SIGNED).ok_to_cite


def test_lapsed_after_signing_is_reported_with_successor():
    succ = {**_rel("Y", "2026-07-01"), "base_doc_id": "X"}
    [c] = effectivity.past_changes(EXPIRED, [succ], SIGNED, TODAY)
    assert (c["loai"], c["ngay_thay_doi"], c["van_ban_moi"]) == ("da_het_hieu_luc", "2026-07-01", "Y/2026/QH15")
    risk = upcoming_change_risk([c])
    assert risk.severity == "warning" and risk.reasons[0].startswith("[Đã thay đổi sau ngày ký]")
    # Already expired at signing, or still in force today: not this check's business.
    assert effectivity.past_changes(EXPIRED, [], date(2026, 8, 1), TODAY) == []
    assert effectivity.past_changes(LAW, [], SIGNED, TODAY) == []


def test_check_reports_lapse_only_while_contract_runs(monkeypatch):
    monkeypatch.setattr("app.infrastructure.retrieval.context.get_legal_docs", lambda: 1 / 0)
    [risk] = check_upcoming_changes([EXPIRED], TODAY, until=date(2028, 3, 1), since=SIGNED)
    assert "đã hết hiệu lực từ ngày 2026-07-01" in risk.reasons[0]
    assert check_upcoming_changes([EXPIRED], TODAY, until=date(2026, 9, 1), since=SIGNED) == []
    assert check_upcoming_changes([EXPIRED], TODAY) == []  # no signing date: nothing to look back to


def test_check_upcoming_changes_survives_db_failure(monkeypatch):
    def boom():
        raise RuntimeError("no db")

    monkeypatch.setattr("app.infrastructure.retrieval.context.get_legal_docs", boom)
    [risk] = check_upcoming_changes([{**LAW, "eff_to": "2027-02-01"}], TODAY)
    assert risk.reasons[0].startswith("[Trong vòng 6 tháng]")
    assert effectivity.check_upcoming_changes([], TODAY) == []


def test_stale_not_yet_effective_flag_follows_the_date():
    stale = {**LAW, "status_flag": 3, "eff_flag": "Chưa có hiệu lực", "eff_from": "2026-12-01"}
    eff = effectivity.evaluate_document_effectivity(stale, TODAY)
    assert eff.ok_to_cite and "Chưa có hiệu lực" not in eff.detail
    assert not effectivity.evaluate_document_effectivity(stale, date(2026, 11, 30)).ok_to_cite
    assert not effectivity.evaluate_document_effectivity({**stale, "eff_from": None}, TODAY).ok_to_cite


def test_fixed_rules_never_quote_another_labor_code(monkeypatch):
    from app.agents import labor_code_resolver as resolver

    for doc_num, expected in (("10/2012/QH13", None), (resolver.RULES_CODE, {"doc_num": resolver.RULES_CODE})):
        monkeypatch.setattr(resolver, "resolve_labor_code_document", lambda as_of, n=doc_num: {"doc_num": n})
        assert resolver.resolve_rules_code_document("2020-06-01") == expected
