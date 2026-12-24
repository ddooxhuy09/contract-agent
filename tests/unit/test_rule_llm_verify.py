"""RED_FLAG_LLM_VERIFY: fixed-rule hits become candidates the judge confirms or rejects."""

import asyncio
from types import SimpleNamespace

import pytest

import app.agents.labor_red_flags as red_flags
import app.agents.workflow as wf
from app.schemas.contract import Clause, ContractAnalysis, LegalCitation, RiskFinding, RiskItem

pytestmark = pytest.mark.usefixtures("stub_deterministic_checks")

_TEXT = "HỢP ĐỒNG LAO ĐỘNG\nĐiều 1. Kỷ luật.\nĐiều 2. Lương."
_RULE = "Phạt tiền / khấu trừ lương"


def _analysis() -> ContractAnalysis:
    return ContractAnalysis(
        contract_id="c-v",
        contract_type="Hợp đồng lao động",
        clauses=[Clause(clause_number="1", title="Kỷ luật", summary="Kỷ luật"), Clause(clause_number="2", title="Lương", summary="Lương")],
    )


def _rule_risk() -> RiskItem:
    return RiskItem(
        clause_ref="Điều 1", issue="Phạt tiền", severity="critical", title=_RULE,
        findings=[RiskFinding(key="fine_deduct_wage", title=_RULE, severity="critical", reason="Cấm phạt tiền")],
    )


def test_merged_recommendation_deduplicates_actions_and_keeps_additional_advice():
    rule = _rule_risk().model_copy(update={"actions": ["Bỏ phạt tiền."]})
    judged = RiskItem(clause_ref="Điều 1", severity="warning", issue="Cần sửa nghĩa vụ.",
                      actions=["Sửa nghĩa vụ."],
                      recommendation="- Sửa nghĩa vụ.\nGiữ các phần không liên quan.")
    combined, = wf._merge_rule_findings([rule, judged])
    assert combined.recommendation.splitlines() == [
        "- Bỏ phạt tiền.", "- Sửa nghĩa vụ.", "Giữ các phần không liên quan.",
    ]
    assert combined.findings == rule.findings and combined.severity == "critical"


@pytest.fixture
def run(monkeypatch):
    calls = []
    monkeypatch.setattr(wf, "parse_contract", lambda *a: _analysis())
    monkeypatch.setattr(red_flags, "check_labor_red_flags", lambda *a, **k: [_rule_risk()])

    def setup(verify: bool, judge):
        monkeypatch.setattr(wf, "get_settings", lambda: SimpleNamespace(red_flag_llm_verify=verify))

        def fake_eval(clause, provider, **kw):
            calls.append((clause.clause_number, kw.get("rule_hint")))
            return judge(clause, kw.get("rule_hint"))

        monkeypatch.setattr(wf, "evaluate_clause", fake_eval)
        return asyncio.run(wf.run_analysis_workflow(_TEXT, "c-v"))

    return setup, calls


def _by_clause(risks):
    return {r.clause_ref: r for r in risks}


def test_merging_preserves_both_rule_and_per_issue_judge_evidence():
    rule = _rule_risk()
    finding = RiskFinding(key="judge:1", title="Thử việc", reason="Thời hạn vượt giới hạn.",
                          severity="critical", violated_text="Thử việc trong bốn tháng.")
    judged = RiskItem(clause_ref=rule.clause_ref, issue=finding.reason, reasons=[finding.reason],
                      severity="critical", findings=[finding])
    merged = wf._merge_rule_findings([rule, judged])
    assert len(merged) == 1
    assert [f.key for f in merged[0].findings] == ["fine_deduct_wage", "judge:1"]
    assert finding.reason in merged[0].reasons


def test_flag_off_still_reviews_every_rule_clause(run):
    setup, calls = run
    analysis, risks = setup(False, lambda c, h: None)
    assert sorted(c for c, _ in calls) == ["1", "2"]
    assert all(h is None for _, h in calls)
    assert _by_clause(risks)["Điều 1"].severity == "critical"
    assert analysis.coverage["phat_hien"]["dieu_chi_kiem_bang_quy_tac"] == []


def test_flag_on_judge_rejects_downgrades_to_info(run):
    setup, calls = run
    ok = RiskItem(clause_ref="Điều 1", issue="Câu phủ định: công ty không phạt tiền.", severity="ok", finding_type="khong_co")
    analysis, risks = setup(True, lambda c, h: ok if h else None)
    assert ("1", _RULE) in calls and ("2", None) in calls
    r = _by_clause(risks)["Điều 1"]
    assert r.severity == "info" and all(f.severity == "info" for f in r.findings)
    assert "không xác nhận" in r.confidence_notes[-1] and "Câu phủ định" in r.confidence_notes[-1]
    assert analysis.coverage["chua_kiem"] == 0
    assert analysis.coverage["phat_hien"]["so_dieu_co_rui_ro"] == 0


def test_flag_on_judge_confirms_keeps_single_rule_risk(run):
    setup, _ = run
    confirm = RiskItem(clause_ref="Điều 1", issue="Phạt tiền trái luật", severity="warning")
    _, risks = setup(True, lambda c, h: confirm if h else None)
    on_1 = [r for r in risks if r.clause_ref == "Điều 1"]
    assert len(on_1) == 1 and on_1[0].severity == "critical" and on_1[0].findings
    assert "Phạt tiền trái luật" in on_1[0].issue


