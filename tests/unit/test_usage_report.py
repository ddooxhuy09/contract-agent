"""LLM usage collection and the shareable contract report."""

import asyncio
import io
from datetime import datetime
from uuid import UUID

import pytest
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from app.application.use_cases.report import BuildContractReport, BuildRevisedContract, BuildWorkingContract, render_markdown
from app.document.export import contract_blocks, markdown_blocks, to_docx, to_html
from app.core.usage import UsageCallback, track_usage
from app.core.dates import format_display_dates
from app.domain.entities.contract import Contract
from app.domain.errors import NotFoundError

_USER = UUID("00000000-0000-0000-0000-000000000001")


def _result(input_tokens, output_tokens, model="gemini-test"):
    message = AIMessage(
        content="x",
        usage_metadata={"input_tokens": input_tokens, "output_tokens": output_tokens,
                        "total_tokens": input_tokens + output_tokens},
        response_metadata={"model_name": model},
    )
    return LLMResult(generations=[[ChatGeneration(message=message)]])


def test_callback_counts_requests_tokens_and_failures():
    cb = UsageCallback("fallback-model")
    with track_usage() as usage:
        cb.on_llm_end(_result(100, 20))
        cb.on_llm_end(_result(50, 5))
        cb.on_llm_error(RuntimeError("429"))
    s = usage.summary()
    assert (s["requests"], s["failed_requests"]) == (3, 1)
    assert (s["input_tokens"], s["output_tokens"], s["total_tokens"]) == (150, 25, 175)
    assert s["by_model"]["gemini-test"]["requests"] == 2
    assert s["by_model"]["fallback-model"]["failed_requests"] == 1


def test_callback_outside_tracking_is_a_noop():
    UsageCallback().on_llm_end(_result(1, 1))  # must not raise


def test_usage_follows_threads_and_concurrent_tasks():
    cb = UsageCallback()

    async def run():
        with track_usage() as usage:
            await asyncio.gather(*(asyncio.to_thread(cb.on_llm_end, _result(10, 2)) for _ in range(20)))
        return usage.summary()

    s = asyncio.run(run())
    assert (s["requests"], s["total_tokens"]) == (20, 240)


class _Repo:
    def __init__(self, contract):
        self._contract = contract

    def get_owned(self, contract_id, user_id):
        return self._contract


def _contract(analysis, risks):
    return Contract(contract_id="abcd1234-0000", user_id=_USER, filename="hd.docx", file_type=".docx",
                    storage_key="k", analysis=analysis, risks=risks, created_at=datetime(2026, 11, 8, 9, 0))


_USAGE = {"requests": 7, "failed_requests": 1, "input_tokens": 9000, "output_tokens": 1200,
          "total_tokens": 10200, "duration_seconds": 31.4, "by_model": {}}
_RISK = {"clause_ref": "Điều 3", "issue": "Thử việc quá dài", "severity": "critical", "title": "Thử việc vượt mức",
         "legal_basis": "Điều 25 BLLĐ", "actions": ["Giảm xuống 60 ngày"]}


def test_report_collects_findings_and_usage_apart_from_the_analysis():
    analysis = {"clauses": [{"clause_number": "3", "summary": "s"}], "usage": _USAGE,
                "coverage": {"da_kiem": 1, "chua_kiem": 0}}
    report = BuildContractReport(_Repo(_contract(analysis, [_RISK]))).execute("abcd1234-0000", _USER)
    assert report["usage"] == _USAGE
    assert "usage" not in report["analysis"]
    assert report["summary"]["findings_by_severity"] == {"critical": 1, "warning": 0, "info": 0, "ok": 0}
    assert report["contract"]["uploaded_at"].startswith("2026-11-08")


def test_report_requires_an_analysis():
    with pytest.raises(NotFoundError):
        BuildContractReport(_Repo(_contract(None, None))).execute("abcd1234-0000", _USER)
    with pytest.raises(NotFoundError):
        BuildContractReport(_Repo(None)).execute("abcd1234-0000", _USER)


