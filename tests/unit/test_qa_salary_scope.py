import asyncio
import json

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver

from app.agents import qa_agent as qa
from app.agents import qa_evidence as evidence
from app.infrastructure.retrieval.query_rewrite import ground_qa_retrieval_query


QUESTION = "Tôi muốn thảo luận và tìm phương án sửa cho Điều 2. Tôi nên sửa lương thành bao nhiêu mới phù hợp>"
CLAUSE = ("Điều 2. Quyền và nghĩa vụ\nMức lương: 2.000.000 đồng/tháng.\n"
          "Thử việc 90 ngày. Không đóng bảo hiểm xã hội. Làm thêm giờ không trả lương. Phạt tiền.")
RAW = QUESTION + "\n\nTrích đoạn đính kèm:\n" + CLAUSE + "\nNhận xét: OLD_REPORT bảo hiểm và làm thêm giờ."
LAW = "Điều 90. Tiền lương\n1. Tiền lương do hai bên thỏa thuận, tuân theo mức tối thiểu vùng."
ANSWER = "Mức lương phải tuân theo mức tối thiểu vùng [L1]."
_real_checker = qa._grounding_feedback


@pytest.mark.parametrize("question", [QUESTION, "Tôi nên sửa ngày trả lương ở Điều 2 thành bao nhiêu?",
                                      "Tôi nên đổi mức đóng bảo hiểm ở Điều 2 thành bao nhiêu?"])
def test_replacement_value_search_does_not_expand_every_topic_in_referenced_clause(question):
    query = ground_qa_retrieval_query(question, [], [CLAUSE])
    assert "thành bao nhiêu" in query
    assert "Thử việc" not in query and "Phạt tiền" not in query
    assert "không trả lương" not in query


@pytest.mark.parametrize("date,available", [("2024-12-02", True), ("2026-12-15", True),
                                           ("2026-12-15", False)])
