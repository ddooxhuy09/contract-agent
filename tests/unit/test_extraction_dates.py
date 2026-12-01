from datetime import date

import pytest

from app.agents.clause_parser import _clean_llm_field, _extract_dates
from app.core.dates import parse_vn_date


@pytest.mark.parametrize("value", ["01/12/202€", "01/12/202", "31/02/2026"])
def test_damaged_date_is_not_used_for_law_effectivity(value):
    assert parse_vn_date(value) is None
    assert _extract_dates(f"Hôm nay, ngày {value}, tại TP. Hồ Chí Minh")["execution_date"] is None


@pytest.mark.parametrize("value", ["01/12/2026", "01/12/26", "ngày 01 tháng 12 năm 2026", "2026-12-01"])
def test_supported_date_formats_still_parse(value):
    assert parse_vn_date(value) == date(2026, 12, 1)


@pytest.mark.parametrize("field", ["execution_date", "start_date", "end_date"])
def test_llm_cannot_invent_a_date_from_damaged_ocr(field):
    text = "Hôm nay, ngảy 01/12/202€. Từ ngày 01/12/2026 đến ngày 30/11/2027."
    assert _clean_llm_field(field, "01/12/0202", text) is None
    assert _clean_llm_field(field, "01/12/202", text) is None
    assert _clean_llm_field(field, "2026-12-01", text) == "2026-12-01"


def test_unreadable_signing_date_leaves_start_date_available():
    dates = _extract_dates("Hôm nay, ngày 01/12/202€. Từ ngày 01/12/2026 đến ngày 30/11/2027.")
    assert dates == {"execution_date": None, "start_date": "01/12/2026", "end_date": "30/11/2027"}


def test_llm_can_keep_iso_date_present_in_source():
    assert _clean_llm_field("execution_date", "2026-12-01", "Ngày ký: 2026-12-01") == "2026-12-01"
