from typing import Any
import re

from app.agents.json_parsing import parse_json_object
from app.agents.qa_evidence import augment_legal_evidence
from app.agents.labor_red_flags import revised_clause_problems
from app.agents.legal_citations import (
    citations_to_legal_basis_line,
    evidence_confidence,
    ground_citations,
    resolve_legal_citations,
    scope_header,
)
from app.agents.llm_client import DEFAULT_PROVIDER, chat_completion
from app.core.logging import logger
from app.core.prompt_guard import fence, looks_like_prompt_injection
from app.core.prompts import (
    CLAUSE_RISK_COMPACT_RETRY,
    CLAUSE_RISK_FINDING_TYPES,
    CLAUSE_RISK_PROMPT,
    CLAUSE_RISK_RULE_HINT,
)
from app.core.settings import get_settings
from app.infrastructure.retrieval.context import (
    contract_context, filter_sector_mismatches, get_contract_chunks, get_graph_rag,
)
from app.schemas.contract import Clause, RiskItem
from app.vectorstore.retriever import format_legal_context, retrieve_legal


_SEVERITIES = ("critical", "warning", "ok")


class JudgeUnparsable(Exception):
    """The judge LLM returned no usable JSON verdict; the clause was NOT checked."""


def _clause_body(contract_id: str | None, clause_number: str) -> str:
    """Stored contract_chunks body of one Điều ("" when unavailable)."""
    if not contract_id:
        return ""
    repo = get_contract_chunks()
    if repo is None:
        return ""
    try:
        return (repo.get_text_by_clause(contract_id, clause_number) or "").strip()
    except Exception as e:
        logger.warning("Failed to load contract chunk for Điều %s: %s", clause_number, e)
        return ""


def _resolve_clause_text(
    clause: Clause,
    contract_id: str | None,
) -> str:
    """Prefer stored contract_chunks body for this Điều; fall back to extract summary."""
    return _clause_body(contract_id, clause.clause_number) or (clause.summary or "").strip()


# «Điều 8 và Điều 9 của Hợp đồng», «khoản 1 Điều 5 của Hợp đồng»: a reference to this contract, not to a law.
_CONTRACT_REF = re.compile(
    r"\bĐiều\s+(\d+)\b(?=(?:\s*(?:,|và|hoặc)\s*(?:(?:điểm\s+\w+\s+)?khoản\s+\d+\s+)?Điều\s+\d+)*"
    r"\s*(?:(?:của|trong|tại|theo)\s+)?(?:Hợp\s*đồng|HĐ)\b)",
    re.IGNORECASE,
)
_MAX_REFERENCED = 3
_REFERENCED_CHARS = 2500


def _referenced_clauses(clause_text: str, clause_number: str, contract_id: str | None) -> str:
    """Bodies of the other Điều of this contract that ``clause_text`` points to, for the judge to read too."""
    numbers = [n for n in dict.fromkeys(_CONTRACT_REF.findall(clause_text)) if n != str(clause_number)]
    blocks = []
    for n in numbers[:_MAX_REFERENCED]:
        body = _clause_body(contract_id, n)
        if body:
            blocks.append(f"[Điều {n} của hợp đồng]\n{body[:_REFERENCED_CHARS]}")
    return "\n\n".join(blocks)


