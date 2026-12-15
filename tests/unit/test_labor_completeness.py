"""Labor contract completeness (Điều 21) + job-context extraction."""

from pathlib import Path

import pytest

from app.agents.labor_completeness import (
    check_labor_completeness,
    extract_job_context,
    field_is_covered,
    is_labor_contract,
    missing_mandatory_fields,
)
from app.core.dates import parse_as_of
from app.schemas.contract import ContractAnalysis

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "demo_contracts" / "CÔNG TY CỔ PHẦN CÔNG NGHỆ TƯƠNG LAI_SAI.md"


def test_parse_as_of_formats():
    assert parse_as_of("2026-07-15").isoformat() == "2026-07-15"
    assert parse_as_of("15/07/2026").isoformat() == "2026-07-15"


def test_sample_is_labor_contract():
    text = SAMPLE.read_text(encoding="utf-8")
    assert is_labor_contract(ContractAnalysis(contract_id="x", contract_type="Hợp đồng lao động"), text)


def test_sample_missing_mandatory_fields():
    text = SAMPLE.read_text(encoding="utf-8")
    missing_keys = {f.key for f in missing_mandatory_fields(text)}
    assert "employer_identity" not in missing_keys
    assert "term" not in missing_keys
    # Partly present is reported as such (name + DOB + CCCD but no giới tính; đơn vị but no địa điểm)
    assert {"job_and_workplace", "wage", "working_hours_rest"} <= missing_keys
    # SAI: NLĐ thiếu nơi cư trú / địa chỉ hiện tại
    assert "employee_residence" in missing_keys
    assert "pay_raise" in missing_keys
    assert "ppe" not in missing_keys  # AI research job: «không áp dụng», not a gap


def test_employee_residence_not_satisfied_by_employer_address():
    """Bare 'Địa chỉ:' của công ty không được tính là nơi cư trú NLĐ."""
    from app.agents.labor_completeness import _MANDATORY

    res = next(f for f in _MANDATORY if f.key == "employee_residence")
    text = (
        "Hợp đồng lao động. Người sử dụng lao động: Công ty A. "
        "Địa chỉ: 1 Nguyễn Huệ, Q1. Người lao động: Nguyễn Văn B. "
        "Ngày sinh: 01/01/1990. Số CCCD: 001."
    )
    assert not field_is_covered(text, res)
    text_ok = text + " Nơi cư trú: 2 Lê Lợi, Q1, TP.HCM."
    assert field_is_covered(text_ok, res)
    text_ok2 = text + " Địa chỉ hiện tại: 3 Hai Bà Trưng, Q1."
    assert field_is_covered(text_ok2, res)


def test_sample_job_context_is_tech_not_oil():
    text = SAMPLE.read_text(encoding="utf-8")
    ctx = extract_job_context(text).lower()
    assert "ai" in ctx or "mlops" in ctx or "công nghệ" in ctx
    assert "dầu khí" not in ctx
    assert "quân đội" not in ctx


def test_context_preserves_stated_salary_and_applicability_without_absorbing_next_clause():
    text = ('Điều 1. Bối cảnh\nNhân viên làm việc bình thường, 32 tuổi. '
            'Lương công việc là 45.000.000 đồng/tháng, làm đủ 12 tháng.\n'
            'Điều 2. Tiền lương thử việc\nLương thử việc là 40.000.000 đồng/tháng.')
    ctx = extract_job_context(text)
    assert '45.000.000' in ctx and '32 tuổi' in ctx and 'đủ 12 tháng' in ctx
    assert '40.000.000' not in ctx


def test_context_fallback_handles_applicability_facts_in_a_later_article():
    from app.schemas.contract import Clause
    analysis = ContractAnalysis(contract_id='x', clauses=[
        Clause(clause_number='7', title='Điều kiện áp dụng', summary='Nhân viên làm việc ngoài hải đảo.')])
    assert 'ngoài hải đảo' in extract_job_context('Văn bản không có tiêu đề Điều 1.', analysis)