def test_markdown_shows_findings_without_internal_identifiers_or_ai_usage():
    analysis = {"clauses": [], "usage": _USAGE}
    md = render_markdown(BuildContractReport(_Repo(_contract(analysis, [_RISK]))).execute("abcd1234-0000", _USER))
    assert md.startswith("# hd\n")
    for internal in ("Tổng token", "Số lượt request", "Mức sử dụng AI", "Mã hợp đồng", "abcd1234-0000", "hd.docx"):
        assert internal not in md
    assert "V01 — Điều 3" in md
    assert "Thử việc vượt mức" in md
    assert "Giảm xuống 60 ngày" in md


def test_markdown_for_analysis_without_usage_says_so():
    md = render_markdown(BuildContractReport(_Repo(_contract({"clauses": []}, []))).execute("abcd1234-0000", _USER))
    assert "Không có số liệu" not in md
    assert "1. Tóm tắt điều hành" in md


_TEXT = "HỢP ĐỒNG LAO ĐỘNG\nĐiều 3. Thử việc\nThời gian thử việc là   90 ngày.\nĐiều 4. Lương\nLương 10 triệu."


def test_revised_contract_swaps_rewritten_clauses_despite_spacing_and_lists_unplaced_ones():
    fixes = [
        {**_RISK, "original_clause": "Điều 3. Thử việc Thời gian thử việc là 90 ngày.",
         "revised_clause": "Điều 3. Thử việc\nThời gian thử việc là 60 ngày (\\1)."},
        {"clause_ref": "Điều 9", "severity": "warning", "original_clause": "Điều 9. Không có",
         "revised_clause": "Điều 9. Bảo hiểm xã hội"},
    ]
    contract = _contract({"clauses": []}, fixes)
    contract.full_text = _TEXT
    text = BuildRevisedContract(_Repo(contract)).execute("abcd1234-0000", _USER)["text"]
    assert "60 ngày (\\1)" in text and "90 ngày" not in text  # replacement text taken literally
    assert "Lương 10 triệu." in text
    assert text.endswith("PHỤ LỤC: ĐIỀU KHOẢN SỬA ĐỔI CHƯA GHÉP ĐƯỢC VÀO VĂN BẢN\nĐiều 9. Bảo hiểm xã hội")


def test_revised_contract_needs_a_suggested_fix():
    contract = _contract({"clauses": []}, [_RISK])
    contract.full_text = _TEXT
    with pytest.raises(NotFoundError):
        BuildRevisedContract(_Repo(contract)).execute("abcd1234-0000", _USER)


def test_working_contract_merges_suggestions_and_keeps_the_text_without_them():
    fix = {**_RISK, "original_clause": "Thời gian thử việc là 90 ngày.", "revised_clause": "Thời gian thử việc là 60 ngày."}
    contract = _contract({"clauses": []}, [fix])
    contract.full_text = _TEXT
    text = BuildWorkingContract(_Repo(contract)).execute("abcd1234-0000", _USER)["text"]
    assert "60 ngày" in text and "90 ngày" not in text and "PHỤ LỤC" not in text
    contract.risks = [_RISK]
    assert BuildWorkingContract(_Repo(contract)).execute("abcd1234-0000", _USER)["text"] == _TEXT


def test_exports_render_report_markdown_and_contract_text():
    from docx import Document

    md = render_markdown(BuildContractReport(_Repo(_contract({"clauses": [], "usage": _USAGE}, [_RISK])))
                         .execute("abcd1234-0000", _USER))
    blocks = markdown_blocks(md)
    assert ("h3", "V01 — Điều 3") in blocks
    assert ("h4", "Cách xử lý") in blocks
    assert next(value for kind, value in blocks if kind == "table")[0] == ["Mục / Mức độ", "Vị trí", "Phát hiện chi tiết"]
    page = to_html(blocks + [("p", "<script>x</script> **đậm**")], "T")
    assert "&lt;script&gt;" in page and "<script>" not in page and "<strong>đậm</strong>" in page

    contract = contract_blocks(_TEXT)
    assert contract[:2] == [("title", "HỢP ĐỒNG LAO ĐỘNG"), ("clause", "**Điều 3.** Thử việc")]
    doc = Document(io.BytesIO(to_docx(contract, "Hợp đồng")))
    assert [p.text for p in doc.paragraphs][:3] == ["HỢP ĐỒNG LAO ĐỘNG", "Điều 3. Thử việc", "Thời gian thử việc là   90 ngày."]
    assert [(r.text, r.bold) for r in doc.paragraphs[1].runs] == [("Điều 3.", True), (" Thử việc", None)]


