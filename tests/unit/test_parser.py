import pytest
from app.document.parser import parse_pdf, parse_document


def _ocr_data(text, confidence=95):
    words = text.split()
    return {
        "text": words, "conf": [confidence] * len(words),
        **{field: [1] * len(words) for field in ("page_num", "block_num", "par_num", "line_num")},
    }


def test_parse_pdf_invalid_path():
    with pytest.raises(ValueError):
        parse_pdf("nonexistent.pdf")


def test_parse_pdf_empty_file(tmp_path):
    p = tmp_path / "empty.pdf"
    p.write_text("not a pdf")
    with pytest.raises(ValueError):
        parse_pdf(str(p))


def test_parse_image_ocr_is_local_and_never_calls_llm(tmp_path, monkeypatch):
    import pytesseract
    from PIL import Image
    import app.agents.llm_client as llm_client

    img = tmp_path / "hd.png"
    Image.new("RGB", (10, 10), "white").save(img)
    monkeypatch.setattr(llm_client, "get_chat_model", lambda *a, **k: pytest.fail("image sent to LLM"))
    monkeypatch.setattr(pytesseract, "image_to_data", lambda im, **kwargs: _ocr_data("Họ tên: Nguyễn Văn A"))
    assert parse_document(str(img), ".png") == "Họ tên: Nguyễn Văn A"

    monkeypatch.setattr(pytesseract, "image_to_data", lambda im, **kwargs: _ocr_data(""))
    with pytest.raises(ValueError, match="PDF or DOCX"):
        parse_document(str(img), ".png")


def test_parse_document_unsupported():
    with pytest.raises(ValueError, match="Unsupported"):
        parse_document("test.xyz", ".xyz")


def test_parse_docx_keeps_table_position_and_checkboxes(tmp_path):
    from docx import Document
    from docx.oxml import parse_xml

    d = Document()
    d.add_paragraph("Chúng tôi gồm:")
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "Bên A: Công ty X", "Bên A: Công ty X"  # merged-looking repeat
    d.add_paragraph("Điều 1. Loại hợp đồng")
    p = d.add_paragraph(" Hợp đồng xác định thời hạn.")
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    p._p.insert(0, parse_xml(f'<w:sdt xmlns:w="{w}"><w:sdtContent><w:r><w:t>☒</w:t></w:r></w:sdtContent></w:sdt>'))
    path = tmp_path / "c.docx"
    d.save(path)
    assert parse_document(str(path), ".docx").splitlines() == [
        "Chúng tôi gồm:", "Bên A: Công ty X", "Điều 1. Loại hợp đồng", "☒ Hợp đồng xác định thời hạn.",
    ]


@pytest.mark.parametrize("size, expected", [
    ((100, 150), (400, 600)),  # Cap enlargement at 4x.
    ((1000, 1500), (2000, 3000)),
    ((2500, 100), (2500, 100)),  # Preserve large images without downscaling.
])
def test_image_preprocessing_preserves_aspect_ratio_and_large_images(tmp_path, monkeypatch, size, expected):
    import pytesseract
    from PIL import Image

    path = tmp_path / "ocr.png"
    Image.new("RGBA", size, "white").save(path)
    seen = []

    def ocr(image, lang, output_type):
        seen.append((image.mode, image.size, lang))
        return _ocr_data("Điều 1. Hợp đồng lao động")

    monkeypatch.setattr(pytesseract, "image_to_data", ocr)
    assert parse_document(str(path), ".png") == "Điều 1. Hợp đồng lao động"
    assert seen == [("L", expected, "vie")]


def test_ocr_selects_more_confident_complete_pass_without_guessing(tmp_path, monkeypatch):
    import pytesseract
    from PIL import Image

    path = tmp_path / "small.png"
    Image.new("RGB", (570, 732), "white").save(path)
    passes = iter([
        _ocr_data("Thử việc bằng 703 mức lương cho Bên 4", 78),
        _ocr_data("Thử việc bằng 70% mức lương cho Bên A", 96),
    ])
    monkeypatch.setattr(pytesseract, "image_to_data", lambda *a, **k: next(passes))
    assert parse_document(str(path), ".png") == "Thử việc bằng 70% mức lương cho Bên A"


def test_ocr_rejects_confident_fragment_and_keeps_low_confidence_words(tmp_path, monkeypatch):
    import pytesseract
    from PIL import Image

    path = tmp_path / "page.png"
    Image.new("RGB", (100, 200), "white").save(path)
    original = "Điều 1. Tiền lương bằng 703 mức lương cho Bên 4"
    passes = iter([_ocr_data(original, 40), _ocr_data("Điều 1.", 99)])
    monkeypatch.setattr(pytesseract, "image_to_data", lambda *a, **k: next(passes))
    assert parse_document(str(path), ".png") == original


def test_ocr_preserves_line_order_and_flattens_transparency(tmp_path, monkeypatch):
    import pytesseract
    from PIL import Image

    path = tmp_path / "transparent.png"
    Image.new("RGBA", (100, 100), (0, 0, 0, 0)).save(path)
    data = _ocr_data("Điều 1. Tiền lương")
    data["line_num"] = [1, 1, 2, 2]

    def ocr(image, **kwargs):
        assert image.getpixel((0, 0)) == 255
        return data

    monkeypatch.setattr(pytesseract, "image_to_data", ocr)
    assert parse_document(str(path), ".png") == "Điều 1.\nTiền lương"


def test_optional_ocr_pass_failure_keeps_first_pass(tmp_path, monkeypatch):
    import pytesseract
    from PIL import Image

    path = tmp_path / "page.png"
    Image.new("RGB", (100, 100), "white").save(path)
    calls = []

    def ocr(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise pytesseract.TesseractError(1, "second pass failed")
        return _ocr_data("Điều 1. Tiền lương", 80)

    monkeypatch.setattr(pytesseract, "image_to_data", ocr)
    assert parse_document(str(path), ".png") == "Điều 1. Tiền lương"