def test_completeness_emits_risk_item():
    text = SAMPLE.read_text(encoding="utf-8")
    risks = check_labor_completeness(
        text,
        ContractAnalysis(contract_id="sai", contract_type="Hợp đồng lao động"),
        as_of_date="15/07/2026",
    )
    assert len(risks) == 1
    assert risks[0].severity == "warning"
    assert "Điều 21" in (risks[0].legal_basis or "")
    assert risks[0].reasons
    assert any("cư trú" in r.lower() or "địa chỉ" in r.lower() for r in (risks[0].reasons or []))
    assert "địa chỉ" in (risks[0].title or "").lower() or "cư trú" in (risks[0].title or "").lower()
    assert any("địa chỉ" in t.lower() or "cư trú" in t.lower() for t in (risks[0].summary_topics or []))


def test_wage_requires_payment_form_or_schedule():
    # Salary alone without payment form/schedule → still missing wage bucket's 2nd group
    thin = "Hợp đồng lao động. Mức lương: 10.000.000 đồng."
    from app.agents.labor_completeness import _MANDATORY

    wage = next(f for f in _MANDATORY if f.key == "wage")
    assert not field_is_covered(thin, wage)


class _Docs:
    def __init__(self, row=None, error=None):
        self.row, self.error, self.calls = row, error, []

    def find_labor_code_row(self, as_of, statuses):
        self.calls.append((as_of, statuses))
        if self.error:
            raise self.error
        return self.row


class _Chunks:
    def __init__(self, rows, error=None):
        self.rows, self.error, self.calls = rows, error, []

    def find_article_chunks(self, doc_id, path_regex, limit):
        self.calls.append((doc_id, path_regex, limit))
        if self.error:
            raise self.error
        return self.rows


def test_resolve_labor_code_document_maps_row_and_passes_acceptable_statuses(monkeypatch):
    from datetime import date

    import app.agents.labor_code_resolver as resolver
    import app.infrastructure.retrieval.context as ctx

    row = ("D1", "45/2019/QH14", "Bộ luật Lao động", "Bộ luật", None, "ok", date(2019, 1, 1), None, None, "http://u")
    docs = _Docs(row)
    monkeypatch.setattr(ctx, "get_legal_docs", lambda: docs)
    out = resolver.resolve_labor_code_document("2024-05-01")
    assert out["doc_id"] == "D1" and out["status_flag"] == 0
    assert out["eff_from"] == "2019-01-01" and out["eff_to"] is None
    assert docs.calls == [(date(2024, 5, 1), [1, 5, 4, 0])]


def test_resolve_labor_code_document_returns_none_on_repository_error(monkeypatch):
    import app.agents.labor_code_resolver as resolver
    import app.infrastructure.retrieval.context as ctx

    monkeypatch.setattr(ctx, "get_legal_docs", lambda: _Docs(error=RuntimeError("db down")))
    assert resolver.resolve_labor_code_document("2024-05-01") is None


def test_fetch_article_helpers_use_chunk_repository(monkeypatch):
    import app.agents.labor_code_resolver as resolver
    import app.infrastructure.retrieval.context as ctx

    chunks = _Chunks([("  Nội dung A ", "D1.P.D21"), (None, "x"), ("B", "D1.P.D21.K1")])
    monkeypatch.setattr(ctx, "get_legal_chunks", lambda: chunks)
    assert resolver.fetch_article_meta("D1", 21, limit=4) == {"quote": "Nội dung A\nB", "path": "D1.P.D21"}
    assert chunks.calls[-1] == ("D1", r"\.D21(\.|$)", 4)
    assert resolver.fetch_article_snippet("D1", [21, 5, 0]) == "  Nội dung A \nB"
    assert chunks.calls[-1] == ("D1", r"\.D21(\.|$)|\.D5(\.|$)", 3)
    assert resolver.fetch_article_meta(None, 21) is None