def test_reader_dates_use_vietnam_order_and_timezone_without_changing_source_urls():
    assert format_display_dates("Ngày ký 2026-07-15, lập 2026-12-04T18:09:43+00:00") == "Ngày ký 15/07/2026, lập 05/12/2026, 01:09"
    assert format_display_dates("2026-12-04T18:09:43") == "05/12/2026, 01:09"
    assert format_display_dates("2026-02-30 https://example.org/2026-07-15") == "2026-02-30 https://example.org/2026-07-15"
    assert contract_blocks("Ngày ký 2026-07-15") == [("p", "Ngày ký 15/07/2026")]


def test_report_deduplicates_recommendations_and_splits_replacement_subclauses():
    revised = "Điều 3: Quyền lợi 3.1. Lương (i) Trả đủ. (ii) Đúng hạn."
    risk = {**_RISK, "revised_clause": revised, "recommendation": f"- Giảm xuống 60 ngày\n«{revised}»"}
    report = BuildContractReport(_Repo(_contract({"clauses": []}, [risk]))).execute("abcd1234-0000", _USER)
    report["generated_at"] = "2026-12-04T18:09:43+00:00"
    md = render_markdown(report)
    assert md.count("Giảm xuống 60 ngày") == 1
    assert md.count("Điều 3: Quyền lợi") == 1
    assert "> 3.1. Lương\n> (i) Trả đủ.\n> (ii) Đúng hạn." in md
    assert "Ngày lập báo cáo: 05/12/2026, 01:09" in md
    assert md.index("Tóm tắt điều hành") < md.index("Kế hoạch xử lý") < md.index("Hồ sơ đối chiếu") < md.index("Kiểm tra nội dung bắt buộc")


def test_report_groups_repeated_law_status_and_keeps_finding_labels_with_quotes():
    risk = {**_RISK, "legal_citations": [
        {"title": "Điều 98 khoản 1 — Bộ luật Lao động", "doc_number": "45/2019/QH14", "status": "Đã đối chiếu tại ngày ký 2026-07-15"},
        {"title": "Điều 107 khoản 2 — Bộ luật Lao động", "doc_number": "45/2019/QH14", "status": "Đã đối chiếu tại ngày ký 2026-07-15"},
    ]}
    md = render_markdown(BuildContractReport(_Repo(_contract({"clauses": []}, [risk]))).execute("abcd1234-0000", _USER))
    assert md.count("Đã đối chiếu tại ngày ký 15/07/2026") == 1
    assert "| N01 | Điều 98 khoản 1 |" in md
    assert "| N02 | Điều 107 khoản 2 |" in md
    blocks = markdown_blocks("**Làm thêm giờ**\n> Nội dung cần đối chiếu")
    assert blocks[0][0] == "label"
    from docx import Document
    doc = Document(io.BytesIO(to_docx(blocks, "T")))
    assert doc.paragraphs[0].paragraph_format.keep_with_next


