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


def _merge_suggestions(full_text: str, risks: list[dict]) -> str:
    text, unplaced = revise_contract_text(full_text, risks)
    if unplaced:  # never drop a fix silently: list it where the reader will see it
        text += "\n\nPHỤ LỤC: ĐIỀU KHOẢN SỬA ĐỔI CHƯA GHÉP ĐƯỢC VÀO VĂN BẢN\n" + "\n\n".join(
            r["revised_clause"].strip() for r in unplaced
        )
    return text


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
        return {"filename": contract.filename, "text": _merge_suggestions(contract.full_text, risks)}


class BuildWorkingContract:
    """The viewed version with the report's suggested rewrites merged in, no approval needed; unchanged if there are none."""

    def __init__(self, contracts: ContractRepository, versions=None):
        self._contracts, self._versions = contracts, versions

    def execute(self, contract_id: str, user_id: UUID, report_id: str | None = None):
        contract = _analysed(self._contracts,contract_id,user_id,self._versions,report_id)
        return dict(filename=contract.filename,text=_merge_suggestions(contract.full_text or '',contract.risks or []))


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


def _table_row(cells) -> str:
    return "| " + " | ".join(re.sub(r"[\r\n]+", " ", str(cell)).replace("|", " / ") for cell in cells) + " |"


def _finding_stats(risks: list[dict]) -> tuple[dict, int, int]:
    counts = {"critical": 0, "warning": 0, "info": 0}
    excerpts = set()
    without_excerpt = 0
    for risk in risks:
        for finding in risk.get("findings") or []:
            severity = finding.get("severity") or risk.get("severity")
            if severity not in counts:
                continue
            counts[severity] += 1
            if severity in ("critical", "warning"):
                quote = re.sub(r"\s+", " ", finding.get("violated_text") or "").strip()
                if quote:
                    excerpts.add((risk.get("clause_ref"), quote))
                else:
                    without_excerpt += 1
    return counts, len(excerpts), without_excerpt


def _citation_parts(cite: dict) -> tuple[str, str, str, str]:
    title = re.sub(r"\s+", " ", cite.get("title") or "").strip()
    reference, separator, law = title.partition(" — ")
    law = law.strip() if separator else title
    parts = []
    for key, label in (("article", "Điều"), ("clause", "khoản"), ("point", "điểm")):
        value = re.sub(r"\s+", " ", str(cite.get(key) or "")).strip()
        if value:
            value = re.sub(rf"^(?:{label}\s*)+", "", value, flags=re.I).strip()
            parts.append(f"{label} {value}")
    location = " ".join(parts) or (reference if separator else cite.get("location") or "Toàn văn / chưa xác định điều khoản")
    url = cite.get("deep_link") or cite.get("source_url") or cite.get("url") or ""
    if not re.fullmatch(r"https?://[^\s<>]+", url):
        url = ""
    return law or cite.get("doc_number") or "Văn bản chưa xác định", location, cite.get("status") or "Chưa có thông tin đối chiếu", url


def _citation_key(cite: dict) -> tuple:
    law, location, status, url = _citation_parts(cite)
    document = ((cite.get("doc_number") or "").casefold(), re.sub(r"\s+", " ", law).casefold())
    return document, location.casefold(), status, url


def _report_sources(risks: list[dict]) -> dict:
    sources = {}
    for i, risk in enumerate(risks, 1):
        group_id = f"V{i:02}"
        items = [(f"{group_id}.{j:02}", finding) for j, finding in enumerate(risk.get("findings") or [], 1)]
        for item_id, item in [*items, (group_id, risk)]:
            for cite in item.get("legal_citations") or []:
                key = _citation_key(cite)
                if key not in sources:
                    sources[key] = {"id": f"N{len(sources) + 1:02}", "cite": cite, "used_by": []}
                if item_id not in sources[key]["used_by"]:
                    sources[key]["used_by"].append(item_id)
    documents = {}
    for key, source in sources.items():
        documents.setdefault((key[0], key[2]), []).append((key, source))
    ordered = [item for entries in documents.values() for item in entries]
    for i, (_, source) in enumerate(ordered, 1):
        source["id"] = f"N{i:02}"
    return dict(ordered)


def _source_refs(citations: list | None, sources: dict) -> str:
    return "; ".join(dict.fromkeys(
        f"{_citation_parts(cite)[1]} [{sources[_citation_key(cite)]['id']}]" for cite in citations or []
    ))


