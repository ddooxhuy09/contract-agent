import pytest
from langchain_core.documents import Document

from app.agents.legal_citations import trim_to_provision
from app.agents.qa_evidence import complete_legal_articles


@pytest.mark.parametrize(
    "title", ["Luật Viên chức", "BỘ LUẬT DÂN SỰ", "**Luật Du lịch**"]
)
def test_document_title_does_not_hide_first_article(title):
    text = f"{title}\nĐiều 6. Nguyên tắc\n1. Nội dung thứ nhất.\n2. Nội dung thứ hai.\n## Điều 7. Không thuộc nguồn"
    result = trim_to_provision(text, max_chars=12000)
    assert "Điều 6." in result and "2. Nội dung thứ hai." in result
    assert "Điều 7" not in result
    assert "2. Nội dung thứ hai." not in trim_to_provision(text, 1)


@pytest.mark.parametrize(
    "prefix", ["1. Nội dung đang xét.", "Nội dung tiếp nối của khoản trước."]
)
def test_heading_after_provision_body_is_still_excluded(prefix):
    assert trim_to_provision(prefix + "\nĐiều 7. Nguồn khác") == prefix


def test_hydrated_article_retains_all_clauses_below_statute_title(monkeypatch):
    chunks = [
        (
            "Luật Viên chức\nĐiều 6. Nguyên tắc\n1. Nguyên tắc một.\nĐiều 7. Khác",
            "law.D6.K1",
        ),
        ("Luật Viên chức\nĐiều 6. Nguyên tắc\n2. Nguyên tắc hai.", "law.D6.K2"),
    ]

    class Repo:
        def find_article_chunks(self, doc_id, pattern, limit):
            assert (doc_id, pattern, limit) == ("law", r"\.D6(\.|$)", 64)
            return chunks

    monkeypatch.setattr("app.agents.qa_evidence.get_legal_chunks", lambda: Repo())
    doc = Document(
        page_content="Luật Viên chức", metadata={"doc_id": "law", "path": "law.D6.K1"}
    )
    result = complete_legal_articles([doc])[0]
    assert "1. Nguyên tắc một." in result.page_content
    assert "2. Nguyên tắc hai." in result.page_content
    assert "Điều 7" not in result.page_content
    assert result.metadata["evidence_chunks"] == chunks