def test_docx_and_print_html_keep_headings_and_repeat_table_headers():
    from docx import Document
    blocks = markdown_blocks("# Tên hợp đồng\n## 1. Kết quả\n### Điều 3\n#### Cách xử lý\n- Sửa lại.\n| Nội dung | Trạng thái | Còn thiếu |\n|---|---|---|\n| Lương | Thiếu | Hạn trả |")
    doc = Document(io.BytesIO(to_docx(blocks, "Tên hợp đồng")))
    assert doc.sections[0].page_width.cm == pytest.approx(21, abs=.01)
    assert doc.paragraphs[3].style.name == "Heading 4"
    assert doc.styles["Heading 4"].paragraph_format.keep_with_next
    assert doc.tables[0].rows[0]._tr.xpath("./w:trPr/w:tblHeader")
    assert "<thead>" in to_html(blocks, "Tên hợp đồng")
    assert "<h4>Cách xử lý</h4>" in to_html(blocks, "Tên hợp đồng")


def test_export_keeps_each_verified_source_link_in_word_and_print_html():
    from docx import Document
    from docx.oxml.ns import qn

    href = "https://vbpl.vn/TW/Pages/vbpq-toanvan.aspx?ItemID=139264#D17"
    risk = {**_RISK, "legal_citations": [
        {"title": "Điều 17 khoản 2 — Bộ luật Lao động", "source_url": "https://vbpl.vn/", "deep_link": href},
        {"title": "Điều 17 khoản 2 — Bộ luật Lao động", "deep_link": href},
        {"title": "Nguồn không an toàn", "source_url": "javascript:alert(1)"},
    ]}
    report = BuildContractReport(_Repo(_contract({"clauses": []}, [risk]))).execute("abcd1234-0000", _USER)
    blocks = markdown_blocks(render_markdown(report))
    doc = Document(io.BytesIO(to_docx(blocks, "Báo cáo")))
    links = [link for link in doc.element.body.xpath(".//w:hyperlink") if link.get(qn("r:id"))]
    assert len(links) == 1
    assert doc.part.rels[links[0].get(qn("r:id"))].target_ref == href
    assert "Tra cứu N01" in "".join(links[0].itertext())
    printed = to_html(blocks, "Báo cáo")
    assert printed.count(f'href="{href}"') == 1
    assert 'href="javascript:' not in printed


def test_export_links_escape_html_and_preserve_surrounding_bold_text():
    blocks = markdown_blocks('**Đối chiếu** [<nguồn>](https://example.com/?a=1&b=2)')
    printed = to_html(blocks, "Báo cáo")
    assert '<strong>Đối chiếu</strong>' in printed
    assert '<a href="https://example.com/?a=1&amp;b=2">&lt;nguồn&gt;</a>' in printed


def test_word_report_starts_each_main_section_on_its_own_page():
    from docx import Document

    blocks = markdown_blocks(
        "## 1. Kết quả cần biết\nTổng quan\n"
        "## 2. Chi tiết vấn đề\nNội dung\n"
        "## 3. Kiểm tra nội dung bắt buộc\nTheo Điều 21\n"
        "| Nội dung | Trạng thái | Còn thiếu |\n|---|---|---|\n| Lương | Đã có | — |\n"
        "## 4. Phạm vi đối chiếu và lưu ý\nPhạm vi\n_Lưu ý cuối báo cáo_"
    )
    doc = Document(io.BytesIO(to_docx(blocks, "Báo cáo")))
    headings = [p for p in doc.paragraphs if p.style.name == "Heading 2"]
    assert not headings[0].paragraph_format.page_break_before
    assert all(p.paragraph_format.page_break_before for p in headings[1:])


def test_report_connects_evidence_to_findings_and_separates_drafts_and_sources():
    risk = {**_RISK, "original_clause": "Thử việc 90 ngày.", "revised_clause": "Thử việc tối đa 60 ngày.",
            "findings": [{"title": "Thử việc", "violated_text": "Thử việc 90 ngày."}]}
    report = BuildContractReport(_Repo(_contract({"clauses": []}, [risk]))).execute("abcd1234-0000", _USER)
    md = render_markdown(report)
    main, appendix = md.split("## 6. Câu chữ đề xuất", 1)
    assert "Giảm xuống 60 ngày" in main
    assert "Thử việc 90 ngày." in main
    assert "Thử việc tối đa 60 ngày." not in main
    assert "Thử việc 90 ngày." not in appendix
    assert "Thử việc tối đa 60 ngày." in appendix
    assert "Điều 25 BLLĐ" in main
    page = to_html(markdown_blocks(md), "Báo cáo")
    assert '<body class="report">' in page
    assert '<header class="report-header">' in page
    assert 'counter(pages)' in page
    assert page.count('class="report-section"') == 6
    assert 'class="priority-table"' in page
    assert '<body class="report">' not in to_html(contract_blocks(_TEXT), "Hợp đồng")


