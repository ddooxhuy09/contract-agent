"""Tests: legal citation structuring must never split VN doc numbers on '/'."""

from app.agents.legal_citations import (
    build_text_fragment_url,
    build_source_deep_link,
    citations_from_legal_basis_text,
    citations_from_llm,
    extract_article_title,
    format_path_location,
    ground_citations,
    resolve_legal_citations,
    strip_internal_refs,
)


def test_public_service_citation_is_not_grounded_for_private_employment():
    from langchain_core.documents import Document

    doc = Document(page_content="Điều 4. Thời hạn hợp đồng làm việc.", metadata={
        "path": "SERVICE.D4", "doc_number": "77/2022/NĐ-CP",
        "title": "Nghị định về tuyển dụng và quản lý viên chức", "status_flag": 1,
    })
    assert ground_citations([], ["SERVICE.D4"], [doc],
                            contract_text="HĐLĐ nhân viên công ty cổ phần") == []


def test_strict_grounding_does_not_match_another_article_or_restore_unverified_citations():
    from langchain_core.documents import Document
    docs = [Document(page_content="Điều 35. Báo trước.", metadata={
        "path": "law.D35", "doc_number": "45/2019/QH14", "title": "Bộ luật Lao động", "status_flag": 1,
    })]
    wrong = [{"title": "Điều 33 Bộ luật Lao động", "doc_number": "45/2019/QH14"}]
    assert ground_citations(wrong, [], docs, strict=True) == []
    assert ground_citations(wrong, ["invented.D33"], [], strict=True) == []
    assert ground_citations(wrong, ["law.D35"], docs, strict=True) == []
    assert ground_citations([{"title": "Điều 35 Luật 99/2099/QH99"}], ["law.D35"], docs, strict=True) == []
    right = [{"title": "Điều 35 Bộ luật Lao động"}]
    assert ground_citations(right, [], docs, strict=True)[0].evidence_path == "law.D35"
    docs[0].metadata["status_flag"] = 2
    assert ground_citations(right, ["law.D35"], docs, strict=True) == []


def test_hydrated_general_law_keeps_the_actual_requested_clause():
    from langchain_core.documents import Document
    parts = [("Điều 39. Chủ sở hữu\n1. Tổ chức giao nhiệm vụ.", "ip.D39.K1"),
             ("Điều 39. Chủ sở hữu\n2. Tổ chức giao kết hợp đồng.", "ip.D39.K2")]
    doc = Document(page_content="\n".join(p[0] for p in parts), metadata={
        "path": "ip.D39.K1", "doc_number": "50/2005/QH11", "title": "Luật Sở hữu trí tuệ",
        "status_flag": 4, "evidence_chunks": parts, "evidence_paths": [p[1] for p in parts],
    })
    cites = ground_citations([], ["ip.D39.K2"], [doc], strict=True)
    assert len(cites) == 1 and cites[0].clause == "Khoản 2"
    assert "2. Tổ chức giao kết hợp đồng." in cites[0].quote


def test_public_service_citation_is_preserved_for_a_real_public_service_contract():
    from langchain_core.documents import Document

    doc = Document(page_content="Điều 4. Thời hạn hợp đồng làm việc.", metadata={
        "path": "SERVICE.D4", "doc_number": "77/2022/NĐ-CP",
        "title": "Nghị định về tuyển dụng và quản lý viên chức", "status_flag": 1,
    })
    cites = ground_citations([], ["SERVICE.D4"], [doc],
                             contract_text="Hợp đồng làm việc với viên chức tại đơn vị sự nghiệp công lập")
    assert len(cites) == 1 and cites[0].evidence_path == "SERVICE.D4"


def test_strip_chunk_ref_keeps_doc_number():
    raw = "[20/2023/TT-BCT | 163444:C2.M1.D6.K2]: Làm thêm phải có đồng ý."
    assert "163444" not in strip_internal_refs(raw)
    assert "20/2023/TT-BCT" in strip_internal_refs(raw)


def test_does_not_split_inside_doc_number():
    raw = (
        "20/2023/TT-BCT: Phải có sự đồng ý của NLĐ. "
        "12/2022/TT-BCT: Quy định khác. "
        "145/2020/NĐ-CP: Giới hạn thời giờ làm thêm."
    )
    cites = citations_from_legal_basis_text(raw)
    titles = [c.title for c in cites]
    assert titles == ["20/2023/TT-BCT", "12/2022/TT-BCT", "145/2020/NĐ-CP"]
    assert "2" not in titles
    assert "0/2023/TT-BCT" not in titles
    assert "1" not in titles
    assert cites[0].summary.startswith("Phải có sự đồng ý")


