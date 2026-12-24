"""Question scope must not turn retrieval supplements into unrelated employment rules."""
import asyncio

import pytest
from langchain_core.documents import Document

from app.agents import qa_agent as qa
from app.agents.qa_evidence import topic_articles
from app.domain.entities.search import RetrievedChunk
from app.vectorstore import retriever


@pytest.mark.parametrize("question", [
    "Viên chức được nghỉ không hưởng lương không?",
    "Công chức có được nghỉ phép năm không?",
    "Hôn nhân chấm dứt khi vợ hoặc chồng chết đúng không?",
    "BHXH bắt buộc: nghỉ việc chăm con ốm được hưởng bao nhiêu ngày?",
    "Người tham gia BHYT được hưởng quyền lợi khám chữa bệnh thế nào?",
    "Đã đủ điều kiện hưởng trợ cấp BHTN, phải thông báo tìm việc thế nào?",
])
def test_general_question_does_not_add_unasked_labor_topics(question):
    assert topic_articles(question, general_question=True) == ()


@pytest.mark.parametrize("question,required", [
    ("Tôi có HĐLĐ, nghỉ việc đã báo trước; công ty giữ lương và yêu cầu bàn giao.", {35, 48, 5}),
    ("Viên chức và người lao động theo Bộ luật Lao động được nghỉ phép năm thế nào?", {113}),
    ("Tôi hưởng BHXH nhưng công ty sa thải, chấm dứt HĐLĐ khi mang thai.", {35, 48}),
    ("Công ty phải đóng BHXH cho người lao động theo HĐLĐ thế nào?", {168}),
    ("HĐLĐ thuộc nhóm đóng BHXH thông thường, phần đóng hằng tháng là bao nhiêu?", {168}),
    ("Khấu trừ lương bồi thường sau các khoản BHXH, BHYT, BHTN có giới hạn không?", {102}),
    ("Hợp đồng 24 tháng hết hạn, nhân viên vẫn làm việc. Hợp đồng chuyển thành loại nào?", {20}),
    ("Người lao động nghỉ phép năm để chăm con được hưởng BHXH thế nào?", {113}),
    ("Nhân viên đang nuôi con nhỏ, công ty yêu cầu làm thêm giờ.", {98, 107}),
    ("Nhân viên ly hôn muốn nghỉ phép năm.", {113}),
])
def test_general_scope_keeps_employment_rights_and_cross_regime_questions(question, required):
    assert required <= set(topic_articles(question, general_question=True))


def test_contract_topic_selection_keeps_its_existing_scope():
    assert 168 in topic_articles("HĐLĐ: bảo hiểm BHXH và BHYT")
    assert {35, 48} <= set(topic_articles("Nghỉ việc và bàn giao"))


def test_independent_statutory_recovery_respects_named_employment_regime(monkeypatch):
    class Docs:
        def find_rows_by_title(self, *args):
            return [("verified",)]

    class Search:
        def search(self, query, **kwargs):
            if kwargs.get("doc_ids"):
                return [RetrievedChunk(content="Nguồn đã resolve", metadata={"doc_id": "verified"})]
            return [RetrievedChunk(content=name, metadata={"doc_id": name, "title": name}) for name in (
                "Luật Viên chức", "Luật Cán bộ, công chức",
                "Luật sửa đổi Luật Cán bộ, công chức và Luật Viên chức", "Luật Bảo hiểm xã hội")]

    monkeypatch.setattr(retriever, "get_legal_docs", lambda: Docs())
    monkeypatch.setattr(retriever, "get_legal_search", lambda: Search())
    monkeypatch.setattr(retriever, "get_legal_chunks", lambda: None)
    result = retriever.retrieve_general_legal("Quyền của viên chức", ["Luật Viên chức"], "2026-01-15")
    titles = {d.metadata.get("title") for d in result}
    assert "Luật Cán bộ, công chức" not in titles
    assert {"Luật Viên chức", "Luật sửa đổi Luật Cán bộ, công chức và Luật Viên chức", "Luật Bảo hiểm xã hội"} <= titles
    both = retriever.retrieve_general_legal("So sánh công chức và viên chức", ["Luật Viên chức"], "2026-01-15")
    assert "Luật Cán bộ, công chức" in {d.metadata.get("title") for d in both}


def test_general_augmentation_ignores_choice_topics_and_article_numbers(monkeypatch):
    question = ("Theo Điều 44 Luật Bảo hiểm xã hội, nghỉ chăm con ốm bao nhiêu ngày?\n"
                "A. Theo Điều 168 Bộ luật Lao động\nB. Sa thải và bàn giao\n"
                "C. Khấu trừ tiền lương\nD. Thử việc")
    captured = {}
    source = Document(page_content="Điều 44. Nguồn đầy đủ.", metadata={"score": .9})
    monkeypatch.setattr(qa, "_retrieve_contract_docs", lambda *a: [])
    monkeypatch.setattr(qa, "_general_legal_query", lambda *a: {"instrument_names": ["Luật Bảo hiểm xã hội"], "query": "chăm con ốm"})

    def search(query, names, date, **kwargs):
        captured.update(search=query, requested=kwargs.get("requested_articles"))
        return [source]

    def augment(docs, focus, date, **kwargs):
        captured.update(focus=focus, topics=kwargs.get("articles"))
        return docs

    monkeypatch.setattr(qa, "retrieve_general_legal", search)
    monkeypatch.setattr(qa, "complete_legal_articles", lambda docs, date: docs)
    monkeypatch.setattr(qa, "augment_legal_evidence", augment)
    monkeypatch.setattr(qa, "augment_insurance_evidence", lambda docs, *a: docs)
    state = qa._qa_input(question, "no-contract", "vilao", "2026-12-15")
    result = asyncio.run(qa._retrieve_sources(state))
    assert captured["requested"] == (44,)
    assert "Thử việc" not in captured["focus"]
    assert captured["topics"] == ()
    assert state["messages"][-1].content == question
    assert result["_has_context"] and len(result["_legal_evidence"]) == 1
