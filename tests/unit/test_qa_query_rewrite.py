"""Unit tests for QA / legal query rewrite (follow-up + topic boost)."""

from langchain_core.messages import AIMessage, HumanMessage
import pytest

from app.agents.labor_red_flags import matching_law_blurbs
from app.infrastructure.retrieval.query_rewrite import (
    augment_qa_retrieval_query,
    expand_legal_topic_query,
    is_qa_followup,
    qa_followup_context,
)


def test_expand_pregnancy_termination_boosts_blld():
    q = "Điều 4 chấm dứt hợp đồng nếu thông báo mang thai — đúng luật không?"
    out = expand_legal_topic_query(q)
    assert "Bộ luật Lao động" in out
    assert "chấm dứt" in out.lower() or "mang thai" in out.lower()
    assert "cấm" in out.lower()


def test_augment_followup_does_not_keep_nghi_thai_san_conclusion():
    history = [
        HumanMessage(
            content="theo hợp đồng thì khi tôi có thai tôi có được nghỉ thai sản không?"
        ),
        AIMessage(
            content=(
                "Kết luận: Hợp đồng không quy định về việc Người lao động được nghỉ thai sản.\n"
                "Căn cứ:\n"
                "- [Điều 4] quy định NSDLĐ có quyền đơn phương chấm dứt nếu NLĐ thông báo mang thai."
            )
        ),
    ]
    q = "vậy thì có đúng luật không ?"
    out = augment_qa_retrieval_query(q, history)
    # Must not be dominated by "nghỉ thai sản" / BHXH leave framing
    assert "Kết luận" not in out
    assert "đúng luật" in out.lower() or "vậy thì" in out.lower()
    assert "mang thai" in out.lower() or "chấm dứt" in out.lower()
    assert "Bộ luật Lao động" in out
    assert "cấm" in out.lower() or "đơn phương" in out.lower()


def test_matching_blurbs_pregnancy_fire():
    text = (
        "Công ty có quyền đơn phương chấm dứt hợp đồng lao động ngay lập tức "
        "nếu NLĐ thông báo mang thai trong vòng 12 tháng."
    )
    blurbs = matching_law_blurbs(text)
    assert blurbs
    assert any("137" in b or "141" in b or "mang thai" in b.lower() for b in blurbs)


@pytest.mark.parametrize('question', [
    'trong hợp đồng có quy định gì về nghỉ đám cưới không? tôi buộc phải dùng ngày phép à?',
    'Tôi được nghỉ mấy ngày?',
    'Lương thử việc 70% có đúng luật không?',
    'Vậy tiền làm thêm giờ tính thế nào?',
    'Con tôi cưới thì quyền nghỉ thế nào?',
])
def test_new_question_is_independent_of_history(question):
    history = [HumanMessage(content='Công ty sa thải người mang thai?'),
               AIMessage(content='Điều 4: mang thai, BHXH, giấy tờ tùy thân.')]
    assert augment_qa_retrieval_query(question, history) == augment_qa_retrieval_query(question, [])


def test_followup_uses_only_latest_exchange():
    history = [HumanMessage(content='Giữ CCCD có được không?'), AIMessage(content='Điều 17.'),
               HumanMessage(content='Tôi bị sa thải vì mang thai.'), AIMessage(content='Điều 4 hợp đồng.')]
    out = augment_qa_retrieval_query('Vậy có đúng luật không?', history)
    assert 'mang thai' in out and 'CCCD' not in out and '17' not in out


@pytest.mark.parametrize('question', [
    'đóng tối ta bao nhiêu phần trăm',
    'đóng tối đa bao nhiêu phần trăm?',
    'Vậy đóng tối thiểu bao nhiêu %?',
    'mức đóng là bao nhiêu?',
    'bao nhiêu phần trăm?',
])
def test_rate_followup_keeps_insurance_from_user_question(question):
    previous = 'công ty phải đóng bảo hiểm bao nhiêu'
    history = [HumanMessage(content='Lương làm thêm giờ tính thế nào?'),
               AIMessage(content='OLD_TOPIC: làm thêm giờ.'),
               HumanMessage(content=previous + '\n\nTrích đoạn đính kèm:\nOLD_ATTACHMENT'),
               AIMessage(content='OLD_WRONG_ANSWER: tỷ lệ trái phiếu ngân hàng.')]
    assert is_qa_followup(question)
    assert qa_followup_context(question, history) == previous
    query = augment_qa_retrieval_query(question, history)
    assert previous in query and 'OLD_' not in query and 'làm thêm' not in query


@pytest.mark.parametrize('question', [
    'Đóng thuế thu nhập cá nhân bao nhiêu phần trăm?',
    'Vậy mức phạt đi muộn tối đa là bao nhiêu?',
    'Công ty phải đóng bảo hiểm bao nhiêu?',
])
def test_explicit_rate_question_does_not_inherit_another_topic(question):
    history = [HumanMessage(content='Công ty phải đóng bảo hiểm bao nhiêu?')]
    assert not is_qa_followup(question)
    assert qa_followup_context(question, history) == ''
    assert augment_qa_retrieval_query(question, history) == augment_qa_retrieval_query(question, [])


def test_rate_followup_without_history_does_not_invent_insurance():
    question = 'đóng tối đa bao nhiêu phần trăm?'
    assert qa_followup_context(question, []) == ''
    assert 'bảo hiểm' not in augment_qa_retrieval_query(question, [])


def test_rate_followup_keeps_topics_without_a_keyword_booster():
    previous = 'Quỹ đầu tư được mua trái phiếu với tỷ lệ nào'
    history = [HumanMessage(content=previous)]
    query = augment_qa_retrieval_query('bao nhiêu phần trăm?', history)
    assert 'Quỹ đầu tư' in query and 'trái phiếu' in query
    assert 'Bộ luật Lao động' not in query
