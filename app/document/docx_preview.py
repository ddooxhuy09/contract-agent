"""Read-only HTML preview of an uploaded Word document."""

from base64 import b64encode
from html import escape
from zipfile import BadZipFile, ZipFile

from docx import Document
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT

from app.domain.errors import ValidationError


_MAX_BYTES = 64 * 1024 * 1024
_IMAGE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp", "image/bmp"}
_TAGS = {"p": "p", "tbl": "table", "tr": "tr", "tc": "td"}
_CONTAINERS = {*_TAGS, "body", "hdr", "ftr", "r", "hyperlink", "sdt", "sdtContent", "ins", "smartTag"}
_ALIGN = {"center": "center", "right": "right", "both": "justify"}
_STYLE = """
body { margin: 0 auto; padding: clamp(16px, 5vw, 48px); max-width: 48rem;
       font: 17px/1.6 "Times New Roman", serif; color: #182238; overflow-wrap: anywhere }
p { margin: 0 0 .55em; white-space: pre-wrap; min-height: 1em }
table { border-collapse: collapse; width: 100%; margin-bottom: .75em }
td { border: 1px solid #aab2be; padding: .35em; vertical-align: top }
td p:last-child { margin-bottom: 0 }
img { max-width: 100%; height: auto; vertical-align: middle }
"""


def docx_preview(path: str) -> str:
    # Bound both ZIP expansion and repeated references to the same large picture.
    try:
        with ZipFile(path) as archive:
            if sum(item.file_size for item in archive.infolist()) > _MAX_BYTES:
                raise ValidationError("Tệp DOCX quá lớn để xem trước.")
        doc = Document(path)
    except (BadZipFile, KeyError, SyntaxError) as exc:
        raise ValidationError("Không đọc được tệp DOCX. Vui lòng kiểm tra lại tệp gốc.") from exc
    remaining = _MAX_BYTES

    def picture(node, part):
        nonlocal remaining
        blip = next(node.iter(qn("a:blip")), None)
        if blip is not None:
            rid = blip.get(qn("r:embed"))
        else:
            legacy = node.find(".//{urn:schemas-microsoft-com:vml}imagedata")
            rid = legacy.get(qn("r:id")) if legacy is not None else None
        rel = part.rels.get(rid)
        if not rel or rel.is_external or rel.reltype != RT.IMAGE or rel.target_part.content_type not in _IMAGE_TYPES:
            return "[Không thể hiển thị ảnh này]"
        image = rel.target_part
        remaining -= len(image.blob)
        if remaining < 0:
            raise ValidationError("Dung lượng ảnh trong DOCX quá lớn để xem trước.")
        extent = next(node.iter(qn("wp:extent")), None)
        # Word uses 9,525 English Metric Units per CSS pixel.
        cx = extent.get("cx", "") if extent is not None else ""
        width = f' width="{max(1, round(int(cx) / 9525))}"' if cx.isdecimal() else ""
        props = next(node.iter(qn("wp:docPr")), None)
        alt = props.get("descr") if props is not None else None
        data = b64encode(image.blob).decode("ascii")
        return f'<img{width} alt="{escape(alt or "Ảnh trong hợp đồng")}" src="data:{image.content_type};base64,{data}">'

    def render(node, part):
        if not isinstance(node.tag, str):
            return ""
        name = node.tag.rsplit("}", 1)[-1]
        if name == "t":
            return escape(node.text or "")
        if name in ("br", "cr", "tab"):
            return "\t" if name == "tab" else "<br>"
        if name in ("drawing", "pict"):
            return picture(node, part)
        if name == "AlternateContent":
            choice = node.find("{http://schemas.openxmlformats.org/markup-compatibility/2006}Choice")
            return "".join(render(child, part) for child in choice) if choice is not None else ""
        if name not in _CONTAINERS:
            return ""
        content = "".join(render(child, part) for child in node)
        if name == "r":
            for prop, tag in (("b", "strong"), ("i", "em"), ("u", "u"), ("strike", "s")):
                style = node.find(f'{qn("w:rPr")}/{qn("w:" + prop)}')
                if style is not None and style.get(qn("w:val")) not in ("0", "false", "off", "none"):
                    content = f"<{tag}>{content}</{tag}>"
        if name not in _TAGS:
            return content
        attrs = ""
        if name == "p":
            align = node.find(f'{qn("w:pPr")}/{qn("w:jc")}')
            if align is not None and align.get(qn("w:val")) in _ALIGN:
                attrs = f' style="text-align:{_ALIGN[align.get(qn("w:val"))]}"'
        if name == "tc" and node.grid_span > 1:
            attrs = f' colspan="{node.grid_span}"'
        tag = _TAGS[name]
        return f"<{tag}{attrs}>{content}</{tag}>"

    def section(kind):
        return "".join(render(rel.target_part.element, rel.target_part) for rel in doc.part.rels.values()
                       if rel.reltype == kind and not rel.is_external)

    body = section(RT.HEADER) + render(doc.element.body, doc.part) + section(RT.FOOTER)
    return (
        '<!doctype html><html lang="vi"><head><meta charset="utf-8">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'">'
        f'<title>Hợp đồng DOCX</title><style>{_STYLE}</style></head><body>{body}</body></html>'
    )
