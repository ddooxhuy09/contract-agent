"""Shareable report for one analysed contract: findings plus the AI usage behind them."""

import re
import unicodedata
from datetime import UTC, datetime
from uuid import UUID

from app.domain.errors import NotFoundError
from app.domain.ports.repositories import ContractRepository

REPORT_VERSION = 1
# Same value as app.agents.effectivity.UPCOMING_CHANGES_REF (kept apart: this layer never imports agents).
UPCOMING_CHANGES_REF = "Văn bản pháp luật áp dụng"
_SEVERITY_LABEL = {"critical": "Nghiêm trọng", "warning": "Cần chú ý", "info": "Góp ý", "ok": "Ổn"}
DISCLAIMER = (
    "Kết quả phân tích và khuyến nghị của AI chỉ mang tính tham khảo, không phải tư vấn pháp lý "
    "chính thức. Vui lòng kiểm tra quy định pháp luật hiện hành và tham khảo ý kiến chuyên gia "
    "trước khi đưa ra quyết định."
)


def _analysed(contracts: ContractRepository, contract_id: str, user_id: UUID):
    contract = contracts.get_owned(contract_id, user_id)
    if contract is None:
        raise NotFoundError(f"No documents found for contract: {contract_id}")
    if not contract.analysis:
        raise NotFoundError("Hợp đồng này chưa được phân tích.")
    return contract


def revise_contract_text(full_text: str, risks: list[dict]) -> tuple[str, list[dict]]:
    """Swap each finding's original Điều for its suggested rewrite; also return rewrites whose original was not found."""
    text, unplaced = unicodedata.normalize("NFC", full_text), []
    for risk in risks:
        original = unicodedata.normalize("NFC", (risk.get("original_clause") or "").strip())
        revised = unicodedata.normalize("NFC", (risk.get("revised_clause") or "").strip())
        if not original or not revised:
            continue
        # Line breaks and spacing differ between the parsed text and the stored excerpt.
        pattern = r"\s+".join(map(re.escape, original.split()))
        text, found = re.subn(pattern, lambda _, r=revised: r, text, count=1)
        if not found:
            unplaced.append(risk)
    return text, unplaced


class BuildRevisedContract:
    """The contract text with every suggested rewrite applied, ready to export."""

    def __init__(self, contracts: ContractRepository):
        self._contracts = contracts

    def execute(self, contract_id: str, user_id: UUID) -> dict:
        contract = _analysed(self._contracts, contract_id, user_id)
        risks = [r for r in contract.risks or [] if r.get("revised_clause")]
        if not contract.full_text or not risks:
            raise NotFoundError("Hợp đồng này không có điều khoản nào được đề xuất sửa.")
        text, unplaced = revise_contract_text(contract.full_text, risks)
        if unplaced:  # never drop a fix silently: list it where the reader will see it
            text += "\n\nPHỤ LỤC: ĐIỀU KHOẢN SỬA ĐỔI CHƯA GHÉP ĐƯỢC VÀO VĂN BẢN\n" + "\n\n".join(
                r["revised_clause"].strip() for r in unplaced
            )
        return {"filename": contract.filename, "text": text}


class BuildContractReport:
    def __init__(self, contracts: ContractRepository):
        self._contracts = contracts

    def execute(self, contract_id: str, user_id: UUID) -> dict:
        contract = _analysed(self._contracts, contract_id, user_id)
        analysis = dict(contract.analysis)
        usage = analysis.pop("usage", None)  # reported on its own, not as a contract field
        risks = list(contract.risks or [])
        coverage = analysis.get("coverage") or {}
        by_severity = {s: sum(1 for r in risks if r.get("severity") == s) for s in _SEVERITY_LABEL}
        return {
            "report_version": REPORT_VERSION,
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "contract": {
                "contract_id": contract.contract_id,
                "filename": contract.filename,
                "file_type": contract.file_type,
                "uploaded_at": contract.created_at.isoformat() if contract.created_at else None,
            },
            "summary": {
                "clause_count": len(analysis.get("clauses") or []),
                "clauses_checked": coverage.get("da_kiem"),
                "clauses_unchecked": coverage.get("chua_kiem", 0),
                "findings_by_severity": by_severity,
            },
            "analysis": analysis,
            "risks": risks,
            "usage": usage,  # None for analyses saved before usage tracking existed
            "disclaimer": DISCLAIMER,
        }


def _bullets(items: list | None) -> list[str]:
    return [f"  - {item}" for item in items or [] if str(item).strip()]


