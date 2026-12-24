from app.agents import qa_agent as qa
from app.agents.qa_evidence import topic_articles
from app.agents import qa_evidence as evidence
from app.vectorstore import retriever
from langchain_core.documents import Document
import pytest


def test_retrieval_uses_mc_stem_without_changing_answerer_input():
    question = "Nội dung của hồ sơ đăng ký là gì?\nA. Phương án nhiễu.\nB. Phương án hai.\nC. Phương án ba.\nD. Phương án bốn."
    assert qa._legal_search_question(question) == "Nội dung của hồ sơ đăng ký là gì?"
    state = qa._qa_input(question, "stem-test", "standard")
    assert state["messages"][0].content == question
    normal = "Công ty A. yêu cầu bản sửa.\nB. Nội dung tiếp."
    assert qa._legal_search_question(normal) == normal


def test_working_time_retrieval_includes_weekly_rest():
    assert 111 in topic_articles("Thời giờ làm việc 7 giờ mỗi ngày được tính thế nào?")
    assert 105 in topic_articles("Thời giờ làm việc 7 giờ mỗi ngày được tính thế nào?")


@pytest.mark.parametrize("question,expected", [
    ("Thỏa thuận có thời hạn một ngày, bắt đầu ngày 8/3/2025 được tính thế nào?", [145, 147, 148]),
    ("Thỏa thuận có thời hạn một ngày, bắt đầu vào đầu tháng, kết thúc khi nào?", [145, 147, 148]),
    ("Hồ sơ đề nghị công nhận có thời hạn 20 ngày từ 8/3/2025?", []),
    ("Thỏa thuận chấm dứt hợp đồng lao động, thời hạn nộp hồ sơ BHTN là 3 tháng?", []),
])
def test_time_expansion_requires_civil_context_not_only_a_date(monkeypatch, question, expected):
    class Docs:
        def find_rows_by_title(self, name, as_of):
            return [("civil", "91/2015/QH13", "Bộ luật Dân sự", "Luật",
                     None, None, None, None, None, "https://example.test")]
    class Search:
        def search(self, *a, **k):
            return []
    class Chunks:
        def find_article_chunks(self, doc_id, pattern, limit, **kwargs):
            import re
            number = int(re.search(r"D(\d+)", pattern)[1])
            return [(f"Điều {number}. Nguồn thực.", f"civil.D{number}.K1")]
    monkeypatch.setattr(retriever, "get_legal_docs", lambda: Docs())
    monkeypatch.setattr(retriever, "get_legal_search", lambda: Search())
    monkeypatch.setattr(retriever, "get_legal_chunks", lambda: Chunks())
    docs = retriever.retrieve_general_legal(question, ["Bộ luật Dân sự"], "2026-01-15")
    assert [d.metadata["article"] for d in docs] == expected


@pytest.mark.parametrize("available", [True, False])
@pytest.mark.parametrize("preserve", [True, False])
def test_current_consolidation_does_not_depend_on_planner_hits(monkeypatch, available, preserve):
    base = {"doc_id": "base", "doc_num": "45/2019/QH14", "status_flag": 1}
    calls = []

    class Docs:
        def find_rows_by_title(self, name, as_of, limit):
            calls.append((name, as_of.isoformat(), limit))
            return [("current", "SYNTHETIC/VBHN", "Văn bản hợp nhất hợp nhất Bộ luật Lao động",
                     "Văn bản hợp nhất", 1, None, "2026-01-01", None, "2026-01-01", "https://example.test")] if available else []

    class Chunks:
        def find_article_chunks(self, doc_id, pattern, limit, **kwargs):
            import re
            number = re.search(r"D(\d+)", pattern)[1]
            return [(f"Điều {number}. " + ("Đã sửa đổi." if doc_id == "current" else "Bản gốc."), f"{doc_id}.D{number}.K1")]

    monkeypatch.setattr(evidence, "resolve_labor_code_document", lambda date: base)
    monkeypatch.setattr(evidence, "get_legal_docs", lambda: Docs())
    monkeypatch.setattr(evidence, "get_legal_chunks", lambda: Chunks())
    old = Document(page_content="Điều 106. Bản gốc.", metadata={"doc_number": "45/2019/QH14", "path": "base.D106.K1"})
    other = Document(page_content="Nguồn khác.", metadata={"doc_number": "OTHER", "path": "other.D1.K1"})
    result = evidence.augment_legal_evidence([old, other], "HĐLĐ", "2026-12-15", articles=(105,), preserve_retrieved=preserve)
    assert calls == [("Bộ luật Lao động", "2026-12-15", 1)]
    assert len(result) == (3 if preserve else 2 if available else 1)
    if preserve:
        assert result[-1] is other
    assert result[0].metadata["doc_number"] == ("SYNTHETIC/VBHN" if available else "45/2019/QH14")
    assert ("Đã sửa đổi." in result[0].page_content) == available
    if available:
        assert result[1].metadata["article"] == 106
        assert result[1].metadata["doc_number"] == "SYNTHETIC/VBHN"
        assert "Đã sửa đổi." in result[1].page_content


def test_handover_duties_are_not_skipped_when_annual_leave_is_also_requested(monkeypatch):
    import re
    law = {"doc_id": "law", "doc_num": "45/2019/QH14", "status_flag": 1}

    class Chunks:
        def find_article_chunks(self, doc_id, pattern, limit, **kwargs):
            number = int(re.search(r"D(\d+)", pattern)[1])
            return [(f"Điều {number}. Nghĩa vụ.", f"law.D{number}.K1")]

    monkeypatch.setattr(evidence, "resolve_labor_code_document", lambda date: law)
    monkeypatch.setattr(evidence, "get_legal_docs", lambda: None)
    monkeypatch.setattr(evidence, "get_legal_chunks", lambda: Chunks())
    result = evidence.augment_legal_evidence([], "NLĐ bàn giao và thanh toán phép năm", "2026-12-15", articles=(113,), preserve_retrieved=True)
    assert [doc.metadata["article"] for doc in result] == [113, 4, 15, 5]
