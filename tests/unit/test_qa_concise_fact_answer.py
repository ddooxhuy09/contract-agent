import pytest

from app.agents.qa_agent import _focused_answer_note


@pytest.mark.parametrize('question', [
    'Thời hạn là bao nhiêu ngày kể từ ngày nhận thông báo?',
    'Thời gian chờ là bao nhiêu tháng tính từ ngày có quyết định?',
])
def test_single_value_answer_keeps_necessary_conditions_without_repeating_the_question(question):
    note = _focused_answer_note(question)
    assert 'Câu này chỉ tra một giá trị' in note
    assert 'điều kiện hoặc ngoại lệ làm thay đổi giá trị' in note
    assert 'không đoán con số' in note


@pytest.mark.parametrize('question', [
    'Được nghỉ bao nhiêu tháng tính từ ngày sinh và trợ cấp được tính thế nào?',
    'Bao nhiêu ngày tính từ ngày nhận đơn? Cần kiểm tra giấy tờ gì?',
    'Bao nhiêu ngày kể từ khi nhận đơn?\nA. Một\nB. Hai\nC. Ba\nD. Bốn',
    'Phải báo trước bao nhiêu ngày?',
])
def test_multiple_issues_choices_and_missing_anchor_do_not_force_a_single_value(question):
    assert 'Câu này chỉ tra một giá trị' not in _focused_answer_note(question)


def test_multi_issue_situation_stays_complete_while_avoiding_repetition():
    note = _focused_answer_note('Tôi có thể yêu cầu gì và cần kiểm tra giấy tờ nào?')
    assert 'Trả lời tình huống bằng các ý ngắn' in note
    assert 'không bỏ ý để đạt độ ngắn' in note


def test_true_false_statement_does_not_become_a_situation_checklist():
    note = _focused_answer_note('Công ty cần kiểm tra giấy tờ trước khi ký, đúng hay sai?')
    assert 'Trả lời tình huống bằng các ý ngắn' not in note


def test_vague_training_payments_are_explained_from_sources_without_a_blanket_repayment_rule():
    note = _focused_answer_note('Tôi phải kiểm tra gì về phí đào tạo và các chế độ đã nhận?')
    assert 'như tiền lương và khoản đóng bảo hiểm nếu nguồn có liệt kê' in note
    assert 'không coi mọi khoản đã nhận đều phải hoàn trả' in note


def test_remaining_conditions_question_does_not_repeat_given_facts_or_conflate_past_with_current_status():
    note = _focused_answer_note('Tôi đã thực hiện bước đầu, còn phải lưu ý điều kiện nào?')
    assert "Không lập mục 'điều kiện đã rõ'" in note
    assert 'Phân biệt lịch sử tích lũy với trạng thái tại thời điểm xét' in note
    assert 'không bỏ mốc, đơn vị hay ngoại lệ trọng yếu' in note
