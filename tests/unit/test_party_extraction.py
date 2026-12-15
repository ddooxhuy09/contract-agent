from app.agents.clause_parser import _extract_parties
from app.core.masking import PiiVault
import asyncio

import pytest


def test_employee_fields_do_not_come_from_employer_or_contract_body():
    text = """BÊN A: (Người sử dụng lao động)
Công ty: CÔNG TY ABC
Địa chỉ: Số 2 Hải Triều, Quận 1, TP. Hồ Chí Minh
Đại diện: Nguyễn Văn Viễn
CCCD: 012345678901
BÊN B: (Người lao động)
Họ và tên: Ông Trần Minh Nhật Ngày sinh: 01/02/1999
CCCD: 079099123456
Điều 1. Công việc
Địa chỉ: Địa điểm làm việc khác
"""
    employer, employee = _extract_parties(text)
    assert employer.representative == "Nguyễn Văn Viễn"
    assert employee.name == "Ông Trần Minh Nhật"
    assert employee.id_number == "079099123456"
    assert employee.address is None


def test_employee_address_stays_with_employee():
    text = """BÊN A: (Người sử dụng lao động)
Công ty: ABC
BÊN B: (Người lao động)
Họ và tên: Trần Minh Nhật
Địa chỉ thường trú: Số 10 Lê Lợi
"""
    employer, employee = _extract_parties(text)
    assert employer.address is None
    assert employee.address == "Số 10 Lê Lợi"


def test_mask_keeps_birth_label_out_of_name_token_and_round_trips_json():
    import json

    vault = PiiVault()
    text = "Họ và tên: Ông Trần Minh Nhật Ngày sinh: 01/02/1999"
    masked = vault.mask(text)
    assert "Trần Minh Nhật" not in masked
    assert "Ngày sinh: [NGAY_THANG_SINH_1]/1999" in masked
    restored = json.loads(vault.unmask('{"name": "[HO_TEN_1]"}'))
    assert restored["name"] == "Trần Minh Nhật"
    assert vault.unmask(masked) == text


def test_mask_representative_without_honorific():
    vault = PiiVault()
    text = "Đại diện: Nguyễn Văn Viễn\nChức vụ: Giám đốc"
    masked = vault.mask(text)
    assert "Nguyễn Văn Viễn" not in masked
    assert "Chức vụ: Giám đốc" in masked
    assert vault.unmask(masked) == text


@pytest.mark.parametrize("asynchronous", [False, True])
def test_llm_adapter_masks_before_sending_and_restores_response(monkeypatch, asynchronous):
    import app.infrastructure.llm.gemini_chat as adapter

    sent = []

    class Model:
        def invoke(self, prompt):
            sent.append(prompt)
            return type("Reply", (), {"content": '{"name": "[HO_TEN_1]"}'})()

        async def ainvoke(self, prompt):
            return self.invoke(prompt)

    monkeypatch.setattr(adapter, "_model", lambda: Model())
    model = adapter.GeminiChatModel()
    prompt = "Đại diện: Nguyễn Văn Viễn"
    result = asyncio.run(model.acomplete(prompt)) if asynchronous else model.complete(prompt)
    assert "Nguyễn Văn Viễn" not in sent[0]
    assert result == '{"name": "Nguyễn Văn Viễn"}'


def test_unusual_model_reply_is_masked_in_logs(caplog):
    from types import SimpleNamespace
    import app.agents.llm_client as llm

    caplog.set_level('WARNING', logger='contractlens')
    message = SimpleNamespace(
        response_metadata={"finish_reason": "length"},
        tool_calls=[{"args": "CCCD: 079099123456"}],
        content="Đại diện: Nguyễn Văn Viễn",
    )
    llm.RawResponseLog().on_llm_end(SimpleNamespace(generations=[[SimpleNamespace(message=message)]]))
    captured = [record.message for record in caplog.records if 'llm_unusual_finish' in record.message]
    assert len(captured) == 1
    assert '"finish_reason": "length"' in captured[0]
    assert '"tool_call_count": 1' in captured[0]
    assert "079099123456" not in captured[0]
    assert "Nguyễn Văn Viễn" not in captured[0]
