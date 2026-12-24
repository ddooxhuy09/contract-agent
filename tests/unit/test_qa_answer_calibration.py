"""Observed obligation/deadline overclaims must retry, without weakening grounded rules."""

import asyncio
import json

import pytest

from app.agents import qa_agent as qa
from app.agents.qa_evidence import topic_articles
from langchain_core.documents import Document


@pytest.mark.parametrize('question', [
    'Trước khi ký, tôi nên kiểm tra những nội dung chủ yếu nào? Nêu các nhóm nội dung bắt buộc, không cần chép nguyên điều luật.',
    'Hãy nêu những nội dung bắt buộc; không cần chép lại điều luật.',
    'Tôi cần danh mục nội dung bắt buộc. Không cần chép nguyên văn luật.',
    'Nội dung nào bắt buộc trong hợp đồng và cần kiểm tra trước khi ký?',
    'Hợp đồng phải ghi những nội dung chủ yếu nào?',
    'Các nội dung phải ghi trong hợp đồng gồm những gì?',
    'Liệt kê các nội dung phải nêu trong hợp đồng, không chép nguyên văn luật.',
])
def test_checklist_request_is_not_a_question_about_copying_procedures(question):
    assert not qa._asks_contract_writing_only(question)
    note = qa._focused_answer_note(question)
    assert 'Không lập danh sách bắt buộc ghi' not in note
    assert 'giữ câu chữ hiện tại' not in note


@pytest.mark.parametrize('question', [
    'Có bắt buộc ghi toàn bộ thủ tục kỷ luật vào hợp đồng không?',
    'Có bắt buộc phải nêu chi tiết thủ tục hòa giải trong hợp đồng không?',
    'Hợp đồng có phải chép lại toàn bộ điều luật không?',
    'Điều 5 không chép lại từng bước hòa giải có tự làm hợp đồng vi phạm không?',
])
def test_actual_question_about_copying_procedures_keeps_focused_scope(question):
    assert qa._asks_contract_writing_only(question)
    assert 'Không lập danh sách bắt buộc ghi' in qa._focused_answer_note(question)

LABOR = "Hợp đồng lao động; kỷ luật lao động theo pháp luật."


def test_unemployment_insurance_word_does_not_become_contract_writing_intent():
    question = ('Tôi muốn sửa Điều 3 thành: Người lao động thuộc đối tượng tham gia bảo hiểm '
                'xã hội bắt buộc, bảo hiểm y tế bắt buộc và bảo hiểm thất nghiệp. '
                'Kiểm tra bản sửa này, nêu rủi ro còn lại và căn cứ.')
    assert not qa._asks_contract_writing_only(question)
    answer = 'Căn cứ tiền lương đóng gồm khoản bổ sung trả thường xuyên. Cần đối chiếu các khoản theo nguồn, kể cả mốc 3 tháng.'
    assert not qa._answer_calibration_feedback(answer, LABOR, question)
    assert qa._asks_contract_writing_only('Có bắt buộc ghi thủ tục vào hợp đồng không?')


def test_referenced_clause_does_not_displace_question_intent_after_query_rewrite(
    monkeypatch,
):
    question = (
        "Điều 5 không chép lại từng bước hòa giải có tự làm hợp đồng vi phạm không?"
    )
    clause = "Điều 5. Tranh chấp được giải quyết theo pháp luật lao động."
    seen = {}
    monkeypatch.setattr(
        qa,
        "_retrieve_contract_docs",
        lambda *a: [Document(page_content=clause, metadata={"clause_number": "5"})],
    )
    monkeypatch.setattr(qa, "retrieve_legal", lambda *a, **k: [])

    def augment(docs, focus, *args, **kwargs):
        seen["focus"] = focus
        seen['contract_context'] = kwargs['contract_context']
        return docs

    async def no_memory(_):
        return ""

    monkeypatch.setattr(qa, "augment_legal_evidence", augment)
    monkeypatch.setattr(qa, "load_qa_memory", no_memory)
    asyncio.run(
        qa._retrieve_node(
            {
                **qa._qa_input(question, "owned", "standard"),
                "query": "Điều 5 giải quyết tranh chấp lao động",
            }
        )
    )
    assert question in seen["focus"] and clause not in seen["focus"]
    assert clause in seen['contract_context']
    assert topic_articles(seen["focus"])[:2] == (21, 188)
    assert topic_articles(
        "Hợp đồng có bắt buộc ghi đầy đủ thủ tục kỷ luật và quyền khiếu nại không?"
    )[:3] == (21, 122, 131)