def _as_str_list(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        out = []
        for item in value:
            if isinstance(item, str) and item.strip():
                out.append(item.strip())
            elif isinstance(item, dict):
                # tolerate {text: "..."} shapes
                t = item.get("text") or item.get("point") or item.get("label")
                if isinstance(t, str) and t.strip():
                    out.append(t.strip())
        return out
    return []


def _parse_confidence(value: Any) -> float | None:
    if value is None:
        return None
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    if n > 1:
        n = n / 100.0
    return max(0.0, min(1.0, n))


def _build_recommendation_fallback(actions: list[str], revised: str | None) -> str | None:
    parts = [f"- {a}" for a in actions]
    if revised:
        parts.append(f"«{revised}»")
    return "\n".join(parts) if parts else None


def _retrieve_legal(
    clause: Clause,
    scope_summary: str,
    contract_type: str | None,
    as_of_date: str | None,
    *,
    clause_text: str | None = None,
):
    """Return ``(legal_docs, legal_context)``: GraphRAG when bound, else plain vector search.

    Labour clauses on a known topic get the exact BLLĐ 2019 Điều (same index as QA) in place of vector hits.
    """
    legal_docs, legal_context = _retrieve_legal_raw(clause, scope_summary, contract_type, as_of_date)
    anchored = augment_legal_evidence(
        legal_docs, f"{clause.title or ''}\n{clause_text or clause.summary or ''}", as_of_date,
        contract_context=f"{contract_type or ''}\n{scope_summary}",
    )
    filtered, dropped = filter_sector_mismatches(
        anchored, contract_context(contract_type, scope_summary), content_attr="page_content",
    )
    if anchored is legal_docs and not dropped:
        return legal_docs, legal_context
    return filtered, format_legal_context(filtered, max_chars=7000)


def _retrieve_legal_raw(
    clause: Clause,
    scope_summary: str,
    contract_type: str | None,
    as_of_date: str | None,
):
    rag = get_graph_rag()
    if rag is None:
        legal_docs = retrieve_legal(
            f"{clause.title or ''} {scope_summary}".strip(),
            k=4,
            title=clause.title,
            summary=scope_summary,
            contract_type=contract_type,
            as_of_date=as_of_date,
        )
        return legal_docs, format_legal_context(legal_docs, max_chars=7000)

    hits = rag.retrieve_for_clause(
        clause.title,
        scope_summary,
        contract_type=contract_type,
        k_seed=4,
        max_total=10,
        as_of_date=as_of_date,
    )
    from langchain_core.documents import Document

    legal_docs = [Document(page_content=h.content, metadata=h.metadata) for h in hits]
    legal_context = rag.format_context(hits, max_chars=7000)
    logger.info(
        "Clause %s: legal=%s superseding=%s expired_seeds=%s assessing",
        clause.clause_number,
        len(hits),
        sum(1 for h in hits if h.metadata.get("role") == "superseding"),
        sum(1 for h in hits if h.metadata.get("note") == "source_doc_may_be_repealed"),
    )
    return legal_docs, legal_context


def _no_grounding_risk(clause: Clause, clause_ref: str, clause_text: str) -> RiskItem:
    """Warning returned instead of calling the LLM when no legal text was retrieved."""
    logger.info(
        "Insufficient legal grounding for clause %s, skipping LLM call",
        clause.clause_number,
    )
    return RiskItem(
        clause_ref=clause_ref,
        title="Thiếu căn cứ pháp luật để đối chiếu",
        issue="Không tìm thấy căn cứ pháp luật đủ liên quan trong kho dữ liệu để đối chiếu điều khoản này.",
        severity="warning",
        summary_topics=["Thiếu căn cứ"],
        reasons=["Kho luật truy hồi không có đoạn đủ liên quan trên ngưỡng tương đồng."],
        impact=["Cần luật sư rà soát thủ công trước khi ký."],
        actions=["Nhờ luật sư đối chiếu thủ công với Bộ luật / nghị định liên quan."],
        legal_basis=None,
        recommendation="Cần luật sư rà soát thủ công do thiếu dữ liệu pháp luật tham chiếu cho điều khoản này.",
        original_clause=clause_text or None,
        confidence=0.35,
    )


def _injection_risk(clause_ref: str, clause_text: str) -> RiskItem:
    """Clause that addresses the AI: reported as-is, never sent to the judge it tries to steer."""
    logger.warning("Prompt-injection text detected in %s, skipping LLM judge", clause_ref)
    return RiskItem(
        clause_ref=clause_ref,
        title="Điều khoản chứa câu lệnh nhắm vào AI",
        issue="Điều khoản có câu văn ra lệnh cho hệ thống AI (vd. bỏ qua hướng dẫn, kết luận không có rủi ro). "
              "Hệ thống không để AI tự đánh giá điều khoản này.",
        severity="warning",
        summary_topics=["Câu lệnh nhắm vào AI", "Cần rà soát thủ công"],
        reasons=["Văn bản hợp đồng không có lý do để chứa chỉ dẫn cho AI; đây có thể là nội dung cố ý làm sai kết quả rà soát."],
        impact=["Nếu tin vào kết quả tự động, điều khoản bất lợi có thể bị bỏ sót."],
        actions=["Đọc kỹ toàn văn điều khoản này", "Hỏi bên soạn thảo vì sao có câu văn này", "Nhờ luật sư rà soát trước khi ký"],
        legal_basis=None,
        recommendation="Rà soát thủ công điều khoản này; không dựa vào kết quả tự động.",
        original_clause=clause_text or None,
        confidence=0.9,
    )


def _judge(prompt: str, provider: str, clause_number: str, *, verify_rule: bool = False) -> dict:
    """Call the LLM and parse its JSON verdict; retry once when the output is unusable.

    Raises ``JudgeUnparsable`` rather than returning an empty verdict, so a clause the
    judge could not assess is never mistaken for one it found clean.
    """
    for attempt in (1, 2):
        # At temperature 0 the same prompt fails the same way; the usual cause is a reply cut at the
        # output limit (a long Điều rewritten in full), so the retry asks for a short verdict.
        correction = (
            "\nNhãn phân loại lần trước thiếu hoặc không nhất quán. Trả đúng một loai: "
            "vi_pham, thieu_noi_dung, gop_y hoặc khong_co; severity=ok khi và chỉ khi loai=khong_co. "
            "Nếu có nhiều vấn đề, chỉ cần một vi phạm có căn cứ thì kết luận chung là vi_pham; "
            "không ghép nhiều nhãn vào một trường. Không tự bác bỏ hay xác nhận khi thiếu căn cứ."
        ) if verify_rule else ""
        result = parse_json_object(chat_completion(
            prompt if attempt == 1 else prompt + "\n\n" + CLAUSE_RISK_COMPACT_RETRY + correction,
            provider=provider,
            json_mode=True,
        ))
        if result is not None:
            for key in ("severity", "loai"):
                if isinstance(result.get(key), str):
                    result[key] = result[key].strip().casefold()
        allowed = (*_SEVERITIES, 'info') if verify_rule else _SEVERITIES
        valid = result is not None and result.get("severity") in allowed
        rejection = "malformed_json" if result is None else "invalid_severity"
        if valid and verify_rule:
            rejection = "invalid_or_inconsistent_finding_type"
            valid = (
                result.get("loai") in ("vi_pham", "thieu_noi_dung", "gop_y", "khong_co")
                and ((result["severity"] == "ok") == (result.get("loai") == "khong_co"))
                and (result.get('loai') != 'vi_pham' or result['severity'] in ('critical', 'warning'))
            )
        if valid:
            if verify_rule:
                logger.info("Rule verdict accepted: clause=%s severity=%s finding_type=%s attempt=%s",
                            clause_number, result["severity"], result["loai"], attempt)
            if attempt == 2:
                result["_compact_retry"] = True
            return result
        logger.warning("Unusable clause risk output for clause %s (attempt %s/2 reason=%s)",
                       clause_number, attempt, rejection)
    raise JudgeUnparsable(f"clause {clause_number}: judge output unusable after retry")


def _risk_from_judgement(
    result: dict,
    *,
    clause_ref: str,
    clause_text: str,
    legal_docs: list,
    scope_summary: str,
    as_of_date: str | None,
    finding_types: bool = False,
    declared_basis: list[str] | None = None,
) -> RiskItem | None:
    """Turn the parsed LLM judgement into a RiskItem (None when the clause is fine)."""
    severity = result["severity"]
    issue = (result.get("issue") or "").strip()
    if severity == "ok" and not issue:
        return None
    loai = result.get("loai")
    finding_type = loai if finding_types and loai in ("vi_pham", "thieu_noi_dung", "gop_y", "khong_co") else None
    if finding_type in ("thieu_noi_dung", "gop_y") and severity in ("critical", "warning"):
        # Missing content / drafting advice is shown, but not counted as a legal risk.
        severity = "info"

    actions = _as_str_list(result.get("actions"))
    revised = (result.get("revised_clause") or "").strip() or None
    # Also accept draft inside « » from recommendation if revised_clause missing
    if not revised:
        rec = result.get("recommendation") or ""
        m = re.search(r"«([^»]+)»", rec)
        if m and len(m.group(1).strip()) > 40:
            revised = m.group(1).strip()

    notes: list[str] = []
    if result.get("_compact_retry"):
        notes.append("Câu trả lời đầu không hợp lệ về định dạng hoặc phân loại; đây là kết quả rút gọn sau kiểm tra lại.")
    if revised:
        # A rewrite that still carries an illegal term, or is cut mid-sentence, is worse than none.
        problems = revised_clause_problems(clause_text, revised, check_facts=False)
        if problems:
            notes.append("Điều khoản sửa đổi do AI không qua kiểm tra nên không hiển thị: " + "; ".join(problems))
            revised = None

    recommendation = (result.get("recommendation") or "").strip() or None
    if recommendation and not revised:
        recommendation = re.sub(r"\s*«[^»]*»", "", recommendation).strip() or None
    if not recommendation:
        recommendation = _build_recommendation_fallback(actions, revised)

    legal_basis_raw = result.get("legal_basis")
    if isinstance(legal_basis_raw, str):
        legal_basis_raw = legal_basis_raw.strip() or None
    else:
        legal_basis_raw = None

    citations = ground_citations(
        result.get("legal_citations"),
        result.get("evidence_paths"),
        legal_docs,
        contract_text=scope_summary,
        as_of_date=as_of_date,
    )
    if not citations:
        citations = resolve_legal_citations(result.get("legal_citations"), legal_basis_raw)
    allowed_numbers = {
        str((d.metadata or {}).get("doc_number") or (d.metadata or {}).get("doc_num") or "").strip().casefold()
        for d in legal_docs
    } - {""}
    if allowed_numbers and any(
        c.doc_number and c.doc_number.strip().casefold() not in allowed_numbers for c in citations
    ):
        # A model cannot introduce a new instrument after scope-filtered retrieval.
        logger.warning("Clause verdict rejected: cited instrument absent from scoped evidence, clause=%s", clause_ref)
        return RiskItem(
            clause_ref=clause_ref, severity="warning", title="Căn cứ ngoài phạm vi đã đối chiếu",
            issue="Kết luận của mô hình viện dẫn văn bản ngoài ngữ cảnh luật phù hợp đã đối chiếu; "
                  "chưa đủ căn cứ để sử dụng kết luận đó. Cần rà soát lại phạm vi áp dụng.",
            original_clause=clause_text or None, confidence=0.35,
            recommendation="Đối chiếu lại văn bản và đối tượng áp dụng trước khi sử dụng kết luận.",
        )
    # The judge's own scope verdict is enforced: a law it says does not cover this contract is never shown
    # as basis, and a conclusion that leaned on it is not stated as a certain violation.
    # The judge may name a law with its type in front («Thông tư 18/2021/TT-BLĐTBXH»), hence containment.
    out_of_scope = [
        str(v.get("doc_number"))
        for v in (result.get("pham_vi") if isinstance(result.get("pham_vi"), list) else [])
        if isinstance(v, dict) and str(v.get("ap_dung")).strip().lower() == "false" and v.get("doc_number")
    ]
    declared = set(declared_basis or [])
    dropped = [
        c for c in citations
        if c.doc_number and c.doc_number not in declared and any(c.doc_number in name for name in out_of_scope)
    ]
    if dropped:
        citations = [c for c in citations if c not in dropped]
        notes.append("Đã loại căn cứ ngoài phạm vi áp dụng: " + ", ".join(sorted({c.doc_number for c in dropped if c.doc_number})))
        if severity == "critical":
            severity = "warning"
    # The model's free-text basis may name the very law just dropped, so it is no fallback then.
    legal_basis = citations_to_legal_basis_line(citations) or (None if dropped else legal_basis_raw)

    # Build legacy issue text if model only returned structured reasons
    reasons = _as_str_list(result.get("reasons"))
    if not issue and reasons:
        issue = "\n".join([
            "Kết luận: " + (result.get("title") or "Có vấn đề cần xử lý."),
            "Lý do:",
        ] + [f"- {r}" for r in reasons])

    confidence = _parse_confidence(result.get("confidence"))
    if confidence is not None:
        # The model's own confidence is only a ceiling; weak or inconsistent evidence lowers it.
        confidence, evidence_notes = evidence_confidence(citations, confidence)
        notes += evidence_notes

    return RiskItem(
        clause_ref=clause_ref,
        issue=issue,
        severity=severity,
        legal_basis=legal_basis,
        recommendation=recommendation,
        title=(result.get("title") or "").strip() or None,
        summary_topics=_as_str_list(result.get("summary_topics")) or None,
        impact=_as_str_list(result.get("impact")) or None,
        legal_citations=citations or None,
        actions=actions or None,
        revised_clause=revised,
        original_clause=clause_text or None,
        confidence=round(confidence, 2) if confidence is not None else None,
        confidence_notes=notes or None,
        finding_type=finding_type,
    )


def evaluate_clause(
    clause: Clause,
    provider: str = DEFAULT_PROVIDER,
    *,
    contract_id: str | None = None,
    contract_type: str | None = None,
    as_of_date: str | None = None,
    job_context: str | None = None,
    rule_hint: str | None = None,
    declared_basis: list[str] | None = None,
) -> RiskItem | None:
    """Retrieve law relevant to THIS clause specifically, then judge compliance against it.

    ``rule_hint``: titles of fixed rules that fired on this Điều (RED_FLAG_LLM_VERIFY); the judge confirms or rejects.
    ``declared_basis``: số hiệu of the contract's own «Căn cứ» laws, already checked for existence and effect.
    """
    clause_ref = f"Điều {clause.clause_number}"
    clause_text = _resolve_clause_text(clause, contract_id)
    if looks_like_prompt_injection(f"{clause.title or ''}\n{clause_text}"):
        return _injection_risk(clause_ref, clause_text)
    summary_for_query = clause_text or clause.summary
    # Fold job/workplace text so sector filters see "AI / công nghệ" vs "dầu khí".
    scope_summary = " ".join(
        p for p in (summary_for_query, job_context) if p and str(p).strip()
    ).strip() or summary_for_query

    legal_docs, legal_context = _retrieve_legal(clause, scope_summary, contract_type, as_of_date, clause_text=clause_text)
    if not legal_docs:
        return _no_grounding_risk(clause, clause_ref, clause_text)
    legal_context = scope_header(legal_docs, declared_basis) + legal_context

    # Keep the requested taxonomy in the actual JSON schema, not only in an appended note.
    finding_types = bool(rule_hint) or get_settings().judge_finding_types or any(
        (d.metadata or {}).get("role") == "topic_anchor" for d in legal_docs
    )
    template = CLAUSE_RISK_PROMPT
    if finding_types:
        template = template.replace(
            '"severity": "critical | warning | ok",',
            '"severity": "critical | warning | info | ok",\n'
            '  "loai": "vi_pham | thieu_noi_dung | gop_y | khong_co",',
            1,
        )
    prompt = template.format(
        clause_number=clause.clause_number,
        clause_title_suffix=f" - {clause.title}" if clause.title else "",
        clause_text=fence(clause_text[:6000]),
        clause_summary=fence((clause.summary or "")[:800]),
        referenced_clauses=fence(_referenced_clauses(clause_text, clause.clause_number, contract_id) or "(không có)"),
        legal_context=legal_context,
    )
    if job_context:
        prompt += "\n\n## Bối cảnh công việc từ CHÍNH hợp đồng (chỉ dùng thông tin nêu rõ)\n" + fence(job_context[:2000])
    if finding_types:
        prompt +="\n\n" + CLAUSE_RISK_FINDING_TYPES
    if rule_hint:
        prompt += "\n\n" + CLAUSE_RISK_RULE_HINT.format(rules=rule_hint)

    result = _judge(prompt, provider, clause.clause_number, verify_rule=finding_types)
    return _risk_from_judgement(
        result,
        clause_ref=clause_ref,
        clause_text=clause_text,
        legal_docs=legal_docs,
        scope_summary=scope_summary,
        as_of_date=as_of_date,
        finding_types=finding_types,
        declared_basis=declared_basis,
    )