def test_prefix_thong_tu_kept_intact():
    raw = "Thông tư 20/2023/TT-BCT: Đồng ý làm thêm giờ. Nghị định 145/2020/NĐ-CP: Giới hạn OT."
    cites = citations_from_legal_basis_text(raw)
    assert cites[0].title == "Thông tư 20/2023/TT-BCT"
    assert cites[1].title == "Nghị định 145/2020/NĐ-CP"


def test_llm_structured_title_summary():
    cites = citations_from_llm(
        [
            {
                "title": "Thông tư 20/2023/TT-BCT",
                "summary": "Tổ chức làm thêm phải có sự đồng ý của NLĐ.",
            },
            {
                "label": "Nghị định 145/2020/NĐ-CP",
                "points": ["Giới hạn thời giờ làm thêm."],
            },
        ]
    )
    assert len(cites) == 2
    assert cites[0].title == "Thông tư 20/2023/TT-BCT"
    assert "đồng ý" in cites[0].summary
    assert cites[1].title == "Nghị định 145/2020/NĐ-CP"


def test_resolve_prefers_llm_over_basis_text():
    cites = resolve_legal_citations(
        [{"title": "45/2019/QH14", "summary": "Bộ luật Lao động."}],
        "20/2023/TT-BCT: should be ignored when structured present",
    )
    assert len(cites) == 1
    assert cites[0].title == "45/2019/QH14"


def test_resolve_falls_back_to_basis_without_splitting():
    cites = resolve_legal_citations(
        None,
        "[20/2023/TT-BCT | 163444:C2.D1]: Đồng ý OT. [12/2022/TT-BCT | 1:C1]: Khác.",
    )
    titles = [c.title for c in cites]
    assert "20/2023/TT-BCT" in titles
    assert "12/2022/TT-BCT" in titles
    assert "2" not in titles
    assert "0/2023/TT-BCT" not in titles


def test_format_path_location_includes_chapter_section_article_clause_point():
    location = format_path_location("100_2015_QH13.C3.M2.D35.K1.a")
    assert location["location"] == "Chương 3 > Mục 2 > Điều 35 > Khoản 1 > Điểm a"
    assert location["article"] == "Điều 35"
    assert location["clause"] == "Khoản 1"
    assert location["point"] == "Điểm a"


def test_ground_citations_uses_retrieved_quote_and_path():
    docs = [
        {
            "page_content": "Điều 35.\n1. Người sử dụng lao động phải báo trước.",
            "metadata": {
                "path": "45_2019_QH14.C3.D35.K1",
                "doc_number": "45/2019/QH14",
                "title": "Bộ luật Lao động",
                "source_url": "https://vbpl.vn/van-ban/chi-tiet/bo-luat-lao-dong--45",
                "source_element_id": "article-35-id",
                "eff_flag": "Còn hiệu lực",
            },
        }
    ]
    citations = ground_citations(
        [{"title": "45/2019/QH14", "summary": "Báo trước"}],
        ["45_2019_QH14.C3.D35.K1"],
        docs,
    )
    assert len(citations) == 1
    assert citations[0].quote.startswith("Điều 35.")
    assert citations[0].location == "Chương 3 > Điều 35 > Khoản 1"
    assert citations[0].source_url.startswith("https://vbpl.vn/")
    assert "#article-35-id:~:text=" in citations[0].deep_link
    from urllib.parse import unquote
    assert "1. Người sử dụng lao động phải báo trước." in unquote(citations[0].deep_link)
    assert citations[0].source_element_id == "article-35-id"


