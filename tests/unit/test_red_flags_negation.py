"""RED_FLAG_NEGATION_CHECK on: the scan skips negated matches («không giữ bản gốc…») but keeps real violations.
Off (default): legacy scan for other rules; paper retention, OT, wage fines,
pregnancy and deposits still respect explicit prohibitions."""

import pytest

from app.agents.labor_red_flags import _FLAGS, _violates, check_labor_red_flags, revise_clause_text
from app.core.settings import get_settings

BY_KEY = {f.key: f for f in _FLAGS}


@pytest.fixture
def negation_on(monkeypatch):
    monkeypatch.setattr(get_settings(), "red_flag_negation_check", True)


@pytest.fixture
def negation_off(monkeypatch):
    monkeypatch.setattr(get_settings(), "red_flag_negation_check", False)


def _contract(clause: str) -> str:
    return ("HỢP ĐỒNG LAO ĐỘNG\n\nĐiều 1. Công việc\n1.1. Chuyên viên kinh doanh, làm việc tại Hà Nội.\n\n"
            f"Điều 2. Nội dung kiểm tra\n{clause}\n\nĐiều 3. Chung\n3.1. Lập thành 02 bản.\n")


def _keys(text: str) -> set[str]:
    return {f.key for item in check_labor_red_flags(text, None) for f in (item.findings or [])}


@pytest.mark.parametrize("key, text", [
    ("retain_id_papers", "Công ty không giữ bản gốc CCCD của NLĐ."),
    ("no_bhxh", "Công ty không được thỏa thuận không đóng BHXH với NLĐ."),
    ("fine_deduct_wage", "Công ty không áp dụng hình thức kỷ luật phạt tiền."),
    ("ot_unpaid", "Công ty nghiêm cấm mọi hành vi không trả lương làm thêm giờ."),
    ("terminate_pregnancy", "Công ty không được đơn phương chấm dứt hợp đồng vì NLĐ mang thai."),
])
def test_negated_match_is_not_a_violation(negation_on, key, text):
    assert not _violates(BY_KEY[key], text)
    assert key not in _keys(_contract(f"2.1. {text}"))


@pytest.mark.parametrize("key, text", [
    ("retain_id_papers", "NLĐ bàn giao bản gốc Căn cước công dân cho Công ty giữ."),
    ("no_bhxh", "Công ty không đóng BHXH cho NLĐ."),
    ("fine_deduct_wage", "Hình thức kỷ luật phạt tiền, khấu trừ trực tiếp vào tiền lương."),
    ("ban_lawsuit", "NLĐ không được khởi kiện ra Tòa án."),
])
def test_real_violation_still_fires(negation_on, key, text):
    assert _violates(BY_KEY[key], text)
    assert key in _keys(_contract(f"2.1. {text}"))


def test_negation_in_an_earlier_sentence_does_not_hide_a_violation(negation_on):
    text = "Công ty không thu tiền cọc.\nCông ty giữ bản gốc CCCD của NLĐ."
    assert "retain_id_papers" in _keys(_contract(f"2.1. {text}"))


def test_only_the_violating_sentence_is_reported_and_rewritten(negation_on):
    clause = "2.1. Công ty không giữ bản gốc bằng cấp của NLĐ. 2.2. Công ty không đóng BHXH cho NLĐ."
    items = [i for i in check_labor_red_flags(_contract(clause), None)]
    assert {f.key for i in items for f in i.findings} == {"no_bhxh"}
    violated = " ".join(v for i in items for f in i.findings for v in [f.violated_text or ""])
    assert "không đóng BHXH" in violated and "bản gốc" not in violated
    revised = revise_clause_text(clause, ["no_bhxh", "retain_id_papers"])
    assert revised is not None and "Công ty không giữ bản gốc bằng cấp của NLĐ" in revised and "không đóng BHXH" not in revised


def test_default_is_off():
    assert get_settings().red_flag_negation_check is False


@pytest.mark.parametrize("key, text", [
    ("retain_id_papers", "Công ty không giữ bản gốc CCCD của NLĐ."),

])
def test_paper_prohibition_is_respected_even_with_legacy_scan(negation_off, key, text):
    assert key not in _keys(_contract(f"2.1. {text}"))


def test_off_keeps_real_violations_and_the_unbounded_window(negation_off):
    assert "retain_id_papers" in _keys(_contract("2.1. Công ty giữ bản gốc CCCD của NLĐ."))
    # original `_violates` window ignores sentence boundaries: a «không» 20 chars back still counts
    assert not _violates(BY_KEY["retain_id_papers"], "Công ty không thu.\nCông ty giữ bản gốc CCCD")


def test_wage_fine_prohibition_is_not_reflagged_after_edit_even_with_legacy_scan(negation_off):
    assert 'fine_deduct_wage' not in _keys(_contract('Không được quy định phạt tiền hoặc khấu trừ tiền lương thay cho kỷ luật.'))
    assert 'fine_deduct_wage' in _keys(_contract('Không áp dụng hình thức kỷ luật phạt tiền. Công ty vẫn phạt tiền và khấu trừ lương nếu đi muộn.'))


@pytest.mark.parametrize('text', [
    'Các hình thức phạt tiền, cắt lương hoặc khấu trừ tiền lương thay cho kỷ luật là nghiêm cấm theo Điều 127 khoản 2.',
    'Phạt tiền và khấu trừ lương là hành vi bị cấm.',
])
def test_wage_fine_suffix_prohibition_is_not_reported_as_a_violation(negation_off,text):
    assert 'fine_deduct_wage' not in _keys(_contract(text))


def test_wage_fine_prohibition_does_not_hide_a_contrary_commitment(negation_off):
    text='Phạt tiền và khấu trừ lương bị cấm nhưng công ty vẫn áp dụng hình thức kỷ luật phạt tiền.'
    assert 'fine_deduct_wage' in _keys(_contract(text))
