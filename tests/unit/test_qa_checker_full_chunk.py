from app.agents.qa_evidence import provision_chunks
from app.agents.qa_agent import _draft_check_schema
from app.agents import qa_agent as qa
from langchain_core.documents import Document
import asyncio
import json


def test_article_stored_as_first_clause_keeps_later_clauses_for_checker():
    text = (
        "Luật thử nghiệm\nĐiều 6. Nguyên tắc\n1. Quy tắc một.\n"
        "2. Quy tắc hai:\na) Điều kiện.\nb) Ngoại lệ.\n"
        "3. Quy tắc ba.\nĐiều 7. Ngoài phạm vi"
    )
    parts = provision_chunks(text, "law.D6.K1")
    assert [path for _, path in parts] == ["law.D6.K1", "law.D6.K2", "law.D6.K3"]
    assert parts[2][0] == "3. Quy tắc ba."
    assert "Ngoại lệ" in parts[1][0]
    assert not any("Điều 7" in value for value, _ in parts)
    provisions = {f"L1.{i}": {"source_id": "L1", "path": path, "text": value}
                  for i, (value, path) in enumerate(parts, 1)}
    schema = _draft_check_schema({"A1": "Quy tắc ba [L1]."}, provisions, require_coverage=True)
    assert set(schema["properties"]["provision_checks"]["required"]) == set(provisions)
    coverage = {key: "covered" for key in provisions}
    assert qa._decode_provision_checks(coverage, provisions)["covered"] == list(provisions)


def test_existing_clause_and_its_conditions_are_preserved():
    text = "Điều 6. Quyền\n2. Được hưởng khi:\na) Đã đăng ký.\nb) Đủ điều kiện."
    assert provision_chunks(text, "law.D6.K2") == [(text, "law.D6.K2")]
    text = "3. Nội dung phần ba.\n4. Nội dung phần bốn."
    assert [path for _, path in provision_chunks(text, "law.D6.K3.a")] == ["law.D6.K3", "law.D6.K4"]


def test_retrieval_gives_checker_each_clause_and_independent_shared_lead(monkeypatch):
    text = ("Luật thử nghiệm\nĐiều 6. Điều kiện\n1. Quy định chung.\n"
            "2. Được hưởng khi:\na) Đã đăng ký.\nb) Đủ điều kiện.\n3. Ngoại lệ.")
    doc = Document(page_content=text, metadata={"doc_number": "SYNTHETIC", "article": 6,
                   "path": "law.D6.K1", "evidence_chunks": [(text, "law.D6.K1")]})
    monkeypatch.setattr(qa, "_retrieve_contract_docs", lambda *a: [])
    monkeypatch.setattr(qa, "_general_legal_query", lambda *a: {})
    monkeypatch.setattr(qa, "retrieve_legal", lambda *a, **k: [doc])
    monkeypatch.setattr(qa, "complete_legal_articles", lambda docs, *a: docs)
    monkeypatch.setattr(qa, "augment_legal_evidence", lambda docs, *a, **k: docs)
    monkeypatch.setattr(qa, "augment_insurance_evidence", lambda docs, *a: docs)
    monkeypatch.setattr(qa, "matching_law_blurbs", lambda *a: [])
    state = qa._qa_input("Điều kiện hưởng quyền lợi này là gì?", "chunk-test", "standard")
    parts = asyncio.run(qa._retrieve_sources(state))["_legal_provisions"]
    assert set(parts) == {"L1.1", "L1.2", "L1.3", "L1.2.lead"}
    assert parts["L1.3"]["text"] == "3. Ngoại lệ."
    assert parts["L1.2.lead"]["text"] == "2. Được hưởng khi:"


def test_repair_reconsiders_conclusion_and_still_requires_checker(monkeypatch, checker_review):
    state = qa._qa_input("Chọn phương án phù hợp với nguồn?", "repair-test", "standard")
    state["_answer_feedback"] = "Kết luận có thêm nghĩa vụ không có trong nguồn."
    state["_rejected_draft"] = {"answer": "Phương án gần nhất."}
    state["_legal_context"] = "[L1] Quy tắc được xác minh."
    async def generate(model, messages):
        text = "\n".join(m.content for m in messages)
        assert "không chọn phương án gần nhất" in text
        assert "Kết luận có thêm nghĩa vụ" in text
        return json.dumps(checker_review({"answer": "Chưa có căn cứ xác nhận phương án.", "needs_clarification": False}, messages))
    async def reject(*args):
        return "Vẫn thiếu căn cứ cho phần kết luận."
    monkeypatch.setattr(qa, "get_chat_model", lambda *a, **k: object())
    monkeypatch.setattr(qa, "ainvoke_masked", generate)
    monkeypatch.setattr(qa, "_grounding_feedback", reject)
    result = asyncio.run(qa._generate_node(state))
    assert result["_parse_ok"] is False
    assert "messages" not in result


def test_named_article_binding_requires_unique_declared_source_and_excludes_contract():
    evidence = [{"article": 107}, {"article": 108}]
    draft = {"answer": "Theo Điều 108, trường hợp đặc biệt.", "cited_legal_sources": ["L1", "L2"]}
    result = qa._bind_named_legal_citations(draft, evidence)
    assert result["answer"] == "Theo Điều 108 [L2], trường hợp đặc biệt."
    assert draft["answer"] == "Theo Điều 108, trường hợp đặc biệt."
    assert qa._bind_named_legal_citations(draft, evidence, ["108"]) == draft
    assert qa._bind_named_legal_citations({**draft, "cited_legal_sources": ["L1"]}, evidence)["answer"] == draft["answer"]
    assert qa._bind_named_legal_citations(draft, [{"article": 108}, {"article": 108}]) == draft
    inline = {**draft, "answer": "Điều 108 [L1]"}
    assert qa._bind_named_legal_citations(inline, evidence) == inline


def test_literal_source_cross_reference_keeps_citing_provision_and_rejects_invention():
    evidence = [{"article": 41, "doc_number": "SYNTHETIC", "quote": "Thực hiện theo quy định tại Điều 40.",
                 "path": "law.D41.K2", "deep_link": "https://example.test"}]
    context = "[L1] Điều 41. Thực hiện theo quy định tại Điều 40."
    issues = []
    qa._linked_legal_citations("Thực hiện theo quy định tại Điều 40 [L1].",
                              evidence, ["L1"], issues=issues, legal_context=context)
    assert not issues
    issues = []
    qa._linked_legal_citations("Thực hiện theo quy định tại Điều 39 [L1].",
                              evidence, ["L1"], issues=issues, legal_context=context)
    assert issues
    issues = []
    qa._linked_legal_citations("Điều 40 cho phép thực hiện [L1].",
                              evidence, ["L1"], issues=issues, legal_context=context)
    assert issues
