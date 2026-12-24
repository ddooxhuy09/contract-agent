from app.domain.revisions import revision_scope, selected_revision
from app.domain.analysis_control import analysis_checkpoint

import asyncio
import operator
import re
import uuid
from datetime import date, datetime
from typing import Annotated, TypedDict

from langgraph.graph import StateGraph, START, END
from langgraph.types import Command, Send, interrupt

from app.schemas.contract import ContractAnalysis, Clause, RiskFinding, RiskItem
from app.core.logging import diagnostic_event, diagnostic_stage, diagnostic_step, error_metadata, logger
from app.domain.errors import AnalysisFailedError
from app.domain.errors import NotFoundError
from app.agents.clause_parser import parse_contract
from app.agents.effectivity import check_upcoming_changes, legal_timeline, stamp_legal_basis
from app.core.dates import parse_vn_date
from app.agents.risk_flagger import JudgeUnparsable, evaluate_clause
from app.agents.llm_client import DEFAULT_PROVIDER
from app.core.settings import get_settings

# Bound the concurrent clause checks in each run to limit bursts to the provider.
_MAX_CONCURRENT_CLAUSE_CHECKS = 4
# Graph-level retry budgets. `extract` loops back onto itself on *exception*
# (transient network / rate-limit errors the inline code does not retry), then gives
# up gracefully. judge_clause retries internally because Send-spawned branches lose
# their payload on a graph-edge cycle.
_MAX_EXTRACT_RETRIES = 2
_MAX_JUDGE_RETRIES = 2


class AnalysisState(TypedDict):
    version_id: str | None
    contract_text: str
    contract_id: str
    provider: str
    analysis: ContractAnalysis | None
    risks: Annotated[list[RiskItem], operator.add]
    # Clauses the judge could not assess: {"clause_ref", "status"} (unchecked_error | unparsable).
    unchecked: Annotated[list[dict], operator.add]
    attempts: int
    _extract_failed: bool
    # Human-in-the-loop (review) bookkeeping.
    review_mode: bool
    _approved: bool
    _edited_risks: list[dict]
    # Supervisor bookkeeping: which subgraph to run next.
    _plan: str
    _extract_started: bool
    _evaluated: bool
    # Retained for coverage compatibility; every clause now receives a full judge pass.
    skip_llm_clauses: list[str]
    # RED_FLAG_LLM_VERIFY: rule hits the judge did not confirm: {"clause": "7", "reason": "..."}.
    rule_rejected: Annotated[list[dict], operator.add]
    # Số hiệu of the contract's own «Căn cứ» laws that passed the preamble check (run before any clause).
    declared_basis: list[str]


class ClauseState(TypedDict):
    clause: Clause
    contract_id: str
    provider: str
    contract_type: str | None
    as_of_date: str | None
    job_context: str | None
    # RED_FLAG_LLM_VERIFY: titles of the fixed rules that fired on this Điều, else None.
    rule_hint: str | None
    declared_basis: list[str] | None

# Output schemas for the nested subgraphs. Limiting what each subgraph writes back
# to the parent state is REQUIRED: without it, a subgraph echoes every channel it
# received as output, and channels with a reducer (e.g. `risks` uses operator.add)
# get re-applied on the resume path after an interrupt -> duplicated risks.
class _ExtractOutput(TypedDict):
    analysis: ContractAnalysis | None
    attempts: int
    _extract_failed: bool


class _EvaluateOutput(TypedDict):
    risks: list[RiskItem]
    unchecked: list[dict]
    skip_llm_clauses: list[str]
    rule_rejected: list[dict]


class _ReviewOutput(TypedDict):
    _approved: bool
    _edited_risks: list[dict] | None


@diagnostic_step('analysis.extract')
async def _extract_node(state: AnalysisState) -> dict:
    await analysis_checkpoint()
    attempts = state.get("attempts", 0) + 1
    try:
        analysis = await asyncio.to_thread(parse_contract, state["contract_text"], state["contract_id"], state["provider"])
        await analysis_checkpoint()
        logger.info(f"Extract done: contract_id={state['contract_id']} clause_count={len(analysis.clauses)}")
        return {"analysis": analysis, "attempts": attempts, "_extract_failed": False}
    except Exception as e:
        await analysis_checkpoint()
        diagnostic_event('analysis_extract_failed', status='failed', attempt=attempts, **error_metadata(e))
        logger.error("Extract failed: contract_id=%s error_type=%s attempt=%s", state['contract_id'], type(e).__name__, attempts)
        return {"analysis": None, "attempts": attempts, "_extract_failed": True}