def test_report_priority_table_escapes_separators_and_cleans_filename():
    contract = _contract({"clauses": []}, [{**_RISK, "title": "Lương | Thử việc\nCần kiểm tra"}])
    contract.filename = "hop_dong_lao_dong.pdf"
    md = render_markdown(BuildContractReport(_Repo(contract)).execute(contract.contract_id, _USER))
    assert md.startswith("# hop dong lao dong\n")
    rows = next(value for kind, value in markdown_blocks(md) if kind == "table")
    assert rows[1] == ["V01 / Nghiêm trọng", "Điều 3", "Lương  /  Thử việc Cần kiểm tra"]


def test_report_sources_are_global_and_include_finding_only_evidence():
    href = "https://example.org/labor#D25"
    cite = {"title": "Bộ luật Lao động", "doc_number": "45/2019/QH14", "article": "Điều 25",
            "clause": "Khoản 2", "status": "Đã đối chiếu", "deep_link": href}
    finding = {"title": "Thử việc", "reason": "Vượt thời hạn.", "severity": "critical",
               "violated_text": "Thử việc 90 ngày.", "legal_citations": [cite]}
    risk = {**_RISK, "reasons": [finding["reason"]], "findings": [finding],
            "legal_citations": [{**cite, "title": "Điều 25 khoản 2 — Bộ luật Lao động"}]}
    report = BuildContractReport(_Repo(_contract({"clauses": []}, [risk, {**risk, "clause_ref": "Điều 4", "legal_citations": []}]))).execute("abcd1234-0000", _USER)
    md = render_markdown(report)
    main, catalogue = md.split("## 5. Danh mục căn cứ pháp luật", 1)
    plan = md.split("## 2. Kế hoạch xử lý", 1)[1].split("## 3. Hồ sơ đối chiếu", 1)[0]
    assert "V01 — Điều 3" in plan and "V02 — Điều 4" in plan
    assert "Thử việc 90 ngày." not in plan
    assert "**Căn cứ:** Điều 25 khoản 2 [N01]" in main
    assert "V01.01" in catalogue and "V02.01" in catalogue
    assert md.count("Vượt thời hạn.") == 2  # Once per finding, not repeated as merged reasons.
    assert catalogue.count("### Bộ luật Lao động") == 1
    assert md.count(f"({href})") == 1
    assert href not in main
    assert "Điều Điều" not in md
    page = to_html(markdown_blocks(md), "Báo cáo")
    assert 'class="source-table"' in page
    assert 'scope="col"' in page


def test_report_does_not_assign_group_evidence_to_a_finding_without_sources():
    cite = {"title": "Điều 25 — Bộ luật Lao động", "deep_link": "https://example.org/labor#D25"}
    risk = {**_RISK, "legal_citations": [cite], "findings": [{"title": "Chưa xác minh", "reason": "Cần kiểm tra."}]}
    md = render_markdown(BuildContractReport(_Repo(_contract({"clauses": []}, [risk]))).execute("abcd1234-0000", _USER))
    assert "**Căn cứ:** Chưa có nguồn riêng được lưu cho phát hiện này." in md
    assert "**Căn cứ của nhóm điều khoản:** N01" in md