def _action_lines(risk: dict, group_id: str) -> list[str]:
    lines = [f"### {group_id} — {risk.get('clause_ref', 'Điều khoản')}", "",
             f"**Mức độ:** {_SEVERITY_LABEL.get(risk.get('severity'), 'Góp ý')}", ""]
    if not risk.get("findings") and risk.get("title"):
        lines += ["**Vấn đề:** " + risk["title"], ""]
    recommendation = (risk.get("recommendation") or "").strip()
    draft = re.search(r"«([^»]+)»\s*$", recommendation)
    advice = recommendation[:draft.start()].strip() if draft else recommendation
    if risk.get("actions"):
        lines += ["#### Cách xử lý", "", *_bullets(risk["actions"]), ""]
    elif advice:
        lines += ["#### Cách xử lý", "", advice, ""]
    else:
        lines += ["Chưa có hướng xử lý được lưu cho nhóm này. Cần xem xét nhận xét tại mục 3.", ""]
    if risk.get("impact"):
        lines += ["#### Hệ quả nếu giữ nguyên", "", *_bullets(risk["impact"]), ""]
    return lines


def _risk_lines(risk: dict, group_id: str, sources: dict) -> list[str]:
    lines = [f"### {group_id} — {risk.get('clause_ref', 'Điều khoản')}", "",
             f"**Mức độ:** {_SEVERITY_LABEL.get(risk.get('severity'), 'Góp ý')}", ""]
    # Group sources are not automatically evidence for an individual finding.
    if risk.get("legal_citations"):
        codes = sorted({sources[_citation_key(c)]["id"] for c in risk["legal_citations"]}, key=lambda code: int(code[1:]))
        lines += ["**Căn cứ của nhóm điều khoản:** " + ", ".join(codes), ""]
    elif risk.get("legal_basis"):
        lines += ["**Căn cứ ghi nhận trong báo cáo:** " + risk["legal_basis"], ""]
    findings = risk.get("findings") or []
    for j, finding in enumerate(findings, 1):
        lines += [f"#### {group_id}.{j:02} — {finding.get('title') or 'Phát hiện cần đối chiếu'}", ""]
        if finding.get("severity") and finding["severity"] != risk.get("severity"):
            lines += [f"**Mức độ phát hiện:** {_SEVERITY_LABEL.get(finding['severity'], 'Góp ý')}", ""]
        if finding.get("violated_text"):
            lines += ["**Hợp đồng ghi:**", "", *_clause_lines(finding["violated_text"]), ""]
        if finding.get("reason"):
            lines += ["**Nhận xét:** " + finding["reason"], ""]
        refs = _source_refs(finding.get("legal_citations"), sources)
        lines += [f"**Căn cứ:** {refs or 'Chưa có nguồn riêng được lưu cho phát hiện này.'}", ""]
    # Only remove exact repeated reasons; similar wording can carry different qualifications.
    finding_reasons = {re.sub(r"\s+", " ", f.get("reason") or "").strip() for f in findings}
    reasons = [r for r in risk.get("reasons") or [] if re.sub(r"\s+", " ", r).strip() not in finding_reasons]
    if not findings and risk.get("original_clause"):
        lines += ["**Hợp đồng ghi:**", "", *_clause_lines(risk["original_clause"]), ""]
    if reasons:
        lines += ["#### Nhận xét bổ sung" if findings else "#### Vấn đề cần xử lý", "", *_bullets(reasons), ""]
    elif not findings and risk.get("issue"):
        lines += ["**Nhận xét:** " + risk["issue"], ""]
    return lines


def _source_lines(sources: dict) -> list[str]:
    lines = ["## 5. Danh mục căn cứ pháp luật", "",
             "Mã N chỉ một nguồn cụ thể; mã V chỉ nhóm điều khoản hoặc phát hiện sử dụng nguồn. Liên kết tra cứu được tập trung tại bảng dưới đây.", ""]
    documents = {}
    for source in sources.values():
        law, _, status, _ = _citation_parts(source["cite"])
        key = (_citation_key(source["cite"])[0], status)
        documents.setdefault(key, []).append(source)
    for entries in documents.values():
        law, _, status, _ = _citation_parts(entries[0]["cite"])
        lines += [f"### {law}", "", f"**Tình trạng đối chiếu:** {status}", "",
                  "| Mã nguồn | Điều, khoản, điểm | Dùng tại | Tra cứu |", "|---|---|---|---|"]
        for entry in entries:
            _, location, _, url = _citation_parts(entry["cite"])
            uses = [code for code in entry["used_by"] if "." in code or not any(other.startswith(code + ".") for other in entry["used_by"])]
            if url:
                url = url.replace("(", "%28").replace(")", "%29").replace("|", "%7C")
            lines.append(_table_row([entry["id"], location, ", ".join(uses), f"[Tra cứu {entry['id']}]({url})" if url else "Chưa có liên kết"]))
        lines.append("")
    if not documents:
        lines += ["Chưa có nguồn pháp luật có cấu trúc được lưu trong kết quả này. Căn cứ dạng văn bản, nếu có, được giữ tại từng nhóm điều khoản.", ""]
    return lines


