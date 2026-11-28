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
                if t and t.strip():
                    text_parts.append(t)
    except Exception as e:
        raise ValueError(f"Failed to read PDF file: {e}") from e
    if not text_parts:
        raise ValueError("No text could be extracted from the PDF file")
    return "\n".join(text_parts)


def parse_image(file_path: str) -> str:
    import base64
    import os
    from langchain_core.messages import HumanMessage
    from app.agents.llm_client import get_chat_model
    from app.core.prompts import OCR_PROMPT

    ext = os.path.splitext(file_path)[1].lower().lstrip(".")
    mime = "jpeg" if ext in ("jpg", "jpeg") else ext

    with open(file_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("utf-8")

    message = HumanMessage(content=[
        {"type": "text", "text": OCR_PROMPT},
        {"type": "image_url", "image_url": {"url": f"data:image/{mime};base64,{image_b64}"}},
    ])
    text = get_chat_model().invoke([message]).content.strip()
    if not text:
        raise ValueError("No text could be extracted from the image")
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