def test_fetch_article_helpers_return_none_without_rows_or_on_error(monkeypatch):
    import app.agents.labor_code_resolver as resolver
    import app.infrastructure.retrieval.context as ctx

    monkeypatch.setattr(ctx, "get_legal_chunks", lambda: _Chunks([]))
    assert resolver.fetch_article_meta("D1", 21) is None
    assert resolver.fetch_article_snippet("D1", [21]) is None
    monkeypatch.setattr(ctx, "get_legal_chunks", lambda: _Chunks([], error=RuntimeError("db down")))
    assert resolver.fetch_article_meta("D1", 21) is None
    assert resolver.fetch_article_snippet("D1", [21]) is None


def _assessment(text, key):
    from app.agents.labor_completeness import assess_mandatory_fields
    return next(a for a in assess_mandatory_fields(text) if a.field.key == key)


@pytest.mark.parametrize("label", ["Nơi cư trú", "Địa chỉ hiện tại", "Địa chỉ"])
def test_employee_address_is_verified_on_original_before_pii_masking(label):
    from app.agents.labor_completeness import required_content_table
    from app.core.masking import PiiVault

    original = f"Người sử dụng lao động: Công ty A.\nĐịa chỉ: 10 Đường Mây, Quận 2, TP HCM\nNgười lao động (Bên B): Ông Nguyễn Văn Bình\n{label}: 12 Đường Hoa, Quận 1, TP HCM\nĐiều 1. Công việc."
    item = _assessment(original, "employee_residence")
    assert item.status == "co" and not item.missing
    assert item.masked == ("Nơi cư trú của người lao động",)
    row = required_content_table([item])[0]
    assert row["nguon_kiem_tra"] == "van_ban_goc" and row["da_che_khi_gui_llm"]
    assert "12 Đường Hoa" not in str(row)
    masked = PiiVault().mask(original)
    unknown = _assessment(masked, "employee_residence")
    assert unknown.status == "can_xac_minh" and not unknown.missing
    assert "không kết luận" in unknown.note.lower()


@pytest.mark.parametrize("value", ["", "...", "________", "[địa chỉ]"])
def test_blank_employee_address_is_not_counted_as_a_value(value):
    item = _assessment(f"Người lao động: Ông Nguyễn Văn Bình\nNơi cư trú: {value}\nĐiều 1. Công việc", "employee_residence")
    assert item.status == "thieu" and item.missing


def test_employer_address_and_unverified_employee_token_remain_distinct():
    text = "Người sử dụng lao động: Công ty A\nĐịa chỉ: 10 Đường Mây\nNgười lao động: Ông Nguyễn Văn Bình\nNơi cư trú: [DIA_CHI_1]\nĐiều 1. Công việc"
    item = _assessment(text, "employee_residence")
    assert item.status == "can_xac_minh" and not item.found and not item.missing


def test_blank_identity_labels_do_not_prove_personal_values_exist():
    item = _assessment("Người lao động:\nHọ tên: ____\nNgày sinh: ...\nGiới tính:\nSố CCCD: ____", "employee_identity")
    assert item.status == "thieu" and not item.found


def test_identity_tokens_are_unverified_not_absent_when_original_is_unavailable():
    from app.agents.labor_completeness import _reason
    item = _assessment("Người lao động: Ông [HO_TEN_1]\nNgày sinh: [NGAY_THANG_SINH_1]/1990\nGiới tính: Nam\nCCCD: [CCCD_1]", "employee_identity")
    assert item.status == "can_xac_minh" and not item.missing
    assert "Thiếu hoàn toàn" not in _reason(item)


def test_address_value_on_next_line_is_preserved_but_next_field_is_not_a_value():
    present = _assessment("Người lao động: Ông Nguyễn Văn Bình\nNơi cư trú:\n12 Đường Hoa, Quận 1, TP HCM\nĐiều 1. Công việc", "employee_residence")
    assert present.status == "co" and present.masked
    absent = _assessment("Người lao động: Ông Nguyễn Văn Bình\nNơi cư trú:\nNgày sinh: 01/01/1990\nĐiều 1. Công việc", "employee_residence")
    assert absent.status == "thieu"


