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
        "NLĐ: Điều 35 [L1]; NSDLĐ: Điều 36 [L2].", sources, [], verified, issues
    )
    assert not issues
    assert "Điều 35 [Đối chiếu nguồn 1]" in answer
    assert "Điều 36 [Đối chiếu nguồn 2]" in answer
    assert [s["article"] for s in verified] == [35, 36]


@pytest.mark.parametrize('answer,sources', [
    ('NLĐ: Điều 35 [L2]; NSDLĐ: Điều 36 [L1].', evidence(35, 36)),
    ('Nội dung thử việc gồm các điểm a, b, c khoản 1 Điều 21 [L2].', evidence(21, 24)),
])
def test_source_mismatch_requires_repair_instead_of_silently_changing_source(answer, sources):
    verified, issues = [], []
    linked = qa._linked_legal_citations(answer, sources, [], verified, issues)
    assert issues and 'nêu rõ cả Điều chứa quy định' in issues[0]
    assert not verified
    assert 'Đối chiếu nguồn' not in linked


def test_explicit_cross_reference_preserves_the_actual_governing_source():
    verified, issues = [], []
    linked = qa._linked_legal_citations(
        'Khoản 2 Điều 24 quy định nội dung thử việc gồm các điểm của khoản 1 Điều 21 [L2].',
        evidence(21, 24), ['L2'], verified, issues,
    )
    assert not issues
    assert [source['article'] for source in verified] == [24]
    assert '[Đối chiếu nguồn 2]' in linked
    assert '[Đối chiếu nguồn 1]' not in linked


@pytest.mark.parametrize('reference,valid', [
    ('các điểm a, b, c, đ, g và h khoản 1 Điều 21', True),
    ('các điểm a, b, c, đ, g và h khoản 1 Điều 31', False),
    ('các điểm a, b, c, đ, g và h khoản 2 Điều 21', False),
    ('các điểm a, b và k khoản 1 Điều 21', False),
    ('Điều 21', False),
])
def test_structured_reference_requires_the_exact_points_clause_and_article_in_its_source(reference, valid):
    sources = evidence(21, 24)
    context = ('[L1] Điều 21. Các nội dung chủ yếu.\n'
               '[L2] Điều 24. Thử việc\n2. Nội dung chủ yếu gồm thời gian thử việc và nội dung quy định '
               'tại các điểm a, b, c, đ, g và h khoản 1 Điều 21 của Bộ luật này.')
    verified, issues = [], []
    linked = qa._linked_legal_citations('Nội dung thử việc gồm ' + reference + ' [L2].',
                                       sources, ['L2'], verified, issues, legal_context=context)
    assert bool(issues) is not valid
    assert [source['article'] for source in verified] == ([24] if valid else [])
    if valid:
        assert '[Đối chiếu nguồn 2]' in linked and '[Đối chiếu nguồn 1]' not in linked


@pytest.mark.parametrize('separator', ['. ', '; ', ' và '])
def test_prose_citation_does_not_borrow_later_claim_article_numbers(separator):
    sources = evidence(17, 40, 62)
    verified, issues = [], []
    answer = qa._linked_legal_citations(
        'Giữ bản chính giấy tờ là hành vi bị cấm [L1]' + separator
        + 'Khoản bồi thường cần đối chiếu Điều 40 và Điều 62 [L2][L3].',
        sources, ['L1', 'L2', 'L3'], verified, issues,
    )
    assert not issues and [s['article'] for s in verified] == [17, 40, 62]
    assert 'Giữ bản chính giấy tờ là hành vi bị cấm [Đối chiếu nguồn 1]' in answer


def test_source_marker_before_article_still_checks_the_immediate_article():
    issues = []
    qa._linked_legal_citations('[L1]: Điều 17. Cấm giữ giấy tờ.', evidence(17), issues=issues)
    assert not issues
    qa._linked_legal_citations('[L1]: Điều 62. Nội dung khác.', evidence(17), issues=issues)
    assert issues


def test_noncompliance_cross_references_keep_the_source_that_defines_them():
    sources = evidence(39, 35, 37)
    sources[0]["quote"] = (
        "Điều 39. Đơn phương chấm dứt hợp đồng lao động trái pháp luật là trường hợp "
        "chấm dứt hợp đồng lao động không đúng quy định tại các điều 35, 36 và 37 của Bộ luật này."
    )
    verified, issues = [], []
    answer = qa._linked_legal_citations(
        "Bên B có quyền đơn phương chấm dứt [L2], và việc chấm dứt không đúng các điều "
        "35, 36, 37 bị coi là trái pháp luật [L1]. Bên A không được chấm dứt khi mang thai [L3].",
        sources, ["L1", "L2", "L3"], verified, issues, contract_articles={"1", "2", "3", "4"},
    )
    assert not issues and {source["article"] for source in verified} == {35, 37, 39}
    assert "trái pháp luật [Đối chiếu nguồn 1]" in answer


@pytest.mark.parametrize("claim", [
    "Không đúng các điều 35, 36, 38 là trái pháp luật [L1].",
    "Áp dụng Điều 35, 36 và 37 [L1].",
])
def test_cross_references_do_not_allow_other_numbers_or_direct_article_citations(claim):
    sources = evidence(39)
    sources[0]["quote"] = "Điều 39. Chấm dứt không đúng quy định tại các điều 35, 36 và 37."
    issues, verified = [], []
    qa._linked_legal_citations(claim, sources, ["L1"], verified, issues)
    assert issues and not verified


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
    assert first['_rejected_draft']['answer'] == 'Điều 187 [L1].'
    second = asyncio.run(qa._generate_node({**state, **first}))
    assert second["_parse_ok"] and len(calls) == 2
    assert 'Bản nháp bị từ chối cần sửa' in calls[-1] and 'Điều 187 [L1].' in calls[-1]
    assert second["messages"][0].additional_kwargs["legal_sources"][0]["article"] == 138
    assert qa._qa_input('Câu mới', 'c', 'standard')['_rejected_draft'] is None