async def _judge_clause_node(state: ClauseState) -> dict:
    with diagnostic_stage('analysis.judge', clause_number=state['clause'].clause_number):
        clause = state["clause"]
        hint = state.get("rule_hint")
        logger.info(f"Judging clause: contract_id={state['contract_id']} clause_number={clause.clause_number}")
        # Judge branches are spawned via Send, so a graph-edge retry loop would lose the
        # per-clause payload. Retry on exception inside the node instead (initial attempt
        # + up to _MAX_JUDGE_RETRIES), so transient network/rate-limit errors don't
        # silently drop the clause.
        for attempt in range(1, _MAX_JUDGE_RETRIES + 2):
            await analysis_checkpoint()
            try:
                risk = await asyncio.to_thread(
                    evaluate_clause,
                    clause,
                    state["provider"],
                    contract_id=state["contract_id"],
                    contract_type=state.get("contract_type"),
                    as_of_date=state.get("as_of_date"),
                    job_context=state.get("job_context"),
                    **({"rule_hint": hint} if hint else {}),
                    **({"declared_basis": state["declared_basis"]} if state.get("declared_basis") else {}),
                )
                await analysis_checkpoint()
                if hint:
                    return _rule_verdict(clause, risk)
                if risk:
                    logger.info("Judge result: contract_id=%s clause=%s severity=%s",
                        state["contract_id"], clause.clause_number, risk.severity)
                else:
                    logger.info("Judge result: contract_id=%s clause=%s severity=ok (no issue)",
                        state["contract_id"], clause.clause_number)
                return {"risks": [risk] if risk else []}
            except JudgeUnparsable as e:
                await analysis_checkpoint()
                diagnostic_event('analysis_clause_unchecked', status='rejected', error_code='judge_unparsable',
                                 clause_number=clause.clause_number, attempt=attempt)
                # The judge already retried its own output once; do not burn more calls.
                logger.error("Judge output unusable: contract_id=%s clause_number=%s error_type=%s", state['contract_id'], clause.clause_number, type(e).__name__)
                return {"risks": [], "unchecked": [_unchecked(clause, "unparsable")]}
            except Exception as e:
                await analysis_checkpoint()
                diagnostic_event('analysis_judge_failed', status='failed', clause_number=clause.clause_number,
                                 attempt=attempt, **error_metadata(e))
                logger.error(
                    "Judge failed: contract_id=%s clause_number=%s error_type=%s attempt=%s/%s",
                    state['contract_id'], clause.clause_number, type(e).__name__, attempt, _MAX_JUDGE_RETRIES + 1,
                )
        return {"risks": [], "unchecked": [_unchecked(clause, "unchecked_error")]}


def _unchecked(clause: Clause, status: str) -> dict:
    return {"clause_ref": f"Điều {clause.clause_number}", "status": status}


def _rule_verdict(clause: Clause, risk: RiskItem | None) -> dict:
    """Keep the whole-clause judgement, including issues outside the rule hints."""
    if risk is not None and not (risk.severity == "ok" and risk.finding_type == "khong_co"):
        return {"risks": [risk]}
    reason = (risk.issue if risk is not None else "") or "Mô hình không xác nhận vi phạm."
    return {"risks": [], "rule_rejected": [{"clause": str(clause.clause_number), "reason": reason[:300]}]}


def _rule_hints(risks: list[RiskItem]) -> dict[str, str]:
    """Clause number -> titles of the critical red-flag rules that fired there (items carrying findings)."""
    from app.agents.labor_red_flags import clause_number_from_ref

    hints: dict[str, list[str]] = {}
    for r in risks:
        if r.severity != "critical" or not r.findings:
            continue
        n = clause_number_from_ref(r.clause_ref)
        if n:
            hints.setdefault(n, []).extend(f.title for f in r.findings)
    return {n: "; ".join(dict.fromkeys(t)) for n, t in hints.items()}


