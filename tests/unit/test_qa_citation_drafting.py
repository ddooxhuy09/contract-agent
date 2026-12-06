import asyncio
import json

import pytest
from langchain_core.documents import Document

from app.agents import qa_agent as qa
from app.agents.qa_evidence import topic_articles


def evidence(*articles, document="LABOR"):
    return [
        dict(
            article=n,
            doc_number=document,
            path=f"{document}.D{n}",
            quote=f"Điều {n}. Nội dung nguồn.",
            deep_link=f"https://example.org/{document}/{n}",
        )
        for n in articles
    ]


def test_drafting_discipline_grounds_does_not_drop_the_dismissal_provision():
    articles = topic_articles(
        "Soạn lại Điều 3 về kỷ luật: hình thức, căn cứ và thủ tục chỉ dẫn chiếu luật."
    )
    assert {122, 124, 125, 127} <= set(articles[:5])


def test_grouped_and_spaced_markers_preserve_each_cited_article():
    sources = evidence(21, 122, 131, 127, 124)
    verified, issues = [], []
    answer = qa._linked_legal_citations(
        "Thủ tục tại Điều 122, **124**, 127 và Điều 131 [ L2, L5; L4, L3 ].",
        sources,
        [],
        verified,
        issues,
    )
    assert not issues and "chưa xác minh" not in answer
    assert {s["article"] for s in verified} == {122, 124, 127, 131}
    assert "[ L" not in answer


def test_each_citation_uses_its_own_span_in_a_multi_article_line():
    sources = evidence(35, 36)
    verified, issues = [], []
    answer = qa._linked_legal_citations(
        "NLĐ: Điều 35 [L2]; NSDLĐ: Điều 36 [L1].", sources, [], verified, issues
    )
    assert not issues
    assert "Điều 35 [Đối chiếu nguồn 1]" in answer
    assert "Điều 36 [Đối chiếu nguồn 2]" in answer
    assert [s["article"] for s in verified] == [35, 36]


def test_citation_group_after_several_article_clauses_keeps_all_matching_sources():
    verified, issues = [], []
    answer = qa._linked_legal_citations(
        "Điều 35 (đối với NLĐ) và Điều 36 (đối với NSDLĐ) [L1][L2].",
        evidence(35, 36),
        [],
        verified,
        issues,
    )
    assert not issues and [s["article"] for s in verified] == [35, 36]
    assert "Đối chiếu nguồn 1" in answer and "Đối chiếu nguồn 2" in answer


def test_uncertain_or_foreign_citations_do_not_become_verified_sources():
    sources = [*evidence(138, document="A"), *evidence(187, document="B")]
    verified, issues = [], []
    answer = qa._linked_legal_citations(
        "Điều 187 [L1]. Nguồn khác [L99].", sources, ["L1"], verified, issues
    )
    assert issues and not verified
    assert "https://example.org/" not in answer


@pytest.mark.parametrize("role", ["topic_anchor", "retrieved"])
def test_selected_provisions_keep_their_exceptions_and_source_ids_in_context(
    monkeypatch, role
):
    docs = [
        Document(
            page_content="Điều 122. " + ("Thủ tục. " * 900) + "Ngoại lệ cuối Điều.",
            metadata={"role": role, "article": 122},
        ),
        Document(
            page_content="Điều 131. Quyền khiếu nại.",
            metadata={"role": role, "article": 131},
        ),
    ]
    monkeypatch.setattr(
        qa,
        "_retrieve_contract_docs",
        lambda *a: [
            Document(
                page_content="Điều 3. Kỷ luật lao động", metadata={"clause_number": "3"}
            )
        ],
    )
    monkeypatch.setattr(qa, "retrieve_legal", lambda *a, **k: [])
    monkeypatch.setattr(qa, "augment_legal_evidence", lambda *a, **k: docs)

    async def no_memory(_):
        return ""

    monkeypatch.setattr(qa, "load_qa_memory", no_memory)
    result = asyncio.run(
        qa._retrieve_node(
            qa._qa_input(
                "Điều 3 có bắt buộc ghi thủ tục kỷ luật không?", "c", "standard"
            )
        )
    )
    assert "Ngoại lệ cuối Điều." in result["_legal_context"]
    assert "[L2]" in result["_legal_context"]
    assert [s["article"] for s in result["_legal_evidence"]] == [122, 131]