@pytest.mark.parametrize("text", [
    "Công ty hỗ trợ một khoản tương đương 7% lương và cộng vào tiền lương mỗi tháng.",
    "Khoản hỗ trợ đi lại 650.000 đồng được chi trả cùng lương.",
    "Doanh nghiệp trợ cấp hàng tháng cho người lao động.",
])
def test_recurring_support_is_present_without_inventing_payment_form_or_deadline(text):
    wage = _assessment(text, "wage")
    assert "Phụ cấp và các khoản bổ sung" in wage.found
    assert {"Hình thức trả lương", "Thời hạn trả lương"} <= set(wage.missing)


def test_support_mention_without_salary_supplement_is_not_enough():
    wage = _assessment("Công ty hỗ trợ kỹ thuật cho khách hàng.", "wage")
    assert "Phụ cấp và các khoản bổ sung" in wage.missing


@pytest.mark.parametrize("text,found,missing", [
    ("Không đóng BHXH và BHYT.", ("Bảo hiểm xã hội", "Bảo hiểm y tế"), ("Bảo hiểm thất nghiệp",)),
    ("Không tham gia đóng bảo hiểm xã hội, y tế và thất nghiệp.",
     ("Bảo hiểm xã hội", "Bảo hiểm y tế", "Bảo hiểm thất nghiệp"), ()),
    ("Công ty không đóng BHTN.", ("Bảo hiểm thất nghiệp",), ("Bảo hiểm xã hội", "Bảo hiểm y tế")),
])
def test_insurance_exclusions_are_present_content_with_separate_legality_note(text, found, missing):
    item = _assessment(text, "social_insurance")
    assert item.found == found and item.missing == missing
    assert item.status == ("chua_day_du" if missing else "co")
    assert "cảnh báo riêng" in item.note


def test_insurance_absent_partial_and_complete_are_distinct():
    assert _assessment("Mức lương 15 triệu đồng/tháng.", "social_insurance").status == "thieu"
    partial = _assessment("Tham gia BHXH.", "social_insurance")
    assert partial.status == "chua_day_du" and not partial.note
    assert _assessment("Đóng BHXH, BHYT, BHTN theo pháp luật.", "social_insurance").status == "co"


def test_training_costs_do_not_count_as_a_complete_training_regime():
    absent = _assessment("Mức lương thỏa thuận.", "training")
    costs = _assessment("Bồi hoàn chi phí đào tạo khi nghỉ việc.", "training")
    regime = _assessment("NLĐ được đào tạo, bồi dưỡng kỹ năng nghề mỗi năm.", "training")
    assert absent.status == "thieu"
    assert costs.status == "chua_day_du" and costs.found and costs.missing and costs.note
    assert regime.status == "co"


def test_honorific_is_acknowledged_but_does_not_infer_gender_from_employer():
    employee = _assessment("Người lao động: Bà Nguyễn A. Ngày sinh: 01/01/1990. CCCD: 123.", "employee_identity")
    assert not employee.missing and employee.unverified == ("Giới tính",) and "xưng hô" in employee.note
    employer = _assessment("Đại diện công ty: Ông Nguyễn B. Người lao động: Nguyễn C.", "employee_identity")
    assert "xưng hô" not in employer.note


@pytest.mark.parametrize("label", ["Ngày tháng năm sinh", "Ngày tháng sinh", "Sinh ngày"])
def test_birth_date_label_variants_preserve_existing_value(label):
    item = _assessment(f"Người lao động: Trần A\n{label}: 2/3/1991\nGiới tính: Nam\nCCCD: 012345678901", "employee_identity")
    assert "Ngày sinh" in item.found


@pytest.mark.parametrize("schedule", ["Kỳ hạn trả lương: 03 tháng một lần.",
                                     "Trả lương mỗi hai tuần.", "Thời hạn trả lương: nửa tháng một lần."])