def _apply_rule_rejections(risks: list[RiskItem], rejected: list[dict] | None) -> list[RiskItem]:
    """Downgrade fixed-rule risks the judge did not confirm to "info", keeping the trail."""
    if not rejected:
        return risks
    from app.agents.labor_red_flags import clause_number_from_ref

    reasons = {r["clause"]: r["reason"] for r in rejected}
    out = []
    for r in risks:
        n = clause_number_from_ref(r.clause_ref) if r.findings else None
        if n in reasons and r.severity == "critical":
            note = f"Quét từ khoá nghi vi phạm nhưng mô hình kiểm tra lại không xác nhận: {reasons[n]}"
            findings = [f.model_copy(update={"severity": "info"}) for f in r.findings]
            r = r.model_copy(update={"severity": "info", "findings": findings,
                                     "confidence_notes": [*(r.confidence_notes or []), note]})
        out.append(r)
    return out


def _detection_summary(analysis: ContractAnalysis, risks: list[RiskItem], skipped: list[str]) -> dict:
    """What the findings say about detection — separate from how many clauses were scanned."""
    nums = {str(c.clause_number) for c in analysis.clauses}
    risks = [r for r in risks if r.severity != "info"]  # advice / unconfirmed rule hits are not risks
    flagged = {m.group(1) for r in risks if (m := re.search(r"(\d+)", r.clause_ref or ""))} & nums
    confs = [r.confidence for r in risks if r.confidence is not None]
    return {
        "so_rui_ro": len(risks),
        "so_dieu_co_rui_ro": len(flagged),
        "dieu_chua_phat_hien_rui_ro": sorted(nums - flagged, key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else 0)),
        "dieu_chi_kiem_bang_quy_tac": sorted({str(x) for x in skipped or []}, key=lambda x: int(x) if x.isdigit() else 0),
        "do_tin_cay_trung_binh": round(sum(confs) / len(confs), 2) if confs else None,
        "so_rui_ro_do_tin_cay_thap": sum(1 for c in confs if c < 0.7),
        "luu_y": (
            "«Điều chưa phát hiện rủi ro» nghĩa là hệ thống chưa tìm thấy vấn đề, không phải đã chứng minh hợp lệ. "
            "Mọi Điều đều được đưa qua đánh giá sâu; Điều đánh giá lỗi được liệt kê riêng trong phần chưa kiểm."
        ),
    }


def _fold_duplicate_findings(rules: list[RiskFinding], judged: list[RiskFinding]) -> list[RiskFinding]:
    """One finding when a rule and the judge quote the same sentence and cite the same khoản."""
    text = lambda f: " ".join(re.findall(r"\w+", (f.violated_text or "").casefold()))
    basis = lambda f: {(c.doc_number, c.article, c.clause) for c in f.legal_citations or [] if c.article}
    rank = {"ok": 0, "info": 1, "warning": 2, "critical": 3}
    judged, out = list(judged), []
    for rule in rules:
        quote = text(rule)
        same = next((f for f in judged if quote and text(f) and (quote in text(f) or text(f) in quote)
                     and basis(rule) & basis(f)), None)
        if same is not None:
            judged.remove(same)
            citations = list(same.legal_citations or [])
            citations.extend(c for c in rule.legal_citations or []
                             if (c.doc_number, c.article, c.clause) not in basis(same))
            # The judge names the violation precisely; the rule keeps its key and confidence.
            rule = rule.model_copy(update={
                "title": same.title, "reason": same.reason, "legal_citations": citations,
                "severity": max(rule.severity, same.severity, key=rank.__getitem__),
            })
        out.append(rule)
    return out + judged


