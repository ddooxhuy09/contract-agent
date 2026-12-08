"""Shareable contract findings; technical metadata stays in the JSON export."""

import re
import unicodedata
from datetime import UTC, datetime
from dataclasses import replace
from uuid import UUID

from app.domain.errors import NotFoundError
from app.domain.ports.repositories import ContractRepository
from app.core.dates import format_display_dates

REPORT_VERSION = 1
# Same value as app.agents.effectivity.UPCOMING_CHANGES_REF (kept apart: this layer never imports agents).
UPCOMING_CHANGES_REF = "Văn bản pháp luật áp dụng"
_SEVERITY_LABEL = {"critical": "Nghiêm trọng", "warning": "Cần chú ý", "info": "Góp ý", "ok": "Ổn"}
DISCLAIMER = (
    "Kết quả phân tích và khuyến nghị của AI chỉ mang tính tham khảo, không phải tư vấn pháp lý "
    "chính thức. Vui lòng kiểm tra quy định pháp luật hiện hành và tham khảo ý kiến chuyên gia "
    "trước khi đưa ra quyết định."
)


def _analysed(contracts: ContractRepository, contract_id: str, user_id: UUID, versions=None, report_id=None):
    contract = contracts.get_owned(contract_id, user_id)
    if contract is None:
        raise NotFoundError(f"No documents found for contract: {contract_id}")
    if report_id:
        snapshot = versions.report(contract_id, report_id)
        contract = replace(contract, full_text=snapshot["full_text"], analysis=snapshot["analysis"], risks=snapshot["risks"])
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

    def __init__(self, contracts: ContractRepository, versions=None):
        self._contracts = contracts
        self._versions = versions

    def execute(self, contract_id: str, user_id: UUID, report_id: str | None = None) -> dict:
        contract = _analysed(self._contracts, contract_id, user_id, self._versions, report_id)
        risks = [r for r in contract.risks or [] if r.get("revised_clause")]
        if not contract.full_text or not risks:
            raise NotFoundError("Hợp đồng này không có điều khoản nào được đề xuất sửa.")
        text, unplaced = revise_contract_text(contract.full_text, risks)
        if unplaced:  # never drop a fix silently: list it where the reader will see it
            text += "\n\nPHỤ LỤC: ĐIỀU KHOẢN SỬA ĐỔI CHƯA GHÉP ĐƯỢC VÀO VĂN BẢN\n" + "\n\n".join(
                r["revised_clause"].strip() for r in unplaced
            )
        return {"filename": contract.filename, "text": text}


class BuildWorkingContract:
    def __init__(self, contracts: ContractRepository, versions=None):
        self._contracts, self._versions = contracts, versions

    def execute(self, contract_id: str, user_id: UUID, report_id: str | None = None):
        contract = _analysed(self._contracts,contract_id,user_id,self._versions,report_id)
        return dict(filename=contract.filename,text=contract.full_text or '')


class BuildContractReport:
    def __init__(self, contracts: ContractRepository, versions=None):
        self._contracts = contracts
        self._versions = versions

    def execute(self, contract_id: str, user_id: UUID, report_id: str | None = None) -> dict:
        contract = _analysed(self._contracts, contract_id, user_id, self._versions, report_id)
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
    return [f"- {item}" for item in items or [] if str(item).strip()]


def _clause_lines(text: str) -> list[str]:
    return [f"> {part.strip()}" for part in re.split(r"\n|\s+(?=(?:\d+\.\d+\.|\([ivx]+\))\s)", text) if part.strip()]