@pytest.mark.parametrize(
    "answer",
    [
        "## Bắt buộc ghi trong hợp đồng\n- Tham chiếu Điều 122 về thủ tục kỷ luật.",
        "- Nội dung bắt buộc trong hợp đồng:\n  - Điều 3 phải tham chiếu thủ tục kỷ luật.",
        "Hợp đồng phải ghi đầy đủ thời hạn thông báo kỷ luật.",
        "Khi chấm dứt, cần báo trước thông thường 30 ngày hoặc theo thỏa thuận.",
        "Thời hạn báo trước mặc định là 30 ngày.",
        "Bản sửa không còn vi phạm pháp luật hiện hành.",
    ],
)
def test_observed_overclaims_are_not_accepted(answer):
    assert qa._answer_calibration_feedback(answer, LABOR)


@pytest.mark.parametrize(
    "answer",
    [
        "Không bắt buộc chép toàn bộ thủ tục vào hợp đồng. Nghĩa vụ thực hiện vẫn theo luật.",
        "## Nội dung bắt buộc ghi trong hợp đồng\n- Mức lương theo Điều 21.\n## Lưu ý khi thực hiện\n- Thực hiện thủ tục kỷ luật theo Điều 122.",
        "**Bắt buộc ghi trong hợp đồng**\n- Mức lương.\n**Lưu ý khi thực hiện**\n- Tuân thủ trình tự kỷ luật.",
        "- **Bắt buộc ghi trong hợp đồng**\n  - Mức lương.\n- **Lưu ý khi thực hiện**\n  - Tuân thủ thủ tục kỷ luật.",
        "Có thể cân nhắc bổ sung câu chữ về quy trình hòa giải để dễ thực hiện; đây là gợi ý tùy chọn.",
        "Không có một mốc báo trước thông thường 30 ngày áp dụng chung cho mọi trường hợp.",
        "Người lao động đơn phương chấm dứt hợp đồng xác định thời hạn 24 tháng: ít nhất 30 ngày, trừ trường hợp miễn báo trước/nghề đặc thù theo luật.",
        "Người lao động có hợp đồng xác định thời hạn 24 tháng thường phải báo trước ít nhất 30 ngày trong trường hợp thông thường theo Điều 35.",
        "Hai bên thỏa thuận chấm dứt, chọn ngày kết thúc sau 30 ngày hoặc theo thỏa thuận, khác đơn phương chấm dứt.",
        "Không được phạt tiền hoặc cắt lương thay kỷ luật ngay cả khi người lao động đồng ý.",
        "Chưa thể khẳng định bản sửa hoàn toàn hợp pháp từ các dữ kiện hiện có.",
        "> Nhận định sai cần bác bỏ: phải báo trước thông thường 30 ngày.\nKhông áp dụng một mốc chung.",
    ],
)
def test_qualified_answers_and_real_prohibitions_remain_allowed(answer):
    assert not qa._answer_calibration_feedback(answer, LABOR)


def test_nonlabor_contracts_do_not_receive_labor_specific_guard():
    assert not qa._answer_calibration_feedback(
        "Hợp đồng phải ghi quy trình khiếu nại.", "Hợp đồng bảo hiểm tài sản"
    )


def test_required_content_and_notice_intents_retrieve_the_right_statute_articles():
    assert 21 in topic_articles(
        "Điều 3 có bắt buộc phải ghi đầy đủ thủ tục kỷ luật trong hợp đồng không?"
    )
    articles = topic_articles(
        "Chưa xác định bên đơn phương chấm dứt. Có dùng chung báo trước 30 ngày không?"
    )
    assert articles[:2] == (35, 36)
    assert 21 not in topic_articles("Điều 3 có cấm phạt tiền không?")


def test_generate_retries_bad_claim_before_saving_the_answer(monkeypatch):
    calls = []

    class Model:
        async def ainvoke(self, messages):
            calls.append("\n".join(m.content for m in messages))
            text = (
                "Hợp đồng phải ghi đầy đủ quy trình kỷ luật."
                if len(calls) == 1
                else "Không bắt buộc chép toàn bộ thủ tục. Khi thực hiện vẫn phải tuân thủ pháp luật."
            )
            return type(
                "Response",
                (),
                {"content": json.dumps({"answer": text, "cited_clauses": []})},
            )()

    monkeypatch.setattr(qa, "get_chat_model", lambda *a, **k: Model())
    state = {
        **qa._qa_input("Có phải ghi đầy đủ thủ tục không?", "c", "groq"),
        "_contract_context": LABOR,
    }
    first = asyncio.run(qa._generate_node(state))
    assert (
        not first["_parse_ok"] and "messages" not in first and first["_answer_feedback"]
    )
    second = asyncio.run(qa._generate_node({**state, **first}))
    assert second["_parse_ok"] and "Bản nháp trước diễn đạt quá mức" in calls[1]
    assert (
        qa._route_after_generate(
            {**state, **first, "generate_attempts": qa._MAX_GENERATE_RETRIES}
        )
        == "finalize"
    )


