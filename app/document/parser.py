_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _para_text(p) -> str:
    """Text of a <w:p>, including runs inside content controls (☒ / ☐ checkboxes) that
    python-docx's ``Paragraph.text`` skips; deleted text (w:delText) stays out."""
    out = []
    for el in p.iter(_W + "t", _W + "tab", _W + "br", _W + "cr"):
        name = el.tag[len(_W):]
        out.append(el.text or "" if name == "t" else "\t" if name == "tab" else "\n")
    return "".join(out)


def parse_docx(file_path: str) -> str:
    """Paragraphs and tables in document order (a party table sits right after «Chúng tôi gồm:»,
    not after the last Điều); a table row becomes one «cell | cell» line, merged cells counted once."""
    from docx import Document as DocxDocument
    from docx.table import Table

    doc = DocxDocument(file_path)
    text_parts = []
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            t = _para_text(child).strip()
            if t:
                text_parts.append(t)
        elif tag == "tbl":
            for row in Table(child, doc).rows:
                cells: list[str] = []
                for c in row.cells:
                    t = "\n".join(_para_text(p) for p in c._tc.iterchildren(_W + "p")).strip()
                    if t and (not cells or cells[-1] != t):  # a merged cell repeats across the span
                        cells.append(t)
                if cells:
                    text_parts.append(" | ".join(cells))
    if not text_parts:
        raise ValueError("No text could be extracted from the DOCX file")
    return "\n".join(text_parts)


def parse_pdf(file_path: str) -> str:
    import pdfplumber
    text_parts = []
    try:
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if not t or not t.strip():
                    with page.to_image(resolution=300).original as image:
                        t = _ocr_image(image)
                    if not t.strip():
                        raise ValueError(f"No text could be extracted from PDF page {page.page_number}")
                text_parts.append(t)
    except Exception as e:
        raise ValueError(f"Failed to read PDF file: {e}") from e
    if not text_parts:
        raise ValueError("No text could be extracted from the PDF file")
    return "\n".join(text_parts)


def _ocr_candidate(image) -> tuple[str, float, int, int]:
    """Keep every recognised word and its line order; confidence only ranks whole passes."""
    import pytesseract

    data = pytesseract.image_to_data(image, lang="vie", output_type=pytesseract.Output.DICT)
    lines: dict[tuple, list[str]] = {}
    weighted_confidence = weight = word_count = weak_count = 0
    for i, word in enumerate(data["text"]):
        word = word.strip()
        if not word:
            continue
        key = tuple(data[field][i] for field in ("page_num", "block_num", "par_num", "line_num"))
        lines.setdefault(key, []).append(word)
        confidence = float(data["conf"][i])
        word_count += 1
        if confidence >= 0:
            weighted_confidence += confidence * len(word)
            weight += len(word)
        if confidence < 50:
            weak_count += 1
    text = "\n".join(" ".join(words) for words in lines.values())
    return text, weighted_confidence / weight if weight else 0, word_count, weak_count


def _ocr_image(img) -> str:
    """Shared local OCR preprocessing for uploaded images and rendered PDF pages."""
    import pytesseract
    from PIL import Image, ImageOps

    img = ImageOps.exif_transpose(img)
    # Transparent scans must be composited on white before removing alpha.
    if "A" in img.getbands() or "transparency" in img.info:
        rgba = img.convert("RGBA")
        background = Image.new("RGBA", rgba.size, "white")
        img = Image.alpha_composite(background, rgba)
    img = img.convert("L")
    # Tesseract misreads text under ~20px tall (screenshots, phone photos of a page): upscale small images.
    scale = min(4, max(1, round(2000 / img.width)))
    if scale > 1:
        img = img.resize((img.width * scale, img.height * scale), Image.LANCZOS)
    text, score, words, weak = _ocr_candidate(img)
    if score < 90 or weak:
        # A second local pass can recover small % signs and letters lost by
        # Tesseract's default threshold. Never guess replacements in the text.
        binary = img.point(lambda pixel: 255 if pixel > 200 else 0)
        try:
            alternative, alt_score, alt_words, _ = _ocr_candidate(binary)
        except pytesseract.TesseractError:
            if not text:
                raise
            alternative, alt_score, alt_words = "", 0, 0
        # A high-confidence fragment must not replace a more complete page.
        if alternative and alt_score > score and alt_words >= words * 0.9 and len(alternative) >= len(text) * 0.9:
            text = alternative
    return text


def parse_image(file_path: str) -> str:
    """OCR on this server (Tesseract, Vietnamese): the image itself never goes to the LLM,
    only the text, which is PII-masked like DOCX/PDF text."""
    import pytesseract
    from PIL import Image

    try:
        with Image.open(file_path) as img:
            text = _ocr_image(img)
    except (OSError, pytesseract.TesseractError, pytesseract.TesseractNotFoundError) as e:
        raise ValueError(f"Failed to read image file: {e}") from e
    if not text:
        # Never fall back to sending the image to the LLM: that would leak the personal data.
        raise ValueError("No text could be extracted from the image; please upload a PDF or DOCX")
    return text


def parse_document(file_path: str, file_ext: str) -> str:
    ext = file_ext.lower()
    if ext == ".docx":
        return parse_docx(file_path)
    elif ext == ".pdf":
        return parse_pdf(file_path)
    elif ext in (".png", ".jpg", ".jpeg"):
        return parse_image(file_path)
    raise ValueError(f"Unsupported file format: {ext}")
