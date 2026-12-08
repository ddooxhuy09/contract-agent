"""Turn the report Markdown (written by render_markdown) or a contract's plain text into DOCX bytes or printable HTML."""

import html
import io
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, Cm, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE

from app.core.dates import format_display_dates

_INLINE = re.compile(r"(\*\*.+?\*\*|`[^`]+`|\[[^\]\n]+\]\(https?://[^\s<>]+\))")
_LINK = re.compile(r"\[([^\]\n]+)\]\((https?://[^\s<>]+)\)")
_TABLE_RULE = re.compile(r"\|[-| :]+\|")
_HEADING = re.compile(r"(#{1,4}) (.*)")
_CLAUSE = re.compile(r"Điều\s+\d+[.:]?")


def markdown_blocks(md: str) -> list[tuple[str, object]]:
    """(kind, value) blocks for the subset of Markdown the report uses."""
    blocks: list[tuple[str, object]] = []
    for line in format_display_dates(md).splitlines():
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
        elif re.fullmatch(r"\*\*.+\*\*", s):
            blocks.append(("label", s))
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
    for s in (line.strip() for line in format_display_dates(text).splitlines()):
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
        if link := _LINK.fullmatch(part):
            hyperlink = OxmlElement("w:hyperlink")
            hyperlink.set(qn("r:id"), paragraph.part.relate_to(link[2], RELATIONSHIP_TYPE.HYPERLINK, is_external=True))
            run = OxmlElement("w:r")
            props = OxmlElement("w:rPr")
            color = OxmlElement("w:color")
            color.set(qn("w:val"), "1E3A8A")
            underline = OxmlElement("w:u")
            underline.set(qn("w:val"), "single")
            props.extend([color, underline])
            run.append(props)
            text_node = OxmlElement("w:t")
            text_node.text = link[1]
            run.append(text_node)
            hyperlink.append(run)
            paragraph._p.append(hyperlink)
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
    for section in doc.sections:
        section.page_width, section.page_height = Cm(21), Cm(29.7)
        section.top_margin = section.bottom_margin = Cm(2)
        section.left_margin = section.right_margin = Cm(2)
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        footer.add_run("Trang ")
        field = OxmlElement("w:fldSimple")
        field.set(qn("w:instr"), "PAGE")
        footer._p.append(field)
    for name, size in (("Normal", 12), ("Heading 1", 18), ("Heading 2", 15), ("Heading 3", 13), ("Heading 4", 12), ("Quote", 12), ("List Bullet", 12), ("List Bullet 2", 12), ("Footer", 10)):
        style = doc.styles[name]
        style.font.name, style.font.size = "Times New Roman", Pt(size)
        fonts = style.element.rPr.rFonts
        for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{attr}"), None)
        style.font.color.rgb = RGBColor(0, 0, 0)
        style.paragraph_format.line_spacing = 1.15
        style.paragraph_format.space_after = Pt(6)
        if name.startswith("Heading"):
            style.font.bold = True
            style.font.italic = False
            style.paragraph_format.space_before = Pt(14 if name != "Heading 4" else 9)
            style.paragraph_format.keep_with_next = True
    doc.styles["Quote"].font.italic = False
    doc.styles["Quote"].paragraph_format.left_indent = Cm(.6)
    for kind, value in blocks:
        if kind == "table":
            table = doc.add_table(rows=0, cols=max(len(row) for row in value))
            table.style = "Table Grid"
            table.autofit = False
            widths = (8, 3, 6) if len(table.columns) == 3 else [17 / len(table.columns)] * len(table.columns)
            for i, row in enumerate(value):
                cells = table.add_row().cells
                props = cells[0]._tc.getparent().get_or_add_trPr()
                props.append(OxmlElement("w:cantSplit"))
                if i == 0:
                    props.append(OxmlElement("w:tblHeader"))
                for col, (cell, text) in enumerate(zip(cells, row)):
                    cell.width = Cm(widths[col])
                    _add_runs(cell.paragraphs[0], text, bold=i == 0)
                    cell.paragraphs[0].paragraph_format.keep_with_next = i == 0
                    cell.paragraphs[0].paragraph_format.space_after = Pt(4)
                    cell.paragraphs[0].paragraph_format.line_spacing = 1.05
                    for run in cell.paragraphs[0].runs:
                        run.font.size = Pt(10.5)
                    if i == 0:
                        shade = OxmlElement("w:shd")
                        shade.set(qn("w:fill"), "E7E6E6")
                        cell._tc.get_or_add_tcPr().append(shade)
            continue
        if kind in ("h1", "h2", "h3", "h4"):
            paragraph = doc.add_heading(level=int(kind[1]))
            if kind == "h2" and value.startswith(("2. ", "3. ", "4. ")):
                paragraph.paragraph_format.page_break_before = True
        else:
            paragraph = doc.add_paragraph(style=_DOCX_STYLE.get(kind))
        if kind == "title":
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if kind == "clause":
            paragraph.paragraph_format.space_before = Pt(8)
        _add_runs(paragraph, value, bold=kind == "title", italic=kind == "note")
        paragraph.paragraph_format.widow_control = True
        if kind == "label":
            paragraph.paragraph_format.keep_with_next = True
        if kind == "note":
            for run in paragraph.runs:
                run.font.size = Pt(11)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def _inline_html(text: str) -> str:
    out = []
    for i, part in enumerate(_INLINE.split(text)):
        if link := _LINK.fullmatch(part):
            out.append(f'<a href="{html.escape(link[2], quote=True)}">{html.escape(link[1])}</a>')
        elif i % 2 == 0:
            out.append(html.escape(part))
        elif part.startswith("**"):
            out.append(f"<strong>{html.escape(part[2:-2])}</strong>")
        else:
            out.append(f"<code>{html.escape(part[1:-1])}</code>")
    return "".join(out)