def test_presence_of_payment_frequency_does_not_certify_its_legality(schedule):
    item = _assessment(schedule, "wage")
    assert "Thời hạn trả lương" in item.found


def test_ppe_equipment_wording_is_present_without_judging_adequacy():
    item = _assessment("Nhân viên được cung cấp trang thiết bị bảo hộ phù hợp với công việc.", "ppe")
    assert item.status == "co"


def test_office_title_does_not_prove_ppe_is_inapplicable():
    item = _assessment("Công việc nghiên cứu phần mềm tại văn phòng.", "ppe")
    assert item.status == "can_xac_minh" and not item.missing
    assert "không tự chứng minh" in item.note


def test_workplace_context_retains_employer_location_without_employee_address():
    text = "Công ty A\nĐịa chỉ: Thành phố Đà Nẵng\nNgười lao động: Bà Trần A\nĐịa chỉ: Hà Nội\nĐiều 1. Công việc\nLàm việc tại công ty."
    context = extract_job_context(text)
    assert "Đà Nẵng" in context and "Hà Nội" not in context


def test_explicit_live_contract_wording_is_not_reported_as_missing():
    from app.agents.labor_completeness import assess_mandatory_fields
    text = ("Bên A: Công ty Mô Phỏng, trụ sở: 10 Đường Giả Lập, Hà Nội. Đại diện: Nguyễn Mô Phỏng, Giám đốc.\n"
            "Bên B: Trần Thử Nghiệm, sinh ngày 01/01/1995, giới tính nam, CCCD số 000000000001.\n"
            "Điều 1. Công việc và thời hạn\n"
            "Bên B làm nhân viên hành chính tại trụ sở Bên A. Hợp đồng có thời hạn từ 06/12/2026 đến 05/12/2027.\n"
            "Điều 2. Lương\nLương cơ bản 12.000.000 đồng/tháng, trả bằng chuyển khoản ngày 05 của tháng tiếp theo. Không có phụ cấp hoặc khoản bổ sung.\n"
            "Đào tạo theo nhu cầu công việc, thỏa thuận riêng nếu phát sinh chi phí đào tạo.")
    fields = {a.field.key:a for a in assess_mandatory_fields(text)}
    for key in ['employer_identity','employee_identity','job_and_workplace','term','wage','training']:
        assert not fields[key].missing,(key,fields[key].missing)


@pytest.mark.parametrize("label", ["cư trú tại", "thường trú tại", "thường trú và tạm trú tại", "THƯỜNG TRÚ TẠI"])
def test_prose_residence_is_present_and_still_masked(label):
    from app.core.masking import PiiVault

    text = f"Bên A: Công ty A, địa chỉ: 1 Đường Mây.\nBên B: Người Kiểm Thử; {label} 27 Đường Hoa, Hà Nội; CCCD: 001."
    item = _assessment(text, "employee_residence")
    assert item.status == "co" and not item.missing
    vault = PiiVault()
    masked = vault.mask(text)
    assert "27 Đường Hoa" not in masked
    assert _assessment(masked, "employee_residence").status == "can_xac_minh"
    assert vault.unmask(masked) == text


def test_residence_mask_does_not_swallow_the_following_identity_sentence():
    from app.core.masking import PiiVault

    text = "Bên B: Người Kiểm Thử; cư trú tại số 27 Đường Hoa, TP.HCM. Số căn cước giả lập: 000000000009. Hai bên giao kết."
    vault = PiiVault()
    masked = vault.mask(text)
    assert "27 Đường Hoa" not in masked and "000000000009" not in masked
    assert "Số căn cước giả lập:" in masked and "Hai bên giao kết." in masked
    assert any(token.startswith("[CCCD_") for token in vault.masked_tokens)
    assert vault.unmask(masked) == text