@pytest.mark.parametrize("error,status", [(RuntimeError("lỗi mạng"), "unchecked_error"),
                                         (wf.JudgeUnparsable("JSON lỗi"), "unparsable")])
def test_flag_on_judge_failure_keeps_rule_risk_and_marks_incomplete(run, error, status):
    setup, _ = run

    def judge(c, h):
        if h:
            raise error
        return None

    analysis, risks = setup(True, judge)
    assert _by_clause(risks)["Điều 1"].severity == "critical"
    assert analysis.coverage["chua_kiem"] == 1
    assert analysis.coverage["chua_kiem_chi_tiet"] == [{"clause_ref": "Điều 1", "status": status}]


def test_unchecked_clause_withholds_partial_rule_draft(monkeypatch):
    monkeypatch.setattr("app.agents.legal_alerts.scan_legal_alerts", lambda *a: {
        "alerts": [], "unresolved_sources": [],
    })
    rule = _rule_risk().model_copy(update={
        "revised_clause": "Bản sửa chỉ sửa một vấn đề, có thể còn nghĩa vụ sai khác.",
        "recommendation": "Bỏ phạt. «Bản sửa chưa kiểm chứng»",
        "actions": ["Bỏ phạt tiền."],
    })
    _, risks = wf._finalize(None, [{"clause_ref": "Điều 1", "status": "unparsable"}],
                           [rule], "", None)
    assert risks[0].revised_clause is None
    assert risks[0].recommendation == "- Bỏ phạt tiền."
    assert risks[0].findings == rule.findings


@pytest.mark.parametrize("verify", [False, True])
def test_rule_hit_does_not_hide_an_independent_semantic_finding(run, verify):
    setup, calls = run
    extra = RiskItem(clause_ref="Điều 1", title="Hạn chế nghỉ việc", severity="warning",
                     issue="Người lao động bị buộc tiếp tục làm việc trong mọi trường hợp.",
                     summary_topics=["Quyền chấm dứt hợp đồng"],
                     actions=["Bỏ hạn chế quyền nghỉ việc."], finding_type="vi_pham")
    analysis, risks = setup(verify, lambda c, h: extra if c.clause_number == "1" else None)
    assert {c for c, _ in calls} == {"1", "2"}
    same_clause = [r for r in risks if r.clause_ref == "Điều 1"]
    assert len(same_clause) == 1
    combined = same_clause[0]
    assert combined.findings[0].key == "fine_deduct_wage"
    assert extra.issue in combined.issue
    assert extra.actions[0] in combined.actions
    assert "Quyền chấm dứt hợp đồng" in combined.summary_topics
    assert analysis.coverage["chua_kiem"] == 0


@pytest.mark.parametrize("severity,kind", [("info", "gop_y"), ("info", "thieu_noi_dung"),
                                          ("info", None), ("ok", "vi_pham"), ("ok", None)])
def test_only_explicit_consistent_rejection_can_downgrade_rule(run, severity, kind):
    setup, _ = run
    verdict = RiskItem(clause_ref="Điều 1", issue="Cần kiểm tra quyền lợi bị giảm.",
                       severity=severity, finding_type=kind)
    _, risks = setup(True, lambda c, h: verdict if h else None)
    assert _by_clause(risks)["Điều 1"].severity == "critical"


def _finding(key, quote, *khoan, title="Lỗi"):
    return RiskFinding(key=key, title=title, reason=title, severity="critical", violated_text=quote, legal_citations=[
        LegalCitation(title="BLLĐ", doc_number="45/2019/QH14", article=a, clause=k) for a, k in khoan])


def test_same_sentence_and_khoan_is_one_finding_but_other_violations_stay():
    fine = "Đi muộn bị phạt 500.000 đồng/lần."
    trial = "Thử việc 90 ngày, hưởng 60% lương."
    rule = _finding("fine_deduct_wage", f"d) {fine}", ("Điều 127", "Khoản 2"), ("Điều 102", "Khoản 1"))
    merged = wf._fold_duplicate_findings([rule], [
        _finding("judge:1", trial, ("Điều 25", "Khoản 2")),
        _finding("judge:2", trial, ("Điều 26", None)),
        _finding("judge:3", fine, ("Điều 127", "Khoản 2"), title="Phạt tiền đi muộn"),
        _finding("judge:4", fine, ("Điều 94", "Khoản 1")),
    ])
    assert [f.key for f in merged] == ["fine_deduct_wage", "judge:1", "judge:2", "judge:4"]
    assert merged[0].title == "Phạt tiền đi muộn"
    assert [c.article for c in merged[0].legal_citations] == ["Điều 127", "Điều 102"]
    # The UI counts reasons without a finding, so a folded rule must not leave its wording behind.
    risk = lambda f: RiskItem(clause_ref="Điều 2", issue=f.reason, reasons=[f.reason], severity="critical", findings=[f])
    judged = _finding("judge:1", fine, ("Điều 127", "Khoản 2"), title="Phạt tiền đi muộn")
    combined, = wf._merge_rule_findings([risk(rule), risk(judged)])
    assert combined.reasons == ["Phạt tiền đi muộn"] and combined.issue == "Phạt tiền đi muộn"