def test_employee_notice_does_not_gain_an_unsupported_written_form_requirement():
    question = (
        "Tôi là người lao động, HĐ 24 tháng, muốn đơn phương chấm dứt theo Điều 35."
    )
    assert qa._answer_calibration_feedback(
        "Thông báo phải bằng văn bản và giao cho người sử dụng lao động.",
        LABOR,
        question,
    )
    assert not qa._answer_calibration_feedback(
        "Có thể cân nhắc thông báo bằng văn bản để lưu chứng cứ; đây là khuyến nghị thực hiện.",
        LABOR,
        question,
    )
    assert not qa._answer_calibration_feedback(
        "Người sử dụng lao động phải thông báo bằng văn bản theo căn cứ áp dụng.",
        LABOR,
        "Tôi là người sử dụng lao động.",
    )


def test_writing_only_question_does_not_gain_an_unasked_limitation_period():
    question = "Không chép lại từng bước hòa giải và thời hạn khiếu nại có tự làm hợp đồng vi phạm không?"
    assert qa._answer_calibration_feedback(
        "Có thể bổ sung thời hiệu yêu cầu giải quyết tranh chấp là 06 tháng vào hợp đồng.",
        LABOR,
        question,
    )
    assert not qa._answer_calibration_feedback(
        "Không bắt buộc chép toàn bộ thủ tục. Khi thực hiện vẫn phải đối chiếu đúng quy định áp dụng.",
        LABOR,
        question,
    )
    assert not qa._answer_calibration_feedback(
        "Thời hiệu yêu cầu hòa giải là 06 tháng theo Điều 190, tính theo điều kiện trong nguồn.",
        LABOR,
        "Thời hiệu yêu cầu hòa giải là bao lâu?",
    )
    assert 21 in topic_articles(question)
    assert not qa._answer_calibration_feedback(
        "Thời hiệu yêu cầu hòa giải là 06 tháng theo Điều 190, phải đối chiếu điều kiện áp dụng; không bắt buộc chép vào hợp đồng.",
        LABOR,
        question,
    )


def test_unknown_notice_case_cannot_gain_a_different_universal_deadline():
    question = "Chưa xác định bên đơn phương chấm dứt và loại hợp đồng. Dùng mốc chung 30 ngày được không?"
    assert qa._answer_calibration_feedback(
        "Nếu muốn một thời hạn chung thì phải chọn ít nhất 45 ngày.", LABOR, question
    )
    assert not qa._answer_calibration_feedback(
        "Không thể dùng mốc chung 30 ngày. Cần xác định bên chấm dứt, loại hợp đồng, căn cứ và ngoại lệ.",
        LABOR,
        question,
    )
    assert "Không lập bảng số ngày" in qa._focused_answer_note(question)


def test_employee_written_form_is_not_mandatory_when_word_order_changes():
    assert qa._answer_calibration_feedback(
        "Bạn phải thông báo bằng văn bản cho Bên A.",
        LABOR,
        "Tôi là người lao động, muốn đơn phương chấm dứt.",
    )


def test_focused_note_keeps_hypothetical_facts_separate_from_open_contract():
    note = qa._focused_answer_note(
        "Tình huống giả định: tôi là người sử dụng lao động, HĐ không xác định thời hạn."
    )
    assert "Không thay loại hợp đồng" in note
    assert "ba gạch đầu dòng" in qa._focused_answer_note(
        "Có bắt buộc ghi toàn bộ thủ tục không?"
    )


def test_unknown_notice_case_may_explain_law_with_conditions_without_selecting_a_common_deadline():
    q = "Chưa xác định bên đơn phương chấm dứt và loại hợp đồng. Có áp dụng chung 30 ngày được không?"
    answer = "Không có mốc chung. Ví dụ, người lao động đơn phương chấm dứt HĐ xác định thời hạn 24 tháng, không thuộc ngoại lệ: ít nhất 30 ngày theo Điều 35. Phải xác định dữ kiện trước khi áp dụng."
    assert not qa._answer_calibration_feedback(answer, LABOR, q)
    assert qa._answer_calibration_feedback(
        "HĐ từ 12 đến 36 tháng, như hợp đồng hiện tại, áp dụng 30 ngày.", LABOR, q
    )