def test_cross_reference_repair_keeps_checker_and_published_source_identical(monkeypatch):
    outputs = [
        {'answer': 'Nội dung thử việc gồm các điểm tại khoản 1 Điều 21 [L2].', 'cited_legal_sources': ['L2']},
        {'answer': 'Khoản 2 Điều 24 quy định nội dung thử việc gồm các điểm tại khoản 1 Điều 21 [L2].', 'cited_legal_sources': ['L2']},
    ]
    calls = model(monkeypatch, outputs)
    checked = []

    async def checker(result, state, *args):
        checked.append(result)
        return ''

    monkeypatch.setattr(qa, '_grounding_feedback', checker)
    state = {**qa._qa_input('Nội dung thử việc gồm gì?', 'c', 'standard'),
             '_legal_evidence': evidence(21, 24)}
    first = asyncio.run(qa._generate_node(state))
    assert not first['_parse_ok'] and not checked and 'messages' not in first
    second = asyncio.run(qa._generate_node({**state, **first}))
    assert second['_parse_ok'] and second['generate_attempts'] == 2
    message = second['messages'][0]
    assert len(calls) == 2 and checked == [outputs[1] | {'proposals': []}]
    assert [source['article'] for source in message.additional_kwargs['legal_sources']] == [24]
    assert '[Đối chiếu nguồn 2]' in message.content and '[Đối chiếu nguồn 1]' not in message.content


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


@pytest.mark.parametrize('inline', [False, True])
def test_amended_article_keeps_the_amending_source_instead_of_the_old_article(inline):
    sources = [*evidence(13, document='ORIGINAL'), *evidence(1, document='AMENDMENT')]
    context = ('[L1] [ORIGINAL | Điều 13] Điều 13. Nội dung cũ.\n\n'
               '[L2] [AMENDMENT | Điều 1] Điều 1. Sửa đổi, bổ sung một số điều\n'
               '11. Sửa đổi, bổ sung Điều 13 như sau:\n'
               '"Điều 13. Nội dung mới theo luật giả lập."')
    answer = 'Nội dung mới tại Điều 13' + (' [L2].' if inline else '.')
    verified, issues = [], []
    linked = qa._linked_legal_citations(
        answer, sources, ['L2'], verified, issues, legal_context=context,
    )
    assert not issues
    assert [source['doc_number'] for source in verified] == ['AMENDMENT']
    assert 'chưa xác minh' not in linked
    if inline:
        assert 'https://example.org/AMENDMENT/1' in linked


def test_an_article_merely_mentioned_by_another_source_is_still_rejected():
    issues, verified = [], []
    qa._linked_legal_citations(
        'Áp dụng Điều 13 [L1].', evidence(1), ['L1'], verified, issues,
        legal_context='[L1] Điều 1. Thực hiện theo Điều 13.\n2. Điều 13 được dẫn chiếu.',
    )
    assert issues and not verified


@pytest.mark.parametrize('placeholder', ['', '...', '…', '**...**'])
def test_placeholder_answer_retries_before_calling_the_grounding_checker(monkeypatch, caplog, placeholder):
    caplog.set_level('INFO', logger='contractlens')
    rejected = {'answer': placeholder, 'proposals': []}
    calls = model(monkeypatch, [rejected,
                               {'answer': 'Chưa đủ nguồn để xác định mức đóng.', 'proposals': []}])
    checked = []

    async def checker(*args):
        checked.append(args)
        return ''

    monkeypatch.setattr(qa, '_grounding_feedback', checker)
    state = qa._qa_input('Công ty đóng bảo hiểm bao nhiêu?', 'c', 'standard',
                         context={'version_id': 'v'})
    first = asyncio.run(qa._generate_node(state))
    assert not first['_parse_ok'] and 'messages' not in first
    assert first['_rejected_draft'] == rejected
    assert first['_answer_feedback'] and not checked
    assert any('reason=empty_answer' in record.message and 'attempt=1' in record.message
               for record in caplog.records)
    second = asyncio.run(qa._generate_node({**state, **first}))
    assert second['_parse_ok'] and len(checked) == 1
    assert json.dumps(rejected, ensure_ascii=False) in calls[-1]
    assert any('QA draft accepted' in record.message and 'attempt=2' in record.message
               for record in caplog.records)


def test_exhausted_draft_logs_flags_without_contract_feedback(monkeypatch, caplog):
    caplog.set_level('INFO', logger='contractlens')
    state = {**qa._qa_input('Câu hỏi', 'c', 'standard', context={'thread_id': 'test-thread'}),
             'generate_attempts': 2, '_answer_feedback': 'PRIVATE_CONTRACT_TEXT'}
    result = asyncio.run(qa._finalize_node(state))
    assert result['messages'][0].content == qa._GENERATION_FAILED_ANSWER
    assert 'reason=retry_budget_exhausted' in caplog.text
    assert 'thread=test-thread' in caplog.text and 'answer_feedback=True' in caplog.text
    assert 'PRIVATE_CONTRACT_TEXT' not in caplog.text