def test_wage_question_retrieves_dated_amounts_and_effectivity_from_corpus(monkeypatch, date, available):
    from datetime import date as Date
    from types import SimpleNamespace

    calls = []
    law = {"doc_id": "labor", "doc_num": "45/2019/QH14", "status_flag": 1, "eff_from": "2021-01-01"}
    wage_id = "historic-wage" if date.startswith("2024") else "current-wage"
    row = (wage_id, "synthetic-wage", "Nghị định quy định mức lương tối thiểu", "Nghị định", 1,
           "Còn hiệu lực", "2024-01-01", None, "2023-12-01", "https://example.org/wage")

    def title(name, as_of, limit):
        if name == "Bộ luật Lao động":
            return []
        assert name == "Nghị định quy định mức lương tối thiểu"
        assert as_of == Date.fromisoformat(date) and limit == 1
        return [row] if available else []

    def chunks(doc_id, regex, limit, **kwargs):
        import re
        number = int(re.search(r"D(\d+)", regex)[1])
        calls.append((doc_id, number, kwargs))
        return [(f"Điều {number}. Nguồn thử nghiệm {doc_id}.", f"{doc_id}.D{number}.K1")]

    monkeypatch.setattr(evidence, "resolve_labor_code_document", lambda *a: law)
    monkeypatch.setattr(evidence, "get_legal_docs", lambda: SimpleNamespace(find_rows_by_title=title))
    monkeypatch.setattr(evidence, "get_legal_chunks", lambda: SimpleNamespace(find_article_chunks=chunks))
    docs = evidence.augment_legal_evidence([], QUESTION, date, contract_context="Hợp đồng lao động")
    assert [d.metadata["article"] for d in docs] == ([90, 91, 3, 6] if available else [90, 91])
    assert all(doc_id == "labor" for doc_id, _, _ in calls[:2])
    if available:
        assert [doc_id for doc_id, _, _ in calls[2:]] == [wage_id, wage_id]
        assert all(kwargs["as_of_date"] == Date.fromisoformat(date) for _, _, kwargs in calls[2:])


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("verdict", ["accepted", "repaired", "failed"])
def test_report_salary_question_keeps_history_and_attachment_without_broadening_law(coverage_partition,
    monkeypatch, streaming, verdict, checker_review,
):
    checked, generated, saved = [], [], []
    previous = [HumanMessage(content=RAW), AIMessage(content=qa._GENERATION_FAILED_ANSWER)]

    def planner(query, provider, contract_docs, reference_attachment=""):
        assert "thành bao nhiêu" in query
        assert "Thử việc" not in query and "bảo hiểm" not in query and "làm thêm" not in query
        assert contract_docs[0].page_content == CLAUSE
        return {"instrument_names": ["Bộ luật Lao động"], "query": "mức lương tối thiểu vùng",
                "relevant_contract_clauses": ["2"]}

    def augment(docs, focus, *args, **kwargs):
        assert "sửa lương thành bao nhiêu" in focus
        assert "Thử việc" not in focus and "bảo hiểm" not in focus and "làm thêm" not in focus
        return docs

    async def model(_model, messages, **kwargs):
        if messages[0].content.startswith(qa.QA_GROUNDING_CHECK_PROMPT):
            payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0])
            checked.append(payload)
            supported = verdict == "accepted" or (verdict == "repaired" and len(checked) == 2)
            return json.dumps(checker_review({'contract_facts_supported': True, "supported": supported, "in_scope": True,
                               "issues": [] if supported else ["Kiểm lại mức lương theo nguồn."],
                               "provision_checks": coverage_partition([{"provision_id": "L1.1", "relevant": True, "covered": supported}]),
                               "legal_claims": [{"claim_id": "A1", "source_id": "L1", "provision_ids": ["L1.1"],
                                                 "comparison": "Giới hạn lương theo vùng khớp khoản 1."}]}, messages))
        generated.append(messages)
        assert qa.QA_DIRECT_LEGAL_SYSTEM_PROMPT in messages[0].content
        assert "Chỉ giải thích giá trị/giới hạn" in messages[-1].content
        assert "không tự mở rộng câu trả lời" in messages[-1].content
        assert "Ngữ cảnh báo cáo và phiên bản hiện tại" not in messages[-1].content
        assert "Thử việc 90 ngày" in messages[-1].content
        return json.dumps(checker_review({"answer": ANSWER, "needs_clarification": False,
                           "cited_clauses": ["2"], "cited_legal_sources": ["L1"], "proposals": []}, messages))

    async def save(_id, question, answer, clauses):
        saved.append(answer)

    monkeypatch.setattr(qa, "_compiled_graph", None)
    monkeypatch.setattr(qa, "get_checkpointer", lambda: MemorySaver())
    monkeypatch.setattr(qa, "_retrieve_contract_docs", lambda *a: [Document(
        page_content=CLAUSE, metadata={"clause_number": "2", "score": .95})])
    monkeypatch.setattr(qa, "_general_legal_query", planner)
    monkeypatch.setattr(qa, "retrieve_general_legal", lambda *a, **kw: [Document(
        page_content=LAW, metadata={"article": 90, "doc_number": "synthetic-labor",
                                   "evidence_chunks": [(LAW, "synthetic.D90.K1")]})])
    monkeypatch.setattr(qa, "augment_legal_evidence", augment)
    monkeypatch.setattr(qa, "augment_insurance_evidence", augment)
    monkeypatch.setattr(qa, "get_chat_model", lambda *a, **kw: object())
    monkeypatch.setattr(qa, "ainvoke_masked", model)
    monkeypatch.setattr(qa, "_grounding_feedback", _real_checker)
    monkeypatch.setattr(qa, "save_qa_memory", save)

    async def run():
        context = {"thread_id": "salary-scope", "version_id": "c:original",
                   "report_context": {"item": {"issue": "OLD_REPORT bảo hiểm và làm thêm giờ."}}}
        config = qa._qa_config(context["thread_id"])
        await qa._get_graph().aupdate_state(config, {"messages": previous})
        if streaming:
            frames = [frame async for frame in qa.stream_answer_events(RAW, "c", context=context)]
            assert all(frame.startswith("event: step\n") for frame in frames[:-1])
            assert frames[-1].startswith("event: error\n" if verdict == "failed" else "event: done\n")
        else:
            response = await qa.answer_question(RAW, "c", context=context)
            if verdict == "failed":
                assert response.answer == qa._GENERATION_FAILED_ANSWER
            else:
                assert response.answer.startswith(ANSWER.split("[L1]")[0])
        snapshot = await qa._get_graph().aget_state(config)
        messages = snapshot.values["messages"]
        assert [m.content for m in messages[:-2]] == [m.content for m in previous]
        assert messages[-2].content == RAW
        assert snapshot.values["generate_attempts"] == (1 if verdict == "accepted" else 2)
        if streaming and verdict != "failed":
            assert json.loads(frames[-1].split("data: ", 1)[1])["answer"] == messages[-1].content
        return messages[-1].content

    final_answer = asyncio.run(run())
    assert len(generated) == len(checked) == (1 if verdict == "accepted" else 2)
    assert saved == ([] if verdict == "failed" else [final_answer])