def test_report_does_not_pad_empty_sections_into_separate_pages_or_invent_actions():
    from docx import Document
    report = BuildContractReport(_Repo(_contract({"clauses": []}, []))).execute("abcd1234-0000", _USER)
    blocks = markdown_blocks(render_markdown(report))
    assert 'class="report-section"' not in to_html(blocks, "Báo cáo")
    doc = Document(io.BytesIO(to_docx(blocks, "Báo cáo")))
    assert not any(p.paragraph_format.page_break_before for p in doc.paragraphs)
    report["risks"] = [{**_RISK, "actions": []}]
    assert "Chưa có hướng xử lý được lưu" in render_markdown(report)


def test_report_uses_times_13_administrative_margins_and_no_decorative_dashes():
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    blocks = markdown_blocks('# Hợp đồng\nBÁO CÁO RÀ SOÁT HỢP ĐỒNG\n### V01 — Điều 2\n- Sửa nội dung.\n> - Căn cứ 74/2024/NĐ-CP.\n| Mã nguồn | Điều, khoản, điểm | Dùng tại | Tra cứu |\n|---|---|---|---|\n| N01 | Điều 3 | V01 | [Tra cứu N01](https://example.org) |')
    doc = Document(io.BytesIO(to_docx(blocks, 'Báo cáo')))
    assert doc.styles['Normal'].font.name == 'Times New Roman'
    assert doc.styles['Normal'].font.size.pt == 13
    assert doc.styles['Normal'].paragraph_format.line_spacing == 1.3
    assert doc.sections[0].left_margin.cm == pytest.approx(3, abs=.01)
    assert doc.sections[0].right_margin.cm == pytest.approx(2, abs=.01)
    assert doc.paragraphs[3].style.name == 'Normal'
    assert doc.paragraphs[3].alignment == WD_ALIGN_PARAGRAPH.JUSTIFY
    assert doc.paragraphs[2].text == 'V01: Điều 2'
    assert doc.paragraphs[4].text == 'Căn cứ 74/2024/NĐ-CP.'
    assert all(run.font.size.pt == 13 for row in doc.tables[0].rows for cell in row.cells for run in cell.paragraphs[0].runs)
    printed = to_html(blocks, 'Báo cáo')
    assert 'font: 13pt/1.3 "Times New Roman", serif' in printed
    assert 'margin: 20mm 20mm 20mm 30mm' in printed
    assert '.report .li::before { content: none; }' in printed
    assert '<h3>V01: Điều 2</h3>' in printed
    assert '> - Căn cứ' not in printed


def test_report_groups_identical_confidence_notes_without_losing_group_references():
    risk = {**_RISK, 'confidence_notes': ['Đã kiểm tra nguồn.']}
    report = BuildContractReport(_Repo(_contract({'clauses': []}, [risk, risk]))).execute('abcd1234-0000', _USER)
    md = render_markdown(report)
    assert md.count('Đã kiểm tra nguồn.') == 1
    assert 'V01, V02: Đã kiểm tra nguồn.' in md


def test_report_counts_findings_and_excerpts_separately_from_groups_and_checklist():
    findings = [
        {'title': 'A', 'severity': 'critical', 'violated_text': 'Một đoạn. '},
        {'title': 'B', 'severity': 'critical', 'violated_text': 'Một   đoạn.'},
        {'title': 'C', 'severity': 'warning'},
        {'title': 'D', 'severity': 'info', 'violated_text': 'Góp ý.'},
        {'title': 'E', 'severity': 'ok', 'violated_text': 'Đã ổn.'},
    ]
    checklist = [{'noi_dung': 'Lương', 'can_cu': 'Điều 21', 'trang_thai': 'thieu'},
                 {'noi_dung': 'Đào tạo', 'can_cu': 'Điều 21', 'trang_thai': 'can_xac_minh'}]
    report = BuildContractReport(_Repo(_contract({'clauses': [], 'required_content': checklist},
        [{**_RISK, 'findings': findings}, {**_RISK, 'severity': 'warning'}]))).execute('abcd1234-0000', _USER)
    md = render_markdown(report)
    assert 'Có 3 phát hiện chi tiết cần xử lý, đối chiếu với 1 trích đoạn' in md
    assert '2 nghiêm trọng; 1 cần chú ý; 1 góp ý' in md
    assert '1 nhóm nhận xét chưa tách thành phát hiện chi tiết' in md
    assert '1 phát hiện cần xử lý chưa lưu trích đoạn gốc riêng' in md
    assert '1 nội dung thiếu; 0 chưa đầy đủ; 1 cần xác minh' in md
    assert 'không phải số lỗi độc lập' in md