def _merge_rule_findings(risks: list[RiskItem]) -> list[RiskItem]:
    """Attach rule evidence to the full judgement without losing additional issues."""
    is_rule = lambda r: bool(r.findings) and any(not f.key.startswith("judge:") for f in r.findings)
    rules = {r.clause_ref: r for r in risks if is_rule(r)}
    judged = {r.clause_ref for r in risks if not is_rule(r)}
    out = []
    rank = {"ok": 0, "info": 1, "warning": 2, "critical": 3}
    for risk in risks:
        if is_rule(risk) and risk.clause_ref in judged:
            continue
        rule = rules.get(risk.clause_ref) if not is_rule(risk) else None
        if rule is None:
            out.append(risk)
            continue
        actions = list(dict.fromkeys([*(rule.actions or []), *(risk.actions or [])]))
        citations = list(risk.legal_citations or [])
        citations.extend(c for c in rule.legal_citations or [] if c not in citations)
        topics = list(dict.fromkeys([*(rule.summary_topics or []), *(risk.summary_topics or [])]))
        findings = _fold_duplicate_findings(rule.findings or [], risk.findings or [])
        # A folded rule's wording would be shown and counted as one more problem.
        folded = {f.reason for f in rule.findings or []} - {f.reason for f in findings}
        reasons = list(dict.fromkeys([*(r for r in rule.reasons or rule.issue.splitlines() if r not in folded), *(risk.reasons or [risk.issue])]))
        severity = max((rule.severity, risk.severity), key=rank.__getitem__)
        out.append(risk.model_copy(update={
            "title": " · ".join(dict.fromkeys(filter(None, [rule.title, risk.title]))) or None,
            "issue": "\n".join(reasons), "reasons": reasons, "summary_topics": topics or None,
            "severity": severity, "findings": findings, "actions": actions or None,
            "legal_citations": citations or None,
            "legal_basis": "; ".join(dict.fromkeys(filter(None, [rule.legal_basis, risk.legal_basis]))) or None,
            "impact": list(dict.fromkeys([*(rule.impact or []), *(risk.impact or [])])) or None,
            "confidence_notes": list(dict.fromkeys([*(rule.confidence_notes or []), *(risk.confidence_notes or [])])) or None,
            "recommendation": "\n".join(dict.fromkeys([
                *(f"- {a}" for a in actions),
                *((risk.recommendation or "").splitlines()),
            ])).strip() or None,
            "finding_type": "vi_pham" if rule.severity in ("critical", "warning") else risk.finding_type,
        }))
    return out


def _with_coverage(
    analysis: ContractAnalysis | None,
    unchecked: list[dict],
    risks: list[RiskItem] | None = None,
    skipped: list[str] | None = None,
) -> ContractAnalysis | None:
    """Copy of ``analysis`` carrying how many clauses were really checked.

    ``risks == []`` must never be read as "clean" for a clause listed in ``unchecked``.
    ``ty_le_da_kiem`` is clause *coverage* only; detection quality is reported under ``phat_hien``.
    """
    if analysis is None:
        return None
    total = len(analysis.clauses)
    failed = list(unchecked or [])  # one entry per clause; clause_ref is not unique (an annex can repeat "Điều 1")
    checked = max(total - len(failed), 0)
    coverage = {
        "tong_so_dieu": total,
        "da_kiem": checked,
        "chua_kiem": len(failed),
        "ty_le_da_kiem": round(checked / total, 4) if total else 0.0,
        "chua_kiem_chi_tiet": failed,
        "pham_vi": "Tỷ lệ đã kiểm = số Điều đã được quét / tổng số Điều; không đo độ đầy đủ hay độ chính xác của phát hiện.",
    }
    if risks is not None:
        coverage["phat_hien"] = _detection_summary(analysis, risks, skipped or [])
    return analysis.model_copy(update={"coverage": coverage})