def model(monkeypatch, outputs):
    calls = []

    class Model:
        async def ainvoke(self, messages):
            calls.append("\n".join(m.content for m in messages))
            result = outputs[min(len(calls) - 1, len(outputs) - 1)]
            return type("Response", (), {"content": json.dumps(result)})()

    monkeypatch.setattr(qa, "get_chat_model", lambda *a, **k: Model())
    return calls


def test_unresolved_citation_retries_before_saving_history(monkeypatch):
    calls = model(
        monkeypatch,
        [
            {"answer": "Điều 187 [L1].", "cited_legal_sources": ["L1"]},
            {"answer": "Điều 138 [L1].", "cited_legal_sources": ["L1"]},
        ],
    )
    state = {
        **qa._qa_input("Căn cứ nào áp dụng?", "c", "standard"),
        "_legal_evidence": evidence(138),
    }
    first = asyncio.run(qa._generate_node(state))
    assert not first["_parse_ok"] and "messages" not in first
    assert "Sửa trích dẫn" in first["_answer_feedback"]
    second = asyncio.run(qa._generate_node({**state, **first}))
    assert second["_parse_ok"] and len(calls) == 2
    assert second["messages"][0].additional_kwargs["legal_sources"][0]["article"] == 138


QUESTION = "Hãy soạn toàn văn Điều 3, giữ cấm phạt tiền; các thủ tục còn lại chỉ dẫn chiếu luật."
SHORT = "Điều 3. Kỷ luật lao động\nKhông áp dụng phạt tiền, cắt lương thay kỷ luật. Hình thức và thủ tục kỷ luật thực hiện theo pháp luật lao động."


def draft(answer, wording):
    return {
        "answer": answer,
        "proposals": [
            {"kind": "replace", "clause_number": "3", "revised_text": wording}
        ],
        "cited_clauses": ["3"],
        "cited_legal_sources": [],
    }


@pytest.mark.parametrize(
    "bad",
    [
        draft(SHORT, SHORT),
        draft("Giữ điều cấm.", SHORT + " (tham chiếu: L1)"),
        draft("Giữ điều cấm.", SHORT + " [L1]"),
        draft(
            "Giữ điều cấm.", SHORT + " Các bước bao gồm: chứng minh lỗi, ghi biên bản."
        ),
        draft("Giữ điều cấm.", SHORT + " (khiển trách, cách chức)."),
    ],
)
def test_draft_retries_duplication_source_codes_and_unrequested_detail(
    monkeypatch, bad
):
    calls = model(
        monkeypatch,
        [
            bad,
            draft(
                "Giữ điều cấm và dẫn chiếu thủ tục; câu chữ nằm trong thẻ đề xuất.",
                SHORT,
            ),
        ],
    )
    state = {
        **qa._qa_input(QUESTION, "c", "standard", context={"version_id": "v"}),
        "_valid_clause_numbers": ["3"],
    }
    first = asyncio.run(qa._generate_node(state))
    assert (
        not first["_parse_ok"]
        and "messages" not in first
        and first["_collaboration_feedback"]
    )
    second = asyncio.run(qa._generate_node({**state, **first}))
    assert second["_parse_ok"] and len(calls) == 2
    assert (
        second["messages"][0].additional_kwargs["proposals"][0]["revised_text"] == SHORT
    )
    assert SHORT not in second["messages"][0].content