_HTML_TAG = {
    "h1": "h1", "h2": "h2", "h3": "h3", "h4": "h4", "p": "p", "quote": "blockquote",
    "title": 'p class="title"', "clause": 'p class="clause"', "note": 'p class="note"',
    "label": 'p class="label"',
    "li": 'p class="li"', "li2": 'p class="li li2"',
}
_CSS = """
@page { size: A4; margin: 2cm; }
body { font: 12pt/1.5 "Times New Roman", serif; color: #000; background: #fff; margin: 0 auto; max-width: 17cm; }
h1 { font-size: 18pt; margin-bottom: .5em; } h2 { font-size: 15pt; margin-top: 1.5em; border-bottom: 1px solid #999; padding-bottom: .3em; } h3 { font-size: 13pt; margin-top: 1.5em; } h4 { font-size: 12pt; margin: 1em 0 .35em; }
p { margin: .4em 0; orphans: 2; widows: 2; } .title { text-align: center; font-weight: bold; } .clause { margin-top: .8em; }
.li::before { content: "• "; } .li { padding-left: 1em; } .li2 { padding-left: 2.2em; }
blockquote { margin: .35em 0 .35em .6cm; padding-left: .4cm; border-left: 2px solid #888; white-space: pre-wrap; }
.note { font-style: italic; color: #444; margin-top: 1.5em; }
table { border-collapse: collapse; width: 100%; margin: .5em 0; font-size: 11pt; }
th, td { border: 1px solid #888; padding: 4px 6px; text-align: left; vertical-align: top; }
h1, h2, h3, h4, .clause, .label { break-after: avoid-page; } tr { break-inside: avoid; }
.report-section { break-before: page; }
thead { display: table-header-group; } th:first-child { width: 47%; }
@media screen { body { padding: 2cm; } }
@media print { body { max-width: none; } }
"""


def to_html(blocks: list[tuple[str, object]], title: str) -> str:
    body = []
    for kind, value in blocks:
        if kind == "table":
            rows = []
            for i, row in enumerate(value):
                cell = "th" if i == 0 else "td"
                rows.append("<tr>" + "".join(f"<{cell}>{_inline_html(text)}</{cell}>" for text in row) + "</tr>")
            body.append(f"<table><thead>{rows[0]}</thead><tbody>{''.join(rows[1:])}</tbody></table>")
            continue
        tag = _HTML_TAG[kind]
        if kind == "h2" and value.startswith("2. "):
            tag += ' class="report-section"'
        body.append(f"<{tag}>{_inline_html(value)}</{tag.split()[0]}>")
    return (
        f'<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
        f"<style>{_CSS}</style></head><body>{''.join(body)}</body></html>"
    )