def _risk_lines(risk: dict) -> list[str]:
    topics = risk.get("summary_topics") or []
    title = "; ".join(topics) if len(topics) > 1 else risk.get("title") or risk.get("issue") or ""
    priority = _SEVERITY_LABEL.get(risk.get("severity"), "Góp ý")
    lines = [f"### {risk.get('clause_ref', 'Điều khoản')} — {title} ({priority})", ""]
    if risk.get("title") and risk.get("issue") and not risk.get("reasons"):
        lines += [risk["issue"], ""]
    for label, key in (("Vấn đề cần xử lý", "reasons"), ("Hệ quả nếu giữ nguyên", "impact"), ("Cách xử lý", "actions")):
        if risk.get(key):
            lines += [f"#### {label}", "", *_bullets(risk[key]), ""]
    recommendation = (risk.get("recommendation") or "").strip()
    draft = re.search(r"«([^»]+)»\s*$", recommendation)
    revised = risk.get("revised_clause") or (draft.group(1).strip() if draft else "")
    if recommendation and not risk.get("actions"):
        advice = recommendation[:draft.start()].strip() if draft else recommendation
        if advice:
            lines += ["#### Cách xử lý", "", advice, ""]
    if revised:
        lines += ["#### Nội dung đề xuất thay thế", "", *_clause_lines(revised), ""]
    findings = risk.get("findings") or []
    if findings or risk.get("original_clause"):
        lines += ["#### Đoạn hợp đồng cần đối chiếu", ""]
    if not findings and risk.get("original_clause"):
        lines += _clause_lines(risk["original_clause"])
    for finding in findings:
        lines += [f"**{finding.get('title', '')}**", ""]
        if finding.get("violated_text"):
            lines += _clause_lines(finding["violated_text"])
        for cite in finding.get("legal_citations") or []:
            lines.append(f"- Căn cứ: {cite.get('title', '').split(' — ', 1)[0]}")
        lines.append("")
    if risk.get("legal_citations") or risk.get("legal_basis"):
        lines += ["#### Căn cứ pháp luật và tình trạng đối chiếu", ""]
    if risk.get("legal_basis") and not risk.get("legal_citations"):
        lines.append(risk["legal_basis"])
    citations = {}
    for cite in risk.get("legal_citations") or []:
        reference, _, law = cite.get("title", "").partition(" — ")
        key = (law, cite.get("doc_number") or "", cite.get("status") or "")
        citations.setdefault(key, []).append(reference)
    for (law, number, status), references in citations.items():
        label = "; ".join(dict.fromkeys(references))
        source = law or number
        lines.append(f"- **{label}**" + (f" — {source}" if source else "") + (f". {status}" if status else ""))
    source_links = set()
    for cite in risk.get("legal_citations") or []:
        url = cite.get("deep_link") or cite.get("source_url") or cite.get("url") or ""
        if not re.fullmatch(r"https?://[^\s<>]+", url) or url in source_links:
            continue
        source_links.add(url)
        label = (cite.get("title") or "Văn bản nguồn").replace("[", "(").replace("]", ")")
        url = url.replace("(", "%28").replace(")", "%29")
        lines.append(f"- [Mở nguồn: {label}]({url})")
    if risk.get("confidence") is not None:
        confidence = risk["confidence"]
        lines += ["", f"Mức tin cậy của phân tích: {confidence * 100 if confidence <= 1 else confidence:.0f}%."]
    lines += _bullets(risk.get("confidence_notes"))
    return [*lines, ""]


_STATUS_LABEL = {"co": "Đã có", "chua_day_du": "Chưa đầy đủ", "thieu": "Thiếu", "khong_ap_dung": "Không áp dụng", "can_xac_minh": "Dữ liệu đã che — cần đối chiếu bản gốc"}


def _scope_lines(analysis: dict) -> list[str]:
    """Which date the law was checked at and what the coverage figure means."""
    lines: list[str] = []
    timeline = analysis.get("legal_as_of") or {}
    if timeline:
        basis_note = timeline.get("ghi_chu", "").replace("báo cáo được lập ngày", "kết quả phân tích được ghi nhận ngày")
        lines += ["### Thời điểm đối chiếu pháp luật", "", f"- {basis_note}"]
        if timeline.get("thay_doi_sau_ky"):
            lines.append(f"- {timeline['thay_doi_sau_ky']}")
        lines.append("")
    coverage = analysis.get("coverage") or {}
    found = coverage.get("phat_hien")
    if found:
        lines += [
            "### Phạm vi và giới hạn phân tích",
            "",
            f"- {coverage.get('pham_vi', '')}",
            f"- Có {found['so_rui_ro']} mục được gắn cờ tại {found['so_dieu_co_rui_ro']} Điều. "
            f"Mức tin cậy trung bình: {found['do_tin_cay_trung_binh'] * 100:.0f}%; "
            f"{found['so_rui_ro_do_tin_cay_thap']} mục có mức tin cậy dưới 70%.",
            f"- {found['luu_y'].replace('bước LLM', 'bước phân tích bằng AI')}",
            "",
        ]
    return lines


