import pytest

from app.agents import clause_parser


@pytest.mark.parametrize("method", ["chuyển khoản", "tiền mặt"])
def test_narrative_payment_method_does_not_crash_or_absorb_other_duties(method):
    sentence = f"Mức lương 12.000.000 đồng/tháng được thanh toán bằng {method} vào ngày 05 tháng kế tiếp."
    text = sentence + " Nếu vi phạm nội quy, người lao động bị phạt 200.000 đồng.\nĐiều 3. Chấm dứt hợp đồng"
    assert clause_parser._extract_finance(text)["payment_method"] == method


@pytest.mark.parametrize("label", ["Hình thức trả lương", "Phương thức thanh toán"])
def test_labelled_payment_method_keeps_its_existing_value(label):
    assert clause_parser._extract_finance(f"{label}: Chuyển khoản\nĐiều 2. Nội dung khác")["payment_method"] == "Chuyển khoản"


def test_real_analysis_extraction_keeps_all_clauses_with_narrative_payment(monkeypatch):
    monkeypatch.setattr(clause_parser, "_fill_gaps_with_llm", lambda analysis, *args: analysis)
    analysis = clause_parser.parse_contract(
        "HỢP ĐỒNG LAO ĐỘNG\n"
        "Điều 1. Công việc\nNhân viên hành chính.\n"
        "Điều 2. Tiền lương\nMức lương 12.000.000 đồng/tháng, thanh toán bằng chuyển khoản vào ngày 05. "
        "Nếu vi phạm nội quy, người lao động bị phạt 200.000 đồng.\n"
        "Điều 3. Thời giờ làm việc\nLàm việc 40 giờ mỗi tuần.",
        "audit-regression",
    )
    assert [clause.clause_number for clause in analysis.clauses] == ["1", "2", "3"]
    assert "chuyển khoản" in analysis.payment_method
    assert "phạt" not in analysis.payment_method