_STATUS_LABEL = {"co": "Đã có", "chua_day_du": "Chưa đầy đủ", "thieu": "Thiếu", "khong_ap_dung": "Không áp dụng", "can_xac_minh": "Cần xác minh"}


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
    name = re.sub(r"[_\s]+", " ", name).strip()
    analysis = report.get("analysis") or {}
    risks = sorted(
        (r for r in report["risks"] if r.get("severity") in ("critical", "warning", "info") and r.get("clause_ref") != UPCOMING_CHANGES_REF),
        key=lambda r: ("critical", "warning", "info").index(r["severity"]),
    )
    sources = _report_sources(risks)
    finding_counts, excerpt_count, without_excerpt = _finding_stats(risks)
    actionable = finding_counts["critical"] + finding_counts["warning"]
    lines = [
        f"# {analysis.get('contract_type') or name}",
        "BÁO CÁO RÀ SOÁT HỢP ĐỒNG",
        "",
        f"Ngày lập báo cáo: {report['generated_at']}",
        "",
        "## 1. Tóm tắt điều hành",
        "",
        (f"**Có {actionable} phát hiện chi tiết cần xử lý, đối chiếu với {excerpt_count} trích đoạn hợp đồng được lưu.**"
         if actionable else "Chưa ghi nhận phát hiện chi tiết cần xử lý." if not risks else "Các nhận xét cần xử lý được thống kê trong bảng dưới đây."),
        f"Mức độ phát hiện chi tiết: {finding_counts['critical']} nghiêm trọng; {finding_counts['warning']} cần chú ý; {finding_counts['info']} góp ý.",
        "Một trích đoạn có thể có nhiều phát hiện; số phát hiện ghi nhận không phải số lỗi độc lập đã được xác nhận.",
        f"Có {sev['critical']} nhóm điều khoản mức nghiêm trọng và {sev['warning']} nhóm cần chú ý.",
        f"Đã nhận diện {summary['clause_count']} điều khoản"
        + (f"; đã kiểm tra {summary['clauses_checked']}, chưa kiểm tra {summary['clauses_unchecked']}."
           if summary["clauses_checked"] is not None else ""),
        "Chưa phát hiện rủi ro không đồng nghĩa với việc điều khoản đã được xác nhận hợp pháp.",
        "",
    ]
    if analysis.get("contract_type"):
        lines[4:4] = [f"Tài liệu rà soát: {name}", ""]
    if without_excerpt:
        lines += [f"Có {without_excerpt} phát hiện cần xử lý chưa lưu trích đoạn gốc riêng.", ""]
    unitemized = sum(not r.get("findings") for r in risks)
    if unitemized:
        lines += [f"Có {unitemized} nhóm nhận xét chưa tách thành phát hiện chi tiết; xem mục 3.", ""]
    checklist = analysis.get("required_content") or []
    if checklist:
        required_counts = {status: sum(item.get("trang_thai") == status for item in checklist)
                           for status in ("thieu", "chua_day_du", "can_xac_minh")}
        lines += [f"**Nội dung bắt buộc:** {required_counts['thieu']} nội dung thiếu; {required_counts['chua_day_du']} chưa đầy đủ; {required_counts['can_xac_minh']} cần xác minh. Thống kê riêng tại mục 4.", ""]
    timeline = analysis.get("legal_as_of") or {}
    if timeline.get("ngay_doi_chieu"):
        lines += [f"**Mốc đối chiếu pháp luật:** {timeline['ngay_doi_chieu']}. Xem phạm vi và giới hạn tại mục 7.", ""]
    if summary.get("clauses_unchecked"):
        lines += [f"**Phạm vi chưa hoàn tất:** Còn {summary['clauses_unchecked']} điều khoản chưa được kiểm tra.", ""]
    if risks:
        lines += ["### Danh sách ưu tiên", "", "Mã V được dùng xuyên suốt báo cáo để tra phần nhận xét, nguồn luật và câu chữ đề xuất.", "",
                  "| Mục / Mức độ | Vị trí | Phát hiện chi tiết |", "|---|---|---|"]
        for i, risk in enumerate(risks, 1):
            counts, excerpts, _ = _finding_stats([risk])
            title = (f"{sum(counts.values())} phát hiện; {excerpts} trích đoạn cần xử lý"
                     if sum(counts.values()) else risk.get("title") or risk.get("issue") or "Chưa tách phát hiện chi tiết")
            lines.append(_table_row([f"V{i:02} / {_SEVERITY_LABEL[risk['severity']]}", risk.get('clause_ref', 'Điều khoản'), title]))
        lines.append("")
    lines += ["## 2. Kế hoạch xử lý", "",
              "Các việc cần xử lý được xếp theo mức độ ưu tiên. Hồ sơ đối chiếu tại mục 3; câu chữ đề xuất tại mục 6.", ""]
    for i, risk in enumerate(risks, 1):
        lines += _action_lines(risk, f"V{i:02}")
    if not risks:
        lines += ["Chưa phát hiện vấn đề cần xử lý trong phạm vi đã rà soát.", ""]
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
    lines += ["## 3. Hồ sơ đối chiếu", "",
              "Mỗi phát hiện ghi rõ trích đoạn hợp đồng, nhận xét và căn cứ. Mã N dẫn tới nguồn cụ thể tại mục 5; căn cứ ở cấp nhóm không tự thay thế căn cứ riêng của từng phát hiện.", ""]
    for i, risk in enumerate(risks, 1):
        lines += _risk_lines(risk, f"V{i:02}", sources)
    if not risks:
        lines += ["Không có phát hiện cần trình bày trong kết quả đã lưu.", ""]
    lines += ["## 4. Kiểm tra nội dung bắt buộc", ""]
    if analysis.get("required_content"):
        lines += ["Theo Điều 21 Bộ luật Lao động. Trạng thái phản ánh việc hợp đồng có đề cập nội dung; không phải kết luận nội dung đó hợp pháp.", "",
                  "| Nội dung | Trạng thái | Thông tin cần bổ sung |", "|---|---|---|"]
        for item in analysis["required_content"]:
            missing = "; ".join(item.get("con_thieu") or [])
            lines.append(_table_row([f"{item['noi_dung']} ({item['can_cu']})", _STATUS_LABEL.get(item['trang_thai'], item['trang_thai']), missing]))
    else:
        lines.append("Chưa có bảng đối chiếu nội dung bắt buộc trong kết quả phân tích này.")
    lines += ["", *_source_lines(sources), "## 6. Câu chữ đề xuất", "",
              "Đề xuất chưa được duyệt; cần rà soát và phê duyệt trước khi đưa vào hợp đồng.", ""]
    draft_count = 0
    for i, risk in enumerate(risks, 1):
        draft = re.search(r"«([^»]+)»\s*$", risk.get("recommendation") or "")
        revised = risk.get("revised_clause") or (draft.group(1).strip() if draft else "")
        if revised:
            draft_count += 1
            lines += [f"### V{i:02} — {risk.get('clause_ref', 'Điều khoản')}", "", *_clause_lines(revised), ""]
    if not draft_count:
        lines += ["Chưa có câu chữ thay thế được lưu trong kết quả này.", ""]
    lines += ["## 7. Phạm vi đối chiếu và lưu ý", "", *_scope_lines(analysis)]
    privacy_notes = [item for item in analysis.get("required_content") or []
                     if item.get("ghi_chu") and (item.get("da_che_khi_gui_llm") or item.get("can_xac_minh"))]
    if privacy_notes:
        lines += ["### Ghi chú đối chiếu thông tin", ""]
        lines += [f"- {item['noi_dung']}: {item['ghi_chu']}" for item in privacy_notes]
    confidence_notes = {}
    for i, risk in enumerate(risks, 1):
        if risk.get("confidence") is not None:
            confidence = risk["confidence"]
            lines += [f"- V{i:02}: Mức tin cậy của phân tích do hệ thống ghi nhận: {confidence * 100 if confidence <= 1 else confidence:.0f}%."]
        for note in risk.get("confidence_notes") or []:
            confidence_notes.setdefault(note, []).append(f"V{i:02}")
    lines += [f"- {', '.join(codes)}: {note}" for note, codes in confidence_notes.items()]
    lines += ["", "---", "", f"_{report['disclaimer']}_", ""]
    return format_display_dates("\n".join(lines))
