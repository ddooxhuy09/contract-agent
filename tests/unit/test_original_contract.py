from pathlib import Path
from types import SimpleNamespace

import pytest

from app.application.use_cases.contracts import GetOriginalContract
from app.domain.errors import NotFoundError, ValidationError


@pytest.mark.parametrize("extension,media_type", [
    (".pdf", "application/pdf"),
    (".png", "image/png"),
    (".jpg", "image/jpeg"),
    (".docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
])
def test_original_preserves_uploaded_bytes(tmp_path, extension, media_type):
    path = tmp_path / f"original{extension}"
    data = bytes([0, 255, 42, 10])
    path.write_bytes(data)
    contract = SimpleNamespace(file_type=extension, storage_key="stored-key", filename=f"Contract{extension}")
    calls = []
    service = GetOriginalContract(
        SimpleNamespace(get_owned=lambda c, u: calls.append((c, u)) or contract),
        SimpleNamespace(resolve_path=lambda key: str(path) if key == "stored-key" else None),
    )
    result = service.execute("c", "owner")
    assert calls == [("c", "owner")]
    assert Path(result["path"]).read_bytes() == data
    assert result["filename"] == contract.filename
    assert result["media_type"] == media_type


def test_original_denies_foreign_owner_before_storage_access():
    service = GetOriginalContract(SimpleNamespace(get_owned=lambda *args: None), object())
    with pytest.raises(NotFoundError):
        service.execute("c", "foreign")


def test_original_missing_file_and_unsupported_type(tmp_path):
    contract = SimpleNamespace(file_type=".pdf", storage_key="missing", filename="file.pdf")
    service = GetOriginalContract(
        SimpleNamespace(get_owned=lambda *args: contract),
        SimpleNamespace(resolve_path=lambda key: str(tmp_path / key)),
    )
    with pytest.raises(NotFoundError):
        service.execute("c", "owner")
    contract.file_type = ".html"
    with pytest.raises(ValidationError):
        service.execute("c", "owner")