def _finalize(
    analysis: ContractAnalysis | None,
    unchecked: list[dict],
    risks: list[RiskItem],
    contract_text: str,
    skipped: list[str] | None,
    rule_rejected: list[dict] | None = None,
) -> tuple[ContractAnalysis | None, list[RiskItem]]:
    """Coverage + legal-date basis + Điều 21 checklist, and citation statuses stamped with their date."""
    risks = _merge_rule_findings(_apply_rule_rejections(risks, rule_rejected))
    unchecked_refs = {item["clause_ref"] for item in unchecked}
    risks = [risk.model_copy(update={
        "revised_clause": None,
        "recommendation": "\n".join(f"- {action}" for action in risk.actions or []) or None,
        "confidence_notes": [*(risk.confidence_notes or []),
                             "Chưa kiểm chứng toàn Điều; không hiển thị bản sửa dự phòng chỉ xử lý một số cờ quy tắc."],
    }) if risk.clause_ref in unchecked_refs else risk for risk in risks]
    alert_update = {}
    if analysis is not None:
        from datetime import timezone, timedelta
        from app.agents.legal_alerts import scan_legal_alerts
        from app.agents.effectivity import upcoming_change_risk, UPCOMING_CHANGES_REF
        now = datetime.now(timezone(timedelta(hours=7)))
        try:
            snapshot = scan_legal_alerts(analysis.model_dump(), [risk.model_dump() for risk in risks], contract_text, now.date())
            alert_update = {"legal_alerts": snapshot["alerts"], "legal_alerts_unresolved": snapshot["unresolved_sources"], "legal_alerts_checked_at": now.isoformat()}
            risks = [risk for risk in risks if risk.clause_ref != UPCOMING_CHANGES_REF]
            alert_risk = upcoming_change_risk(snapshot["alerts"])
            if alert_risk:
                risks.append(alert_risk)
        except Exception:
            logger.warning("Could not refresh all cited-source alerts; pre-pass alerts retained")
    analysis = _with_coverage(analysis, unchecked, risks, skipped)
    if analysis is None:
        return None, risks
    from app.agents.labor_completeness import assess_mandatory_fields, is_labor_contract, required_content_table

    timeline = legal_timeline(analysis.execution_date, analysis.start_date, analysis.end_date)
    update: dict = {"legal_as_of": timeline, **alert_update}
    if is_labor_contract(analysis, contract_text):
        update["required_content"] = required_content_table(assess_mandatory_fields(
            contract_text, analysis, as_of_date=timeline.get("ngay_doi_chieu"),
        ))
    return analysis.model_copy(update=update), stamp_legal_basis(risks, timeline)


def _as_of_date(analysis: ContractAnalysis | None) -> str | None:
    """Date the law is judged against: signing date, else start date."""
    eff = (analysis.execution_date or analysis.start_date) if analysis is not None else None
    if not eff:
        return None
    parsed = parse_vn_date(eff)
    return parsed.isoformat() if parsed else str(eff)


def _require_clauses(analysis: ContractAnalysis | None, contract_id: str) -> ContractAnalysis:
    if analysis is None or not analysis.clauses:
        raise AnalysisFailedError(f"no clauses could be extracted: contract_id={contract_id}")
    return analysis


def _governing_docs(basis: list[str], analysis: ContractAnalysis | None, text: str) -> list[dict]:
    """legal_documents rows the contract rests on: its «Căn cứ» laws + today's Labor Code for an HĐLĐ."""
    from app.agents.labor_code_resolver import resolve_labor_code_document
    from app.agents.labor_completeness import is_labor_contract
    from app.agents.preamble_citations import _lookup_doc, parse_can_cu_citations

    cites = parse_can_cu_citations(text)
    rows = [
        _lookup_doc(n, cite=cite)
        for n in basis
        for cite in ([c for c in cites if c.doc_num == n] or [None])
    ]
    if is_labor_contract(analysis, text):
        rows.append(resolve_labor_code_document(date.today()))
    return [r for r in rows if r]


@diagnostic_step('analysis.deterministic')
def _deterministic_node(state: AnalysisState) -> dict:
    """Supplement the full clause review with fixed rules, completeness and preamble."""
    from app.agents.labor_completeness import check_labor_completeness
    from app.agents.labor_red_flags import check_labor_red_flags
    from app.agents.preamble_citations import review_preamble

    analysis = state.get("analysis")
    text = state.get("contract_text") or ""
    if analysis is None and not text:
        return {"skip_llm_clauses": []}
    as_of = _as_of_date(analysis)
    cid = state.get("contract_id")
    # The «Căn cứ» header is verified first: its result frames every clause check that follows.
    risks, basis = review_preamble(text, as_of_date=as_of)
    risks.extend(
        check_labor_red_flags(text, analysis, as_of_date=as_of, contract_id=cid)
    )
    risks.extend(check_labor_completeness(text, analysis, as_of_date=as_of))
    end = parse_vn_date(analysis.end_date) if analysis is not None else None
    risks.extend(
        check_upcoming_changes(_governing_docs(basis, analysis, text), until=end, since=parse_vn_date(as_of))
    )
    # A rule hit covers one issue, never every obligation in its clause.
    skip = []
    logger.info(
        "Deterministic pre-pass: contract_id=%s risks=%s skip_llm_clauses=%s",
        state.get("contract_id"),
        len(risks),
        skip,
    )
    return {"risks": risks, "skip_llm_clauses": skip, "declared_basis": basis}