@pytest.mark.parametrize("schedule", [
    "Trả bằng chuyển khoản một lần vào ngày 12 tháng kế tiếp.",
    "Lương được trả bằng tiền mặt một lần ngày 08 hằng tháng.",
    "Thời gian trả lương từ ngày 02 đến ngày 06 của tháng kế tiếp.",
    "Trả lương định kỳ vào ngày 10 hàng tháng.",
    "Trả lương vào ngày cuối cùng tháng.",
    "Trả lương vào ngày cuối cùng của tháng.",
    "Trả lương định kỳ ngày 10 của tháng tiếp theo.",
])
def test_payment_schedule_accepts_frequency_and_date_ranges(schedule):
    item = _assessment("Lương công việc: 18 triệu đồng/tháng. " + schedule, "wage")
    assert "Thời hạn trả lương" in item.found


def test_other_payment_dates_do_not_establish_salary_schedule():
    item = _assessment("Lương công việc: 18 triệu đồng/tháng.\nNộp hồ sơ vào ngày 12. Trả thiết bị ngày 15.", "wage")
    assert "Thời hạn trả lương" in item.missing


def test_blank_salary_schedule_label_does_not_prove_a_deadline():
    item = _assessment("Mức lương: 18 triệu đồng/tháng.\nThời hạn trả lương:\nNgày giao kết: 12/06/2026.", "wage")
    assert "Thời hạn trả lương" in item.missing


@pytest.mark.parametrize("text", [
    "Mức lương:\nThưởng lễ theo quy chế. Phạt đi muộn 100.000 đồng.",
    "Tiền đặt cọc: 6.000.000 đồng. Lương thử việc bằng 80%.",
])
def test_blank_salary_or_unrelated_money_does_not_establish_wage_amount(text):
    assert "Mức lương" in _assessment(text, "wage").missing


def test_salary_amount_can_be_stated_as_a_formula():
    assert "Mức lương" in _assessment("Mức lương chính: 3.500.000 x 1.3 = 4.550.000 đồng.", "wage").found


@pytest.mark.parametrize("value", ["", "____", "chưa xác định", "sẽ thỏa thuận sau"])
def test_workplace_heading_or_empty_label_is_not_a_place(value):
    text = f"Điều 2. Công việc và nơi làm việc\nBên B làm kỹ sư.\nĐịa điểm làm việc: {value}\nĐiều 3. Lương"
    assert "Địa điểm làm việc cụ thể" in _assessment(text, "job_and_workplace").missing


def test_working_time_accepts_clock_schedule_without_an_hourly_total():
    item = _assessment("Thời gian làm việc: Sáng từ 8h đến 12h, chiều từ 13h đến 17h. Nghỉ hằng tuần vào Chủ nhật.", "working_hours_rest")
    assert item.status == "co"


def test_workplace_can_follow_a_separate_at_location_label():
    item = _assessment("Bên B làm việc theo hợp đồng lao động.\nTại địa điểm: quận Hải Châu, Thành phố Đà Nẵng.\nChức danh: Kỹ sư.", "job_and_workplace")
    assert "Địa điểm làm việc cụ thể" in item.found


@pytest.mark.parametrize("job_number,term_number", [(1, 2), (7, 3), (18, 4)])
@pytest.mark.parametrize("term_first", [False, True])
def test_global_context_keeps_term_and_job_from_actual_sections_regardless_of_order(job_number, term_number, term_first):
    job = f"Điều {job_number}. Công việc\nLàm nhân viên kho tại cơ sở của công ty."
    term = f"Điều {term_number}. Loại hợp đồng và thời hạn\nHợp đồng không xác định thời hạn. Bắt đầu ngày 03/04/2024."
    operating = "Điều 99. Thỏa thuận khác\nCông ty phạt tiền khi đi muộn."
    text = "\n".join(([term, job] if term_first else [job, term]) + [operating])
    context = extract_job_context(text)
    assert "không xác định thời hạn" in context and "03/04/2024" in context
    assert "nhân viên kho" in context and "phạt tiền" not in context


def test_global_context_does_not_invent_a_contract_term_when_no_term_is_stated():
    context = extract_job_context("Điều 8. Công việc\nLàm nhân viên kho.")
    assert "nhân viên kho" in context and "xác định thời hạn" not in context