def test_explicit_request_for_detail_and_real_product_codes_are_allowed(monkeypatch):
    wording = "Điều 3. Hàng hóa\nMã hàng L1 bao gồm: một sản phẩm và tài liệu."
    model(monkeypatch, [draft("Đã làm rõ hàng hóa trong đề xuất.", wording)])
    state = {
        **qa._qa_input(
            "Hãy soạn Điều 3; không chỉ dẫn chiếu, cần liệt kê chi tiết hàng L1.",
            "c",
            "standard",
            context={"version_id": "v"},
        ),
        "_valid_clause_numbers": ["3"],
    }
    assert asyncio.run(qa._generate_node(state))["_parse_ok"]


def test_negated_reference_only_request_allows_a_quantity_from_the_source(monkeypatch):
    wording = "Điều 3. Hình thức kỷ luật gồm kéo dài thời hạn nâng lương không quá 06 tháng theo pháp luật."
    model(monkeypatch, [draft("Nêu chi tiết hình thức theo nguồn đã có.", wording)])
    state = {
        **qa._qa_input(
            "Hãy soạn Điều 3. Không chỉ dẫn chiếu: nêu chi tiết, không tự đặt ngưỡng số.",
            "c",
            "standard",
            context={"version_id": "v"},
        ),
        "_valid_clause_numbers": ["3"],
        "_legal_context": "Điều 124: kéo dài thời hạn nâng lương không quá 06 tháng.",
    }
    assert asyncio.run(qa._generate_node(state))["_parse_ok"]


def test_citation_and_draft_failures_are_reported_in_the_same_retry(monkeypatch):
    wording = SHORT + " [L1]"
    bad = draft(wording + "\nCăn cứ Điều 999 [L1].", wording)
    model(monkeypatch, [bad])
    state = {
        **qa._qa_input(QUESTION, "c", "standard", context={"version_id": "v"}),
        "_legal_evidence": evidence(127),
    }
    result = asyncio.run(qa._generate_node(state))
    assert not result["_parse_ok"] and "messages" not in result
    assert "Sửa trích dẫn" in result["_collaboration_feedback"]
    assert "bỏ mã nguồn" in result["_collaboration_feedback"]
    assert "lặp toàn văn" in result["_collaboration_feedback"]


def test_review_does_not_infer_lost_binding_force_from_reference_to_law(monkeypatch):
    question = "Tôi muốn sửa Điều 3 thành: Hình thức và thủ tục thực hiện theo quy định của Bộ luật Lao động. Kiểm tra bản sửa."
    bad = {
        "answer": "Mất tính ràng buộc vì chỉ dẫn chiếu luật mà không liệt kê thủ tục.",
        "proposals": [],
    }
    good = {
        "answer": "Chưa thấy mâu thuẫn trong phạm vi nguồn đã đối chiếu; vẫn phải tuân thủ điều kiện và ngoại lệ khi thực hiện. Không phải chép toàn bộ luật vào hợp đồng.",
        "proposals": [],
    }
    calls = model(monkeypatch, [bad, good])
    state = {
        **qa._qa_input(
            question, "c", "standard", context={"version_id": "v", "review_only": True}
        ),
        "_contract_context": "Hợp đồng lao động",
        "_revision_context": question,
    }
    first = asyncio.run(qa._generate_node(state))
    assert not first["_parse_ok"] and "messages" not in first
    second = asyncio.run(qa._generate_node({**state, **first}))
    assert second["_parse_ok"] and "Phạm vi kiểm tra chính câu chữ đã chọn" in calls[-1]
    assert not qa._answer_calibration_feedback(
        "Không thể suy ra mất tính ràng buộc chỉ vì không liệt kê thủ tục.",
        "Hợp đồng lao động",
        question,
    )


def test_slash_source_markers_observed_in_live_review_become_checked_links():
    verified, issues = [], []
    answer = qa._linked_legal_citations(
        "Cấm theo Điều 127/L1; thủ tục theo Điều 122/L2.",
        evidence(127, 122),
        [],
        verified,
        issues,
    )
    assert not issues and [s["article"] for s in verified] == [127, 122]
    assert "Điều 127 [Đối chiếu nguồn 1]" in answer
    assert "Điều 122 [Đối chiếu nguồn 2]" in answer
    assert "/L1" not in answer and "/L2" not in answer