@diagnostic_step('analysis.aggregate')
def _aggregate_node(state: AnalysisState) -> dict:
    """No-op placeholder after judges — deterministic work already ran pre-fan-out."""
    diagnostic_event('analysis_coverage', status='warning' if state.get('unchecked') else 'ok',
                     error_code='analysis_incomplete' if state.get('unchecked') else None,
                     unchecked_count=len(state.get('unchecked') or []), risks=len(state.get('risks') or []))
    return {}


async def _review_node(state: AnalysisState) -> dict:
    """Human-in-the-loop gate: pauses after aggregation so a person can inspect /
    edit the flagged risks before they are persisted. No-op unless review_mode."""
    if not state.get("review_mode"):
        return {}
    analysis = state.get("analysis")
    draft, draft_risks = _finalize(
        analysis,
        state.get("unchecked") or [],
        state.get("risks", []),
        state.get("contract_text") or "",
        state.get("skip_llm_clauses"),
        state.get("rule_rejected"),
    )
    payload = {
        "contract_id": state["contract_id"],
        "draft_analysis": draft.model_dump() if draft is not None else None,
        "draft_risks": [r.model_dump() if hasattr(r, "model_dump") else r for r in draft_risks],
    }
    decision = interrupt(payload)
    edits = decision.get("edits")
    return {
        "_approved": bool(decision.get("approved", False)),
        # Only a non-empty list replaces the AI draft; None keeps it untouched.
        "_edited_risks": edits if isinstance(edits, list) and edits else None,
    }


# ---------------------------------------------------------------------------
# Phase D — supervisor + subgraphs.
#
# The analysis pipeline is split into three reusable subgraphs (extract /
# evaluate / review), orchestrated by a single `supervisor` node that decides,
# from the current state, which subgraph to run next:
#
#   START -> supervisor -> extract  (retry on transient failure while budget left)
#   extract -> supervisor -> evaluate  (per-clause fan-out via Send)
#   evaluate -> supervisor -> review   (HITL gate, only when review_mode=True)
#   review -> END
#
# Each subgraph is compiled standalone (no checkpointer) and, when nested under
# the supervisor graph, inherits the parent's checkpointer. LangGraph nests
# compiled graphs as nodes: the parent state must expose every input AND output
# channel of each subgraph (AnalysisState is the union), which is why `_plan`
# and `_extract_started` live there too.
# ---------------------------------------------------------------------------

@diagnostic_step('analysis.supervisor')
def _supervisor_node(state: AnalysisState) -> dict:
    """Central router: picks the next subgraph from the current state."""
    if not state.get("_extract_started"):
        return {"_plan": "extract", "_extract_started": True}
    # Extract failed transiently and we still have retry budget -> retry.
    if state.get("_extract_failed") and state.get("attempts", 0) <= _MAX_EXTRACT_RETRIES:
        return {"_plan": "extract"}
    analysis = state.get("analysis")
    clauses = (analysis.clauses if analysis is not None else []) or []
    # Clauses to judge that have not been evaluated yet -> fan out once.
    if clauses and not state.get("_evaluated"):
        logger.info(f"Judge fan-out: contract_id={state['contract_id']} clause_count={len(clauses)} max_concurrency={_MAX_CONCURRENT_CLAUSE_CHECKS}")
        return {"_plan": "evaluate", "_evaluated": True}
    if not clauses:
        logger.info(f"No clauses to judge: contract_id={state['contract_id']}")
    # Everything evaluated (or nothing to judge): pause for review if requested.
    if state.get("review_mode"):
        return {"_plan": "review"}
    return {"_plan": "end"}


def _build_extract_subgraph():
    """Subgraph: clause extraction with graceful failure (retry is supervised)."""
    g = StateGraph(AnalysisState, output_schema=_ExtractOutput)
    g.add_node("extract", _extract_node)
    g.add_edge(START, "extract")
    g.add_edge("extract", END)
    return g.compile()