@pytest.mark.parametrize(
    "answer",
    [
        "Các bên chỉ được thỏa thuận thời hạn dài hơn mức tối thiểu, không được giảm thời hạn.",
        "Đảm bảo mọi thỏa thuận không giảm thời hạn dưới mức tối thiểu của luật.",
    ],
)
def test_no_blanket_agreement_floor_is_invented(answer):
    assert qa._answer_calibration_feedback(
        answer, LABOR, "Có dùng chung mốc báo trước không?"
    )


def test_mutual_termination_and_a_specific_statutory_notice_obligation_are_distinct():
    assert not qa._answer_calibration_feedback(
        "Hai bên có thể thỏa thuận chấm dứt và xác định ngày kết thúc. Đây là trường hợp khác đơn phương chấm dứt.",
        LABOR,
    )
    assert not qa._answer_calibration_feedback(
        "Với điều kiện đã nêu, NLĐ có HĐ 24 tháng phải báo trước ít nhất 30 ngày theo Điều 35.",
        LABOR,
    )


def test_rejecting_an_unfounded_agreement_rule_is_allowed():
    assert not qa._answer_calibration_feedback(
        "Không thể suy ra quy tắc chung rằng các bên chỉ được thỏa thuận thời hạn dài hơn.",
        LABOR,
    )
    assert 34 in topic_articles(
        "Chưa biết bên chấm dứt; có thể báo trước 30 ngày hoặc theo thỏa thuận không?"
    )


def test_live_agreement_overclaim_is_rejected_even_across_bullets():
    question = (
        "Chưa xác định bên chấm dứt và loại hợp đồng. Có dùng chung một mốc không?"
    )
    answer = "Các bên có thể thỏa thuận thời hạn báo trước dài hơn mức tối thiểu.\n- Không được thỏa thuận thời hạn ngắn hơn mức tối thiểu."
    assert qa._answer_calibration_feedback(answer, LABOR, question)
    answer = "Các bên có thể thỏa thuận thời hạn báo trước dài hơn mức tối thiểu do luật cho phép, nhưng không được quy định thời hạn ngắn hơn."
    assert qa._answer_calibration_feedback(answer, LABOR, question)


def test_explanation_scope_does_not_disable_requested_drafting():
    assert not qa._focused_answer_note(
        "Tôi là người sử dụng lao động. Hãy soạn toàn văn Điều 5 về chấm dứt."
    )
    assert not qa._focused_answer_note(
        "Tôi là người lao động, đề xuất câu chữ báo trước khi chấm dứt."
    )


def test_employer_notice_cannot_invent_a_generic_serious_violation_ground():
    q = "Tôi là người sử dụng lao động, báo trước 45 ngày có tự động đủ để chấm dứt không?"
    assert qa._answer_calibration_feedback(
        "Điều 36 cho phép chấm dứt khi vi phạm nghiêm trọng.", LABOR, q
    )
    assert not qa._answer_calibration_feedback(
        "Không thể coi mọi vi phạm nghiêm trọng là căn cứ tại Điều 36.", LABOR, q
    )
    assert not qa._focused_answer_note(
        "Tôi là người sử dụng lao động, cần báo trước bao lâu khi chấm dứt vì lý do cụ thể?"
    )


@pytest.mark.parametrize(
    "answer",
    [
        "Người sử dụng lao động phải có căn cứ theo Điều 36 và thông báo trước ít nhất 45 ngày.",
        "Hai bên có thể thỏa thuận chấm dứt nhưng cần có thỏa thuận bằng văn bản.",
    ],
)
def test_notice_alone_question_does_not_gain_extra_form_or_unqualified_duties(answer):
    q = "Tôi là người sử dụng lao động, chỉ vì không muốn thuê tiếp, báo trước 45 ngày có tự động đủ không?"
    assert qa._answer_calibration_feedback(answer, LABOR, q)
    assert not qa._answer_calibration_feedback(
        "Báo trước 45 ngày không tự tạo quyền chấm dứt. Cần căn cứ và đáp ứng điều kiện tại Điều 36.",
        LABOR,
        q,
    )


def test_employer_with_a_stated_ground_is_not_assigned_the_no_reason_scenario():
    q = "Tôi là người sử dụng lao động, NLĐ thường xuyên không hoàn thành công việc theo tiêu chí hợp lệ, báo trước 45 ngày có đủ không?"
    assert not qa._focused_answer_note(q)
    assert not qa._answer_calibration_feedback(
        "Với căn cứ và điều kiện đã nêu của HĐ không xác định thời hạn, phải thông báo trước ít nhất 45 ngày.",
        LABOR,
        q,
    )