def test_report_contents_links_target_sections_in_html_and_word():
    from docx import Document
    from docx.oxml.ns import qn

    report = BuildContractReport(_Repo(_contract({'clauses': []}, [_RISK]))).execute('abcd1234-0000', _USER)
    blocks = markdown_blocks(render_markdown(report))
    page = to_html(blocks, 'Báo cáo')
    assert '<nav class="report-toc" aria-label="Mục lục">' in page
    assert page.index('MỤC LỤC') < page.index('id="report-section-1"')
    for number in range(1, 8):
        assert f'href="#report-section-{number}"' in page
        assert f'id="report-section-{number}"' in page
    doc = Document(io.BytesIO(to_docx(blocks, 'Báo cáo')))
    assert any(p.text == 'MỤC LỤC' for p in doc.paragraphs)
    targets = {node.get(qn('w:name')) for node in doc.element.body.xpath('.//w:bookmarkStart')}
    links = {node.get(qn('w:anchor')) for node in doc.element.body.xpath('.//w:hyperlink') if node.get(qn('w:anchor'))}
    assert links == targets == {f'report_section_{number}' for number in range(1, 8)}
    assert len(doc.element.body.xpath('.//w:fldSimple')) == 7
    assert doc.settings.element.xpath('./w:updateFields')
    assert 'MỤC LỤC' not in to_html(contract_blocks(_TEXT), 'Hợp đồng')


def test_report_keeps_distinct_documents_statuses_and_deep_links():
    cite = {"title": "Điều 25 — Luật A", "doc_number": "01/2024", "article": "Điều Điều 25",
            "status": "Đã đối chiếu tại ngày ký 2024-12-02", "deep_link": "https://example.org/a#D25"}
    citations = [cite, {**cite, "title": "Điều 25 — Luật B"},
                 {**cite, "status": "Chưa xác minh"}, {**cite, "deep_link": "https://example.org/a#other"}]
    risk = {**_RISK, "legal_citations": citations}
    md = render_markdown(BuildContractReport(_Repo(_contract({"clauses": []}, [risk]))).execute("abcd1234-0000", _USER))
    assert "Điều Điều" not in md
    assert md.count("| N0") == 4
    for number in range(1, 5):
        assert f"Tra cứu N{number:02}" in md
    rows = [row[0] for kind, table in markdown_blocks(md) if kind == "table" and table[0][0] == "Mã nguồn" for row in table[1:]]
    assert rows == ["N01", "N02", "N03", "N04"]
    assert "### Luật A" in md and "### Luật B" in md
    assert "Chưa xác minh" in md and "02/12/2024" in md


def test_usage_reaches_the_use_case_through_langgraph_fan_out():
    """The real mechanism: LangGraph Send fan-out whose nodes call the model from worker threads."""
    from langgraph.graph import END, START, StateGraph
    from langgraph.types import Send
    from typing_extensions import TypedDict
    from typing import Annotated
    import operator

    cb = UsageCallback()

    class State(TypedDict):
        done: Annotated[list, operator.add]

    async def work(state):
        await asyncio.to_thread(cb.on_llm_end, _result(10, 3))
        return {"done": [1]}

    g = StateGraph(State)
    g.add_node("work", work)
    g.add_conditional_edges(START, lambda s: [Send("work", {}) for _ in range(5)], ["work"])
    g.add_edge("work", END)
    graph = g.compile()

    async def run():
        with track_usage() as usage:
            await graph.ainvoke({"done": []})
        return usage.summary()

    s = asyncio.run(run())
    assert (s["requests"], s["output_tokens"], s["total_tokens"]) == (5, 15, 65)