def _build_evaluate_subgraph():
    """Subgraph: deterministic evidence first, then a full LLM review of every Điều."""

    def _fan_out(state: AnalysisState):
        from app.agents.labor_completeness import extract_job_context

        clauses = (state.get("analysis").clauses if state.get("analysis") is not None else []) or []
        contract_type = state.get("analysis").contract_type if state.get("analysis") is not None else None
        analysis = state.get("analysis")
        as_of = _as_of_date(analysis)
        job_ctx = extract_job_context(state.get("contract_text") or "", analysis)
        skip = set()
        to_judge = clauses
        hints = _rule_hints(state.get("risks") or []) if get_settings().red_flag_llm_verify else {}
        logger.info(
            "LLM judge fan-out: contract_id=%s total_clauses=%s skip=%s to_judge=%s",
            state["contract_id"],
            len(clauses),
            sorted(skip),
            [c.clause_number for c in to_judge],
        )
        if not to_judge:
            # Empty Send list can stall the graph — jump straight to aggregate.
            return [Send("aggregate", state)]
        return [
            Send(
                "judge_clause",
                {
                    "clause": c,
                    "contract_id": state["contract_id"],
                    "provider": state["provider"],
                    "contract_type": contract_type,
                    "as_of_date": as_of,
                    "job_context": job_ctx,
                    "rule_hint": hints.get(str(c.clause_number)),
                    "declared_basis": state.get("declared_basis"),
                },
            )
            for c in to_judge
        ]

    g = StateGraph(AnalysisState, output_schema=_EvaluateOutput)
    g.add_node("deterministic", _deterministic_node)
    g.add_node("judge_clause", _judge_clause_node)
    g.add_node("aggregate", _aggregate_node)
    g.add_edge(START, "deterministic")
    g.add_conditional_edges("deterministic", _fan_out, ["judge_clause", "aggregate"])
    g.add_edge("judge_clause", "aggregate")
    g.add_edge("aggregate", END)
    return g.compile()


def _build_review_subgraph():
    """Subgraph: human-in-the-loop gate (interrupt + resume)."""
    g = StateGraph(AnalysisState, output_schema=_ReviewOutput)
    g.add_node("review", _review_node)
    g.add_edge(START, "review")
    g.add_edge("review", END)
    return g.compile()


_extract_subgraph = _build_extract_subgraph()
_evaluate_subgraph = _build_evaluate_subgraph()
_review_subgraph = _build_review_subgraph()


def _route_by_plan(state: AnalysisState) -> str:
    return state.get("_plan", "end")


_supervisor_graph = StateGraph(AnalysisState)
_supervisor_graph.add_node("supervisor", _supervisor_node)
_supervisor_graph.add_node("extract", _extract_subgraph)
_supervisor_graph.add_node("evaluate", _evaluate_subgraph)
_supervisor_graph.add_node("review", _review_subgraph)
_supervisor_graph.add_edge(START, "supervisor")
_supervisor_graph.add_conditional_edges(
    "supervisor", _route_by_plan,
    {"extract": "extract", "evaluate": "evaluate", "review": "review", "end": END},
)
_supervisor_graph.add_edge("extract", "supervisor")
_supervisor_graph.add_edge("evaluate", "supervisor")
_supervisor_graph.add_edge("review", END)

_compiled_graph = _supervisor_graph.compile()
_review_graph = None


def _get_review_graph():
    """Compiled WITH a checkpointer so interrupt()/resume work. Deferred because the
    checkpointer's connection pool opens during app startup, not at import time."""
    global _review_graph
    if _review_graph is None:
        from app.agents.checkpointer import get_checkpointer

        _review_graph = _supervisor_graph.compile(checkpointer=get_checkpointer())
    return _review_graph


def _analysis_input(contract_text: str, contract_id: str, provider: str, review_mode: bool = False) -> dict:
    return {
        "contract_text": contract_text,
        "contract_id": contract_id,
        "version_id": selected_revision(contract_id),
        "provider": provider,
        "risks": [],
        "unchecked": [],
        "attempts": 0,
        "_extract_failed": False,
        "review_mode": review_mode,
        "_approved": False,
        "_edited_risks": None,
        "_plan": "extract",
        "_extract_started": False,
        "_evaluated": False,
        "skip_llm_clauses": [],
        "rule_rejected": [],
    }