def test_ground_citations_dedupes_sibling_points_and_drops_sector():
    docs = [
        {
            "page_content": "a) Phạt 1-2 triệu",
            "metadata": {
                "path": "nd12.D12.K2.a",
                "doc_number": "12/2022/NĐ-CP",
                "title": "Nghị định xử phạt lao động",
                "status_flag": 1,
                "eff_flag": "Còn hiệu lực",
            },
        },
        {
            "page_content": "b) Phạt 2-5 triệu",
            "metadata": {
                "path": "nd12.D12.K2.b",
                "doc_number": "12/2022/NĐ-CP",
                "title": "Nghị định xử phạt lao động",
                "status_flag": 1,
                "eff_flag": "Còn hiệu lực",
            },
        },
        {
            "page_content": "giúp việc gia đình",
            "metadata": {
                "path": "tt19.D10.K1.a",
                "doc_number": "19/2014/TT-BLĐTBXH",
                "title": "Thông tư hướng dẫn lao động là người giúp việc gia đình",
                "status_flag": 1,
                "eff_flag": "Còn hiệu lực",
                "eff_to": "2025-02-15",
            },
        },
    ]
    citations = ground_citations(
        None,
        ["nd12.D12.K2.a", "nd12.D12.K2.b", "tt19.D10.K1.a"],
        docs,
        contract_text="Thực tập sinh MLOps công ty công nghệ AI",
        as_of_date="15/07/2026",
    )
    assert len(citations) == 1
    assert citations[0].doc_number == "12/2022/NĐ-CP"
    assert "Còn hiệu lực" in citations[0].status


def test_extract_article_title_uses_heading_only():
    assert (
        extract_article_title("Điều 6. Làm thêm giờ\n2. Nội dung khoản rất dài.")
        == "Điều 6. Làm thêm giờ"
    )


def test_source_deep_link_falls_back_to_article_title_text():
    link = build_source_deep_link(
        "https://vbpl.vn/doc?tabs=toan-van", None, "Điều 6. Làm thêm giờ"
    )
    assert link == (
        "https://vbpl.vn/doc?tabs=toan-van"
        "#:~:text=%C4%90i%E1%BB%81u%206.%20L%C3%A0m%20th%C3%AAm%20gi%E1%BB%9D"
    )


def test_text_fragment_url_rejects_invalid_source():
    assert build_text_fragment_url("not-a-url", "Điều 1") is None


def test_source_deep_link_keeps_native_element_id_with_text_highlight():
    assert (
        build_source_deep_link("https://vbpl.vn/doc?tabs=toan-van", "abc-123", "Điều 1")
        == "https://vbpl.vn/doc?tabs=toan-van#abc-123:~:text=%C4%90i%E1%BB%81u%201"
    )


def test_source_deep_link_forces_full_text_tab():
    assert (
        build_source_deep_link("https://vbpl.vn/doc", "abc-123", "Điều 1")
        == "https://vbpl.vn/doc?tabs=toan-van#abc-123:~:text=%C4%90i%E1%BB%81u%201"
    )


def test_source_deep_link_scopes_clause_and_point_without_neighboring_provisions():
    from urllib.parse import unquote

    text = "Điều 98. Tiền lương\n1. Làm thêm giờ:\na) Ngày thường được trả 150%.\nb) Ngày nghỉ được trả 200%.\n2. Làm ban đêm."
    link = build_source_deep_link("https://vbpl.vn/doc?ItemID=45", "article98", text, evidence_path="law.D98.K1.a")
    decoded = unquote(link)
    assert decoded.endswith("#article98:~:text=a) Ngày thường được trả 150%.")
    assert "200%" not in decoded and "Làm ban đêm" not in decoded
    clause_link = unquote(build_source_deep_link("https://vbpl.vn/doc", None, text, evidence_path="law.D98.K1"))
    assert "text=1. Làm thêm giờ:,b) Ngày nghỉ được trả 200%." in clause_link


def test_source_deep_link_highlights_a_long_range_instead_of_a_truncated_prefix():
    from urllib.parse import unquote

    text = "1. Người lao động " + "được trả tiền lương " * 40 + "vào ngày đã thỏa thuận."
    link = build_source_deep_link("https://vbpl.vn/doc", None, text)
    selector = unquote(link.split(":~:text=")[1])
    start, end = selector.split(",", 1)
    assert text.startswith(start) and text.endswith(end)
    assert len(link) < 1800
    assert build_source_deep_link("https://vbpl.vn/doc", "article98", None).endswith("#article98")
    assert build_source_deep_link("javascript:alert(1)", "x", text) is None


def test_source_deep_link_encodes_fragment_delimiters_and_ignores_sibling_only_text():
    link = build_source_deep_link("https://vbpl.vn/doc", None, "Mức 1-2, mức 3")
    assert "1%2D2%2C" in link
    assert build_source_deep_link("https://vbpl.vn/doc", None, "2. Khoản khác", evidence_path="law.D98.K1") is None


