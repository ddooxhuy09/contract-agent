"""Turn the report Markdown (written by render_markdown) or a contract's plain text into DOCX bytes or printable HTML."""

import html
import io
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

_INLINE = re.compile(r"(\*\*.+?\*\*|`[^`]+`)")  # odd split() parts are **bold** / `code`
_TABLE_RULE = re.compile(r"\|[-| :]+\|")
_HEADING = re.compile(r"(#{1,3}) (.*)")
_CLAUSE = re.compile(r"Điều\s+\d+[.:]?")


def markdown_blocks(md: str) -> list[tuple[str, object]]:
    """(kind, value) blocks for the subset of Markdown the report uses."""
    blocks: list[tuple[str, object]] = []
    for line in md.splitlines():
        s = line.strip()
        if not s or s == "---" or _TABLE_RULE.fullmatch(s):
            continue
        if s.startswith("|"):
            row = [cell.strip() for cell in s.strip("|").split("|")]
            if blocks and blocks[-1][0] == "table":
                blocks[-1][1].append(row)
            else:
                blocks.append(("table", [row]))
        elif m := _HEADING.match(s):
            blocks.append((f"h{len(m.group(1))}", m.group(2)))
        elif s.startswith("- "):
            blocks.append(("li2" if line.startswith("  ") else "li", s[2:]))
        elif s.startswith("> "):
            blocks.append(("quote", s[2:]))
        elif len(s) > 2 and s[0] == s[-1] == "_":
            blocks.append(("note", s[1:-1]))
        else:
            blocks.append(("p", s))
    return blocks


def contract_blocks(text: str) -> list[tuple[str, str]]:
    """One block per line: upper-case lines are centred titles; «Điều N:» is made bold.

    Only the «Điều N:» label is bold: parsed text often keeps a whole Điều on one line.
    """
    blocks = []
    for s in (line.strip() for line in text.splitlines()):
        if not s:
            continue
        if s.isupper():
            blocks.append(("title", s))
        elif m := _CLAUSE.match(s):
            blocks.append(("clause", f"**{m.group(0)}**{s[m.end():]}"))
        else:
            blocks.append(("clause" if s.startswith("**Điều") else "p", s))
    return blocks


def _add_runs(paragraph, text: str, bold: bool = False, italic: bool = False) -> None:
    for i, part in enumerate(_INLINE.split(text)):
        if not part:
            continue
        token = i % 2 == 1
        strong = token and part.startswith("**")
        run = paragraph.add_run(part[2:-2] if strong else part[1:-1] if token else part)
        run.bold = bold or strong or None
        run.italic = italic or None


_DOCX_STYLE = {"li": "List Bullet", "li2": "List Bullet 2", "quote": "Quote"}


def to_docx(blocks: list[tuple[str, object]], title: str) -> bytes:
    doc = Document()
    doc.core_properties.title = title
    normal = doc.styles["Normal"].font
    normal.name, normal.size = "Times New Roman", Pt(13)
    for kind, value in blocks:
        if kind == "table":
            table = doc.add_table(rows=0, cols=max(len(row) for row in value))
            table.style = "Table Grid"
            for i, row in enumerate(value):
                for cell, text in zip(table.add_row().cells, row):
                    _add_runs(cell.paragraphs[0], text, bold=i == 0)
            continue
        if kind in ("h1", "h2", "h3"):
            paragraph = doc.add_heading(level=int(kind[1]))
        else:
            paragraph = doc.add_paragraph(style=_DOCX_STYLE.get(kind))
        if kind == "title":
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if kind == "clause":
            paragraph.paragraph_format.space_before = Pt(8)
        _add_runs(paragraph, value, bold=kind == "title", italic=kind == "note")
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def _inline_html(text: str) -> str:
    return "".join(
        html.escape(part) if i % 2 == 0
        else f"<strong>{html.escape(part[2:-2])}</strong>" if part.startswith("**")
        else f"<code>{html.escape(part[1:-1])}</code>"
        for i, part in enumerate(_INLINE.split(text))
    )


_HTML_TAG = {
    "h1": "h1", "h2": "h2", "h3": "h3", "p": "p", "quote": "blockquote",
    "title": 'p class="title"', "clause": 'p class="clause"', "note": 'p class="note"',
    "li": 'p class="li"', "li2": 'p class="li li2"',
}
_CSS = """
@page { size: A4; margin: 2cm; }
body { font: 13pt/1.5 "Times New Roman", serif; color: #000; background: #fff; margin: 0; }
h1 { font-size: 17pt; } h2 { font-size: 15pt; margin-top: 1.2em; } h3 { font-size: 13pt; }
p { margin: .3em 0; } .title { text-align: center; font-weight: bold; } .clause { margin-top: .8em; }
.li::before { content: "• "; } .li { padding-left: 1em; } .li2 { padding-left: 2.2em; }
blockquote { margin: .4em 0 .4em 2.2em; padding-left: .8em; border-left: 3px solid #888; }
.note { font-style: italic; color: #444; margin-top: 1.5em; }
table { border-collapse: collapse; width: 100%; margin: .5em 0; font-size: 11pt; }
th, td { border: 1px solid #888; padding: 4px 6px; text-align: left; vertical-align: top; }
h1, h2, h3, .clause { break-after: avoid-page; } tr { break-inside: avoid; }
"""


def to_html(blocks: list[tuple[str, object]], title: str) -> str:
    body = []
    for kind, value in blocks:
        if kind == "table":
            rows = []
            for i, row in enumerate(value):
                cell = "th" if i == 0 else "td"
                rows.append("<tr>" + "".join(f"<{cell}>{_inline_html(text)}</{cell}>" for text in row) + "</tr>")
            body.append(f"<table>{''.join(rows)}</table>")
            continue
        tag = _HTML_TAG[kind]
        body.append(f"<{tag}>{_inline_html(value)}</{tag.split()[0]}>")
    return (
        f'<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
        f"<style>{_CSS}</style></head><body>{''.join(body)}</body></html>"
    )