def _run_config(thread_id: str | None = None) -> dict:
    config = {
        "max_concurrency": _MAX_CONCURRENT_CLAUSE_CHECKS,
        # Fan-out of judge_clause + retry loops easily exceeds the default 25.
        "recursion_limit": 300,
    }
    if thread_id:
        config["configurable"] = {"thread_id": thread_id}
    return config


async def run_analysis_workflow(contract_text: str, contract_id: str, provider: str = DEFAULT_PROVIDER) -> tuple[ContractAnalysis, list[RiskItem]]:
    with diagnostic_stage('analysis.request', contract_id=contract_id, provider=provider):
        logger.info(f"Starting analysis workflow for contract: {contract_id} (provider={provider})")

        result = await _compiled_graph.ainvoke(
            _analysis_input(contract_text, contract_id, provider),
            config=_run_config(),
        )

        analysis, risks = _finalize(
            _require_clauses(result.get("analysis"), contract_id),
            result.get("unchecked") or [],
            result["risks"],
            result.get("contract_text") or contract_text,
            result.get("skip_llm_clauses"),
            result.get("rule_rejected"),
        )
        logger.info(
            f"Analysis workflow completed for contract: {contract_id} "
            f"({len(risks)} risk item(s) across {len(analysis.clauses)} clause(s), "
            f"{analysis.coverage['chua_kiem']} unchecked)"
        )
        return analysis, risks


async def run_analysis_workflow_review(
    contract_text: str,
    contract_id: str,
    provider: str = DEFAULT_PROVIDER,
) -> dict:
    """Run analysis in review mode: pauses at the review gate and returns the draft
    (analysis + risks) plus a review_id used to resume. Nothing is persisted yet."""
    with diagnostic_stage('analysis.request.review', contract_id=contract_id, provider=provider):
        review_id = str(uuid.uuid4())
        thread_id = f"analysis:{review_id}"
        graph = _get_review_graph()
        result = await graph.ainvoke(
            _analysis_input(contract_text, contract_id, provider, review_mode=True),
            config=_run_config(thread_id),
        )
        interrupts = result.get("__interrupt__")
        if not interrupts:
            raise RuntimeError(f"analysis did not pause for review: contract_id={contract_id}")
        payload = interrupts[0].value
        if not (payload.get("draft_analysis") or {}).get("clauses"):
            raise AnalysisFailedError(f"no clauses could be extracted: contract_id={contract_id}")
        logger.info(f"Analysis paused for review: contract_id={contract_id} review_id={review_id} risks={len(payload.get('draft_risks', []))}")
        return {
            "review_id": review_id,
            "contract_id": contract_id,
            "draft_analysis": payload.get("draft_analysis"),
            "draft_risks": payload.get("draft_risks"),
        }


async def resume_analysis_review(
    contract_id: str,
    review_id: str,
    approved: bool,
    edits: list[dict] | None = None,
) -> dict:
    """Resume a paused analysis. `approved=False` marks it rejected; `edits` may carry
    a human-corrected risk list that replaces the AI draft."""
    with diagnostic_stage('analysis.request.resume', contract_id=contract_id, review_id=review_id):
        config = _run_config(f"analysis:{review_id}")
        graph = _get_review_graph()
        # Unknown, already-finished or foreign review ids all look the same to the caller.
        state = await graph.aget_state(config)
        if not state.next or state.values.get("contract_id") != contract_id:
            raise NotFoundError(f"No pending review found: {review_id}")
        with revision_scope(contract_id, state.values.get("version_id")):
            result = await graph.ainvoke(
                Command(resume={"approved": approved, "edits": edits or []}),
                config=config,
            )
            analysis, risks = _finalize(
                _require_clauses(result.get("analysis"), contract_id),
                result.get("unchecked") or [],
                result["risks"],
                result.get("contract_text") or "",
                result.get("skip_llm_clauses"),
                result.get("rule_rejected"),
            )
        if result.get("_edited_risks") is not None:
            risks = [RiskItem(**r) for r in result["_edited_risks"]]
        analysis.version_id = state.values.get("version_id")
        approved_flag = bool(result.get("_approved"))
        logger.info(f"Analysis review resumed: contract_id={contract_id} review_id={review_id} approved={approved_flag} risks={len(risks)}")
        return {
            "contract_id": contract_id,
            "analysis": analysis,
            "risks": risks,
            "approved": approved_flag,
        }