def _risk_lines(risk: dict) -> list[str]:
    title = risk.get("title") or risk.get("issue") or ""
    lines = [f"### {risk.get('clause_ref', 'Điều khoản')} — {title}", ""]
    if risk.get("title") and risk.get("issue"):
        lines += [risk["issue"], ""]
    for label, key in (("Lý do", "reasons"), ("Tác động", "impact"), ("Cần làm", "actions")):
        if risk.get(key):
            lines += [f"- **{label}:**", *_bullets(risk[key])]
    if risk.get("legal_basis"):
        lines.append(f"- **Căn cứ pháp luật:** {risk['legal_basis']}")
    for cite in risk.get("legal_citations") or []:
        where = " · ".join(p for p in (cite.get("doc_number"), cite.get("location"), cite.get("status")) if p)
        lines.append(f"  - {cite.get('title', '')}" + (f" ({where})" if where else ""))
    if risk.get("confidence") is not None:
        lines.append(f"- **Độ tin cậy:** {risk['confidence']:.2f}")
        lines += _bullets(risk.get("confidence_notes"))
    for finding in risk.get("findings") or []:
        lines.append(f"- **Vi phạm riêng — {finding.get('title', '')}** (tin cậy {finding.get('confidence', '?')})")
        if finding.get("violated_text"):
            lines.append(f"  - Trích HĐ: «{finding['violated_text']}»")
        for cite in finding.get("legal_citations") or []:
            lines.append(f"  - {cite.get('title', '')}" + (f" — {cite['location']}" if cite.get("location") else ""))
    if risk.get("recommendation"):
        lines.append(f"- **Khuyến nghị:** {risk['recommendation']}")
    if risk.get("revised_clause"):
        lines += ["- **Đề xuất sửa:**", "", f"  > {risk['revised_clause']}"]
    return [*lines, ""]


_STATUS_LABEL = {"co": "Đã có", "chua_day_du": "Chưa đầy đủ", "thieu": "Thiếu", "khong_ap_dung": "Không áp dụng"}


def _scope_lines(analysis: dict) -> list[str]:
    """Which date the law was checked at, what the coverage figure means, and the Điều 21 checklist."""
    lines: list[str] = []
    timeline = analysis.get("legal_as_of") or {}
    if timeline:
        lines += ["## Cơ sở đối chiếu pháp luật", "", f"- {timeline.get('ghi_chu', '')}"]
        if timeline.get("thay_doi_sau_ky"):
            lines.append(f"- {timeline['thay_doi_sau_ky']}")
        lines.append("")
    coverage = analysis.get("coverage") or {}
    found = coverage.get("phat_hien")
    if found:
        lines += [
            "## Phạm vi và độ tin cậy của phân tích",
            "",
            f"- {coverage.get('pham_vi', '')}",
            f"- Rủi ro phát hiện: {found['so_rui_ro']} (tại {found['so_dieu_co_rui_ro']} Điều); "
            f"độ tin cậy trung bình: {found['do_tin_cay_trung_binh']}; rủi ro tin cậy thấp (<0.7): {found['so_rui_ro_do_tin_cay_thap']}",
            f"- {found['luu_y']}",
            "",
        ]
    if analysis.get("required_content"):
        lines += ["## Nội dung bắt buộc (Điều 21 BLLĐ)", "", "| Nội dung | Căn cứ | Trạng thái | Còn thiếu |", "|---|---|---|---|"]
        for item in analysis["required_content"]:
            missing = "; ".join(item.get("con_thieu") or []) or "—"
            lines.append(
                f"| {item['noi_dung']} | {item['can_cu']} | {_STATUS_LABEL.get(item['trang_thai'], item['trang_thai'])} | {missing} |"
            )
        lines.append("")
    return lines


def render_markdown(report: dict) -> str:
    contract, summary, usage = report["contract"], report["summary"], report.get("usage")
    sev = summary["findings_by_severity"]
    lines = [
        f"# Báo cáo rà soát hợp đồng: {contract['filename']}",
        "",
        f"- Mã hợp đồng: `{contract['contract_id']}`",
        f"- Tải lên: {contract['uploaded_at'] or 'không rõ'}",
        f"- Xuất báo cáo: {report['generated_at']}",
        "",
        "## Tóm tắt",
        "",
        f"- Số điều khoản: {summary['clause_count']}"
        + (f" (đã kiểm {summary['clauses_checked']}, chưa kiểm {summary['clauses_unchecked']})"
           if summary["clauses_checked"] is not None else ""),
        f"- {_SEVERITY_LABEL['critical']}: {sev['critical']} · {_SEVERITY_LABEL['warning']}: {sev['warning']}",
        "",
    ]
    lines += _scope_lines(report.get("analysis") or {})
    lines += [
        "## Mức sử dụng AI",
        "",
    ]
    if usage:
        lines += [
            "| Chỉ số | Giá trị |",
            "|---|---|",
            f"| Số lượt request | {usage['requests']} (lỗi: {usage['failed_requests']}) |",
            f"| Token đầu vào | {usage['input_tokens']:,} |",
            f"| Token đầu ra | {usage['output_tokens']:,} |",
            f"| Tổng token | {usage['total_tokens']:,} |",
            f"| Thời gian phân tích | {usage['duration_seconds']} giây |",
            "",
        ]
    else:
        lines += ["Không có số liệu (phân tích này được lưu trước khi hệ thống ghi nhận mức sử dụng).", ""]
    for severity in ("critical", "warning"):
        group = [r for r in report["risks"] if r.get("severity") == severity]
        if group:
            lines += [f"## {_SEVERITY_LABEL[severity]} ({len(group)})", ""]
            for risk in group:
                lines += _risk_lines(risk)
    # Scheduled law changes 6-12 months out are "info" (not a defect) but still belong in the report.
    upcoming = [r for r in report["risks"] if r.get("severity") == "info" and r.get("clause_ref") == UPCOMING_CHANGES_REF]
    if upcoming:
        lines += ["## Văn bản pháp luật sắp thay đổi", ""]
        for risk in upcoming:
            lines += _risk_lines(risk)
    lines += ["---", "", f"_{report['disclaimer']}_", ""]
    return "\n".join(lines)