def render_markdown(report: dict) -> str:
    contract, summary = report["contract"], report["summary"]
    sev = summary["findings_by_severity"]
    name = re.sub(r"\.(?:docx?|pdf|txt|png|jpe?g)$", "", contract["filename"], flags=re.I)
    lines = [
        f"# {name}",
        "BÁO CÁO RÀ SOÁT HỢP ĐỒNG",
        "",
        f"Ngày lập báo cáo: {report['generated_at']}",
        "",
        "## 1. Kết quả cần biết",
        "",
        (f"Có {sev['critical']} mục nghiêm trọng cần ưu tiên xử lý trước khi ký hoặc thực hiện hợp đồng."
         if sev['critical'] else "Chưa phát hiện vấn đề nghiêm trọng trong phạm vi đã rà soát."),
        f"Có {sev['warning']} mục cần kiểm tra hoặc bổ sung." if sev['warning'] else "",
        f"Đã nhận diện {summary['clause_count']} điều khoản"
        + (f"; đã kiểm tra {summary['clauses_checked']}, chưa kiểm tra {summary['clauses_unchecked']}."
           if summary["clauses_checked"] is not None else ""),
        "Chưa phát hiện rủi ro không đồng nghĩa với việc điều khoản đã được xác nhận hợp pháp.",
        "",
    ]
    priority_risks = [r for r in report["risks"] if r.get("severity") in ("critical", "warning") and r.get("clause_ref") != UPCOMING_CHANGES_REF]
    if priority_risks:
        lines += ["### Các mục cần xử lý", ""]
        for risk in sorted(priority_risks, key=lambda r: r.get("severity") != "critical"):
            topics = risk.get("summary_topics") or []
            title = "; ".join(topics) if topics else risk.get("title") or risk.get("issue") or "Vấn đề cần kiểm tra"
            lines.append(f"- **{risk.get('clause_ref', 'Điều khoản')}:** {title} ({_SEVERITY_LABEL[risk['severity']]}).")
        lines.append("")
    lines += ["## 2. Chi tiết vấn đề và cách xử lý", ""]
    for severity in ("critical", "warning"):
        group = [r for r in priority_risks if r.get("severity") == severity]
        if group:
            for risk in group:
                lines += _risk_lines(risk)
    if not any(r.get("severity") in ("critical", "warning") for r in report["risks"]):
        lines += ["Chưa phát hiện vấn đề cần xử lý trong phạm vi đã rà soát.", ""]
    analysis = report.get("analysis") or {}
    upcoming = [item for item in analysis.get("legal_alerts") or [] if 0 < item.get("so_ngay", 0) <= 365]
    if upcoming:
        entries = dict.fromkeys(
            f"{item['doc_num']}" + (f" — {item['provision_location']}" if item.get("provision_location") else "")
            + f" ({item['ngay_thay_doi']}, còn {item['so_ngay']} ngày)" for item in upcoming
        )
        lines += ["**Nguồn luật sắp thay đổi hiệu lực:** " + "; ".join(entries) + ".", ""]
    elif "legal_alerts" not in analysis:
        legacy = [r for r in report["risks"] if r.get("clause_ref") == UPCOMING_CHANGES_REF]
        if legacy:
            lines += ["**Nguồn luật sắp thay đổi hiệu lực:** " + "; ".join(reason for risk in legacy for reason in risk.get("reasons") or []) + ".", ""]
    lines += ["## 3. Kiểm tra nội dung bắt buộc", ""]
    if analysis.get("required_content"):
        lines += ["Theo Điều 21 Bộ luật Lao động.", "", "| Nội dung | Trạng thái | Thông tin cần bổ sung |", "|---|---|---|"]
        for item in analysis["required_content"]:
            missing = "; ".join(item.get("con_thieu") or []) or "—"
            lines.append(f"| {item['noi_dung']} ({item['can_cu']}) | {_STATUS_LABEL.get(item['trang_thai'], item['trang_thai'])} | {missing} |")
        for item in analysis["required_content"]:
            if item.get("ghi_chu") and (item.get("da_che_khi_gui_llm") or item.get("can_xac_minh")):
                lines.append(f"- {item['noi_dung']}: {item['ghi_chu']}")
    else:
        lines.append("Chưa có bảng đối chiếu nội dung bắt buộc trong kết quả phân tích này.")
    lines += ["", "## 4. Phạm vi đối chiếu và lưu ý", "", *_scope_lines(analysis)]
    lines += ["---", "", f"_{report['disclaimer']}_", ""]
    return format_display_dates("\n".join(lines))
