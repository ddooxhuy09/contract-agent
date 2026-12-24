from app.agents.qa_agent import _calendar_facts, _focused_answer_note


def test_calendar_can_compute_yearless_natural_dates_without_inventing_a_receipt():
    facts = _calendar_facts("Phán quyết ngày 2 tháng 8, gửi yêu cầu ngày 17 tháng 8.",
                            "Trong thời hạn 30 ngày, kể từ ngày nhận được yêu cầu.")
    assert "17/8 làm mốc: +30 ngày = 16/09" in facts
    assert "chưa xác nhận ngày nhận" in facts
    assert "Thứ" not in facts and "Chủ nhật" not in facts


def test_yearless_arithmetic_does_not_guess_leap_year_or_source_duration():
    assert "+30" not in _calendar_facts("Nộp ngày 31/1.", "Thời hạn 30 ngày.")
    assert "+30" not in _calendar_facts("Nộp ngày 31/4.", "Thời hạn 30 ngày.")
    assert "+30" not in _calendar_facts("Nộp ngày 12/6.")
    assert "Phép cộng" not in _calendar_facts("Nộp ngày 12/6/2024.", "Thời hạn 30 ngày.")


def test_handover_note_is_scoped_to_termination_and_retains_legal_conditions():
    note = _focused_answer_note("Tôi thôi việc và công ty yêu cầu bàn giao. Tôi có thể yêu cầu gì?")
    assert "phối hợp bàn giao hợp lý" in note
    assert "hợp đồng hoặc nội quy hợp pháp" in note
    assert "tự tạo thời hạn" in note
    assert "phối hợp bàn giao hợp lý" not in _focused_answer_note("Tôi nghỉ phép một tuần, bàn giao công việc thế nào?")


def test_multiple_choice_note_requires_scenario_support_for_every_option_part():
    note = _focused_answer_note("Trong vụ việc này cơ quan thực hiện quyền gì?\nA. Một.\nB. Hai.\nC. Ba.\nD. Bốn.")
    assert "gán thêm hành vi không có" in note
    assert "giải quyết một vụ việc" in note


def test_binary_note_keeps_stated_facts_without_forcing_a_label():
    note = _focused_answer_note("Trong các dữ kiện đã cho, nhận định này đúng hay sai?")
    assert "không tự thêm tình tiết" in note and "không đoán nhãn" in note
    assert "không đoán nhãn" not in _focused_answer_note("Quyền của các bên trong tình huống này là gì?")
