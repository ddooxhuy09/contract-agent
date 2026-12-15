import re
import unicodedata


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


def _ocr_text(data: dict, image_height: int, image_width: int) -> str:
    """Reflow OCR paragraphs using layout; never discard low-confidence body words."""
    lines: dict[tuple, list[int]] = {}
    for i, word in enumerate(data["text"]):
        if word.strip():
            key = tuple(data[field][i] for field in ("page_num", "block_num", "par_num", "line_num"))
            lines.setdefault(key, []).append(i)
    paragraphs: list[str] = []
    previous = None
    previous_right = 0
    layout = all(field in data for field in ("left", "top", "width", "height"))
    for key, indices in lines.items():
        words = [unicodedata.normalize("NFC", data["text"][i]).strip() for i in indices]
        text = " ".join(words)
        if layout:
            top = min(data["top"][i] for i in indices)
            # Only titled contract/appendix footers with pagination at the bottom of the scan.
            if top > image_height * 0.93:
                footer_title = re.match(
                    r"(?:Hợp\s+Đồng\s+Lao\s+Động|Phụ\s+lục\s+hợp\s+đ[ồô]ng)\b", text, re.I,
                )
                if footer_title and re.search(r"\d+\s*[/⁄]\s*\d+\s*$", text):
                    continue
                if len(text) >= 10 and not text.strip("-—_ "):
                    continue
            if len(indices) > 1:
                first, second = indices[:2]
                height = data["height"][second]
                gap = data["left"][second] - data["left"][first] - data["width"][first]
                # A small isolated mark beside a full-height word is a bullet, even if read as e/se.
                if (len(words[0]) <= 2 and not any(c.isdigit() for c in words[0])
                        and data["height"][first] < height * 0.65
                        and data["width"][first] < height and gap > height * 0.4):
                    words[0] = "•"
                    text = " ".join(words)
        text = re.sub(r"^([-•])(?:\s+[-_•])+\s+", r"\1 ", text)
        starts_item = re.match(r"^(?:[-•+*]\s|(?:Đi[ềê]u|Mục|Khoản)\s+|\d+(?:\.\d+)*[.)]\s|[a-zđ][)]\s)", text, re.I)
        if layout and paragraphs and previous == key[:3] and previous_right > image_width * 0.75 and not starts_item:
            paragraphs[-1] += " " + text
        else:
            paragraphs.append(text)
        previous = key[:3]
        if layout:
            previous_right = max(data["left"][i] + data["width"][i] for i in indices)
    return "\n".join(paragraphs)


def _ocr_candidate(image) -> tuple[str, float, int, int]:
    """Keep body words; confidence only ranks whole passes, layout repairs paragraphs."""
    import pytesseract

    data = pytesseract.image_to_data(image, lang="vie", output_type=pytesseract.Output.DICT)
    weighted_confidence = weight = word_count = weak_count = 0
    for i, word in enumerate(data["text"]):
        word = word.strip()
        if not word:
            continue
        confidence = float(data["conf"][i])
        word_count += 1
        if confidence >= 0:
            weighted_confidence += confidence * len(word)
            weight += len(word)
        if confidence < 50:
            weak_count += 1
    text = _ocr_text(data, image.height, image.width)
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
    if score < 70:
        # Stretched scans can have wide glyphs; choose a whole OCR pass, never repair words by guessing.
        narrower = img.resize((max(1, img.width // 2), img.height), Image.LANCZOS)
        try:
            alternative, alt_score, alt_words, alt_weak = _ocr_candidate(narrower)
        except pytesseract.TesseractError:
            alternative, alt_score, alt_words, alt_weak = "", 0, 0, 0
        if alternative and alt_score > score + 10 and alt_words >= words * 0.9 and len(alternative) >= len(text) * 0.7:
            img, text, score, words, weak = narrower, alternative, alt_score, alt_words, alt_weak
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