def test_full_provision_link_keeps_the_end_even_when_display_quote_is_truncated():
    from urllib.parse import unquote
    from app.agents.legal_citations import build_provision

    text = "Điều 98. Tiền lương\n1. " + "Người lao động được trả lương. " * 70 + "Đây là câu kết thúc khoản này."
    provision = build_provision([(text, "law.D98.K1")], 1)
    assert provision["quote"].endswith("…")
    assert provision["source_quote"].endswith("Đây là câu kết thúc khoản này.")
    link = build_source_deep_link("https://vbpl.vn/doc", None, provision["source_quote"], evidence_path=provision["path"])
    assert unquote(link).endswith("Đây là câu kết thúc khoản này.")


def test_scope_header_lists_docs_once_and_keeps_scope_excerpt():
    from types import SimpleNamespace

    from app.agents.legal_citations import scope_header

    docs = [
        SimpleNamespace(page_content="Điều 43. Đối tượng áp dụng chế độ bảo hiểm\n2. NSDLĐ phải đóng bảo hiểm", metadata={"doc_number": "84/2015/QH13", "title": "Luật ATVSLĐ"}),
        SimpleNamespace(page_content="Điều 7. Khác", metadata={"doc_number": "84/2015/QH13", "title": "Luật ATVSLĐ"}),
    ]
    out = scope_header(docs, ["45/2019/QH14"])
    assert out.count("84/2015/QH13") == 1
    assert "[ngoài mục Căn cứ của HĐ]" in out and "Trích phạm vi: Điều 43." in out
    assert scope_header([]) == ""


def test_ungrounded_citation_titles_do_not_imply_high_confidence():
    from app.agents.legal_citations import evidence_confidence
    from app.schemas.contract import LegalCitation

    confidence, notes = evidence_confidence([LegalCitation(title="Điều 26 Bộ luật Lao động")], 0.95)
    assert confidence == 0.45
    assert "Không có căn cứ pháp lý đã xác minh trong kho." in notes


def test_grounded_normalized_quote_keeps_verified_confidence():
    from app.agents.legal_citations import evidence_confidence

    docs = [{"metadata": {
        "path": "139264.C3.M1.D17.K1", "doc_number": "45/2019/QH14",
        "title": "Bộ luật Lao động", "eff_from": "2021-01-01", "status_flag": 0,
    }, "page_content": "Điều 17. Hành vi không được làm\n1. Giữ bản chính giấy tờ tùy thân.\n2. Yêu cầu bảo đảm bằng tiền."}]
    citations = ground_citations([], ["139264.C3.M1.D17.K1"], docs, as_of_date="2026-12-01")
    assert len(citations) == 1
    assert "\n" not in citations[0].quote
    assert evidence_confidence(citations, 0.95) == (0.95, [])


def test_quote_from_another_clause_still_lowers_confidence():
    from app.agents.legal_citations import citation_issues
    from app.schemas.contract import LegalCitation

    cite = LegalCitation(title="Bộ luật Lao động", evidence_path="139264.C3.M1.D17.K1",
                         quote="Điều 17. Hành vi không được làm 2. Yêu cầu bảo đảm bằng tiền.")
    assert "quote không chứa nội dung khoản 1" in citation_issues(cite)


def test_merged_topic_anchor_exposes_and_grounds_actual_second_clause():
    from app.agents.legal_citations import evidence_confidence
    from app.vectorstore.retriever import format_legal_context
    from langchain_core.documents import Document

    first = "Điều 25. Thời gian thử việc\n1. Không quá 180 ngày với người quản lý."
    second = "Điều 25. Thời gian thử việc\n2. Không quá 60 ngày với công việc yêu cầu cao đẳng trở lên."
    docs = [Document(page_content=first + "\n" + second, metadata={
        "path": "139264.C3.M1.D25.K1", "doc_number": "45/2019/QH14",
        "title": "Bộ luật Lao động", "eff_from": "2021-01-01", "status_flag": 1,
        "role": "topic_anchor", "evidence_paths": ["139264.C3.M1.D25.K1", "139264.C3.M1.D25.K2"],
        "evidence_chunks": [(first, "139264.C3.M1.D25.K1"), (second, "139264.C3.M1.D25.K2")],
    })]
    assert "139264.C3.M1.D25.K2" in format_legal_context(docs)
    citations = ground_citations([], ["139264.C3.M1.D25.K2"], docs, as_of_date="2026-12-01")
    assert citations[0].clause == "Khoản 2"
    assert "60 ngày" in citations[0].quote
    assert "180 ngày" not in citations[0].quote
    assert evidence_confidence(citations, 0.95) == (0.95, [])
