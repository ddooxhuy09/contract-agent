from base64 import b64decode
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml.ns import qn
from docx.shared import Inches

from app.application.use_cases.contracts import GetOriginalContract
from app.domain.errors import NotFoundError, ValidationError


def test_docx_preview_keeps_embedded_images_and_blocks_external_content(tmp_path):
    from app.api.routes import original_contract

    png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    doc = Document()
    doc.add_paragraph().add_run("Điều 1 <script>").bold = True
    cell = doc.add_table(rows=1, cols=2).cell(0, 0)
    cell.paragraphs[0].add_run("Ảnh ").add_picture(BytesIO(b64decode(png)), width=Inches(1))
    doc.add_paragraph("Điều 2")
    external = doc.add_picture(BytesIO(b64decode(png)))
    blip = next(external._inline.iter(qn("a:blip")))
    blip.set(qn("r:embed"), doc.part.relate_to("https://example.com/private", RT.IMAGE, is_external=True))
    path = tmp_path / "original.docx"
    doc.save(path)
    contract = SimpleNamespace(file_type=".docx", storage_key="key", filename=path.name)
    container = SimpleNamespace(
        contracts=SimpleNamespace(get_owned=lambda c, u: contract if u == "owner" else None),
        storage=SimpleNamespace(resolve_path=lambda key: str(path)),
    )
    original = original_contract("c", "owner", container)
    assert original.path == str(path)
    assert original.headers["content-disposition"].startswith("attachment")
    preview = original_contract("c", "owner", container, preview=True)
    assert preview.media_type == "text/html"
    assert preview.headers["cache-control"] == "private, no-store"
    html = preview.body.decode()
    assert "<strong>Điều 1 &lt;script&gt;</strong>" in html
    assert '<td><p>Ảnh <img width="96"' in html
    assert html.index("Điều 1") < html.index(f"data:image/png;base64,{png}") < html.index("Điều 2")
    assert "example.com" not in html and html.count("<img") == 1
    assert "Không thể hiển thị ảnh này" in html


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
