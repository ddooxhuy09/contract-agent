"""Contract chunking by structure, like the law corpus but simpler.

Header → «Preamble» / «Căn cứ» / «Bên A» / «Bên B»; body → one unit per Điều; after the last Điều
→ «Chữ ký» / «Phụ lục». The size budget is the embedding model's own limit
(``embedding_max_seq_length`` tokens, counted with its tokenizer), so no chunk is truncated when
embedded. A Điều over it is cut between khoản (a paragraph with its điểm a), b)…, or 1.1./1.2. on a
one-line Điều), a khoản over it between its điểm, then sentences, then words. Cuts are exact,
without overlap; every later part starts with the Điều heading line so it reads on its own, and
``join_clause_parts`` drops that line when rebuilding.
"""

import re
import unicodedata
from collections.abc import Callable

from langchain_core.documents import Document

from app.agents.clause_text import signature_start, split_segments
from app.core.settings import get_settings
from app.infrastructure.embeddings.tokens import count_tokens

# clause_number of the non-Điều sections; every other label is a Điều (or Mục / Khoản) number.
SECTION_LABELS = ("Preamble", "Căn cứ", "Bên A", "Bên B", "Chữ ký", "Phụ lục")

# Legacy pattern: "Điều 1." anywhere in the text (punctuation required).
_ARTICLE_PATTERN = re.compile(
    r"(?:(?:Điều|ĐIỀU)\s+(\d+)[\.:\-\)]\s*)",
)
# Line-anchored heading: "Điều 1" alone on a line, or "Điều 1. Title" / "ĐIỀU 2:".
# Anchoring avoids cutting at in-sentence references such as "theo Điều 5. ".
# A wrapped reference can still start a line ("Điều 8, khoản 4 Điều 10 … của Hợp đồng"): a comma,
# semicolon or connector word right after the number marks a reference, not a heading.
_LINE_ARTICLE_PATTERN = re.compile(
    r"^[ \t]*(?:Điều|ĐIỀU|ĐIÊU|Điêu)[ \t]+(\d+)(?!\w)"
    r"(?![ \t]*(?:[,;]|(?:của|và|hoặc|khoản|điểm|này|theo|tại|trong)(?!\w)))"
    r"[ \t]*(?:[\.:\-\)][ \t]*)?(?=\S|$)",
    re.MULTILINE,
)
# Fallback heading levels used only when the text has no Điều heading at all.
# Standalone line only ("Mục A", "Khoản B") so in-text references never split.
_SECTION_PATTERNS = (
    re.compile(r"^[ \t]*(?:Mục|MỤC)[ \t]+(\d+|[A-ZĐ])[ \t]*[\.:\-\)]?[ \t]*$", re.MULTILINE),
    re.compile(r"^[ \t]*(?:Khoản|KHOẢN)[ \t]+(\d+|[A-ZĐ])[ \t]*[\.:\-\)]?[ \t]*$", re.MULTILINE),
)

# A line that belongs to the khoản above it: điểm «a)», «(i)», or a bullet.
_DIEM_LINE = re.compile(r"^[ \t]*(?:[a-zđ]\)|\((?:[ivxlc]+|[a-zđ])\)|[-•+*][ \t])", re.IGNORECASE)
# «1.1. » / «2.3.1. » inside a one-line Điều starts a new khoản (a lone «1.» or «8.500.000» never does).
_INLINE_KHOAN = re.compile(r"\s+(?=(?:\d{1,2}\.){2,3}\s)")

# Header sections, found at line starts.
_CAN_CU_LINE = re.compile(r"^[ \t]*[-•*]?[ \t]*\**[ \t]*Căn[ \t]+cứ(?!\w)", re.MULTILINE | re.IGNORECASE)
_PARTY_LINES = (
    ("Bên A", re.compile(
        r"^[ \t]*[-•*]?[ \t]*\**[ \t]*(?:Bên[ \t]+A|Người[ \t]+sử[ \t]+dụng[ \t]+lao[ \t]+động)(?!\w)",
        re.MULTILINE | re.IGNORECASE,
    )),
    ("Bên B", re.compile(
        r"^[ \t]*[-•*]?[ \t]*\**[ \t]*(?:Bên[ \t]+B|Người[ \t]+lao[ \t]+động)(?!\w)",
        re.MULTILINE | re.IGNORECASE,
    )),
)
# «PHỤ LỤC 01» on its own line after the last Điều (upper case, so «Phụ lục hợp đồng là…» never matches).
_ANNEX_LINE = re.compile(r"^[ \t]*\**[ \t]*PHỤ[ \t]+LỤC(?:[ \t]+(\d+))?(?!\w)", re.MULTILINE)
_HEADING_CHARS = 150


def find_headings(text: str) -> list:
    """Return heading matches (group 1 = clause label), preferring Điều, then Mục, then Khoản."""
    annex = _ANNEX_LINE.search(text)
    if annex:
        text = text[:annex.start()]
    for pattern in (_LINE_ARTICLE_PATTERN, *_SECTION_PATTERNS, _ARTICLE_PATTERN):
        matches = list(pattern.finditer(text))
        if matches:
            return matches
    return []


def annex_units(text: str) -> list[tuple[str, str]]:
    """Keep numbered annex items distinct from the main contract's Điều numbers."""
    headings = list(_ANNEX_LINE.finditer(text))
    units = []
    for i, heading in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
        body = text[heading.start():end].strip()
        sig = signature_start(body)
        if sig is not None:
            body = body[:sig].rstrip()
        number = heading.group(1) or f"{i + 1:02d}"
        items = list(re.finditer(r"^[ \t]*(?:Điều[ \t]+)?(\d+)[.:][ \t]+(?=\S)", body, re.M))
        if not items:
            units.append((f"PHỤ LỤC {number}", body))
            continue
        preamble = body[:items[0].start()].rstrip()
        for j, item in enumerate(items):
            stop = items[j + 1].start() if j + 1 < len(items) else len(body)
            units.append((f"PL{number}.{item.group(1)}", preamble + "\n" + body[item.start():stop].strip()))
    return units


def clause_heading(text: str) -> str:
    """First segment of a Điều («Điều 8. Bảo mật thông tin»), the line repeated on its later parts."""
    segments = split_segments(text.strip())
    return segments[0][0].strip()[:_HEADING_CHARS] if segments else ""


def join_clause_parts(parts: list[str]) -> str:
    """Rebuild one Điều from its stored parts, dropping the heading line repeated on parts 2..n.

    Exact, except inside a single "word" longer than the whole token budget (no space to cut at),
    where a newline marks the cut.
    """
    if not parts:
        return ""
    prefix = clause_heading(parts[0]) + "\n"
    out = parts[0]
    for part in parts[1:]:
        body = part[len(prefix):] if part.startswith(prefix) else part
        # A part keeps the whitespace it was cut at; older rows were stored stripped, so they get a newline.
        out += body if out[-1:].isspace() else "\n" + body
    return out


def _khoan_units(text: str) -> list[str]:
    """Cut ``text`` into khoản blocks without dropping a character."""
    units: list[str] = []
    for line in text.splitlines(keepends=True):
        if units and _DIEM_LINE.match(line):
            units[-1] += line
        else:
            units.append(line)
    out: list[str] = []
    for unit in units:
        start = 0
        for m in _INLINE_KHOAN.finditer(unit):
            out.append(unit[start:m.end()])
            start = m.end()
        out.append(unit[start:])
    return [u for u in out if u]


Fits = Callable[[str], bool]


def _fits_within(prefix: str, budget: int) -> Fits:
    """Whether ``prefix + text`` (exactly what is stored and embedded) stays within ``budget`` tokens."""
    return lambda text: count_tokens(prefix + text) <= budget


def _longest_fitting(text: str, fits: Fits) -> int:
    """Length of the longest prefix of ``text`` that fits, ended at a space when one is in reach."""
    lo, hi = 1, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if fits(text[:mid]):
            lo = mid
        else:
            hi = mid - 1
    space = text.rfind(" ", 0, lo)
    return space + 1 if space > 0 and lo < len(text) else lo


def _split_to_fit(unit: str, fits: Fits) -> list[str]:
    """A khoản too long for one chunk: by line (its điểm), then by sentence, then by words."""
    lines = unit.splitlines(keepends=True)
    if len(lines) > 1:
        return _pack(lines, fits)
    segments = [seg + sep for seg, sep in split_segments(unit)]
    if len(segments) > 1:
        return _pack(segments, fits)
    pieces = []
    while unit:
        n = _longest_fitting(unit, fits)
        pieces.append(unit[:n])
        unit = unit[n:]
    return pieces


def _pack(units: list[str], fits: Fits) -> list[str]:
    """Group consecutive units into the fewest parts that each fit."""
    parts: list[str] = []
    current = ""
    for unit in units:
        for piece in [unit] if fits(unit) else _split_to_fit(unit, fits):
            if current and not fits(current + piece):
                parts.append(current)
                current = ""
            current += piece
    if current:
        parts.append(current)
    return parts


def _emit(documents: list, contract_id: str, label: str, text: str, budget: int) -> None:
    """Append the parts of one unit (a Điều or a section) under the same clause_number.

    Every part, heading line included, is at most ``budget`` tokens: what the embedding model reads.
    """
    text = text.strip()
    if not text:
        return
    heading = clause_heading(text)
    prefix = f"{heading}\n" if heading else ""
    # Parts keep the whitespace they were cut at (``text`` is stripped, so the last one has none):
    # join_clause_parts then rebuilds the unit exactly, however deep the cut went.
    parts = _pack(_khoan_units(text), _fits_within(prefix, budget))
    for i, part in enumerate(p for p in parts if p.strip()):
        if i and prefix:  # always, so join_clause_parts strips exactly what was added here
            part = prefix + part
        documents.append(Document(
            page_content=part,
            metadata={"contract_id": contract_id, "clause_number": label, "chunk_index": len(documents) + 1, "part": i + 1},
        ))


def _header_sections(header: str) -> list[tuple[str, str]]:
    """``[(label, text)]`` of the text before Điều 1: «Căn cứ» lines and each party's block."""
    cuts: list[tuple[int, str]] = []
    can_cu = list(_CAN_CU_LINE.finditer(header))
    party_a = _PARTY_LINES[0][1].search(header)
    party_b = _PARTY_LINES[1][1].search(header, party_a.end()) if party_a else None
    if can_cu:
        cuts.append((can_cu[0].start(), "Căn cứ"))
        end = header.find("\n", can_cu[-1].start())
        first_party = party_a.start() if party_a else len(header)
        if end != -1 and end + 1 < first_party:
            cuts.append((end + 1, "Preamble"))  # e.g. «Hôm nay ngày …, tại …»
    if party_a:
        cuts.append((party_a.start(), "Bên A"))
    if party_b:
        cuts.append((party_b.start(), "Bên B"))
    cuts.sort()
    sections = [("Preamble", header[: cuts[0][0]] if cuts else header)]
    for (start, label), nxt in zip(cuts, [*cuts[1:], (len(header), "")]):
        sections.append((label, header[start:nxt[0]]))
    return sections


def _tail_sections(last: str) -> list[tuple[str, int]]:
    """``[(label, offset)]`` of the signature block and annex that follow the body of the last Điều."""
    cuts = []
    sig = signature_start(last)
    if sig is not None:
        cuts.append(("Chữ ký", sig))
    annex = _ANNEX_LINE.search(last, sig or 0)
    if annex and annex.start() > 0:
        cuts.append(("Phụ lục", annex.start()))
    return sorted(cuts, key=lambda c: c[1])


def last_clause_body(last: str) -> str:
    """The last Điều without the signature block / annex that follow it."""
    tail = _tail_sections(last)
    return last[: tail[0][1]] if tail else last


def chunk_by_clause(text: str, contract_id: str) -> list[Document]:
    """Chunk contract text by structure (see module docstring)."""
    budget = get_settings().embedding_max_seq_length
    text = unicodedata.normalize("NFC", text)
    documents: list[Document] = []

    matches = find_headings(text)
    if not matches:
        for part in _pack(_khoan_units(text), _fits_within("", budget)):
            if part.strip():
                n = str(len(documents) + 1)
                documents.append(Document(
                    page_content=part.strip(),
                    metadata={"contract_id": contract_id, "clause_number": n, "chunk_index": int(n), "part": 1},
                ))
        return documents

    for label, section in _header_sections(text[: matches[0].start()]):
        _emit(documents, contract_id, label, section, budget)
    for i, m in enumerate(matches[:-1]):
        _emit(documents, contract_id, m.group(1), text[m.start():matches[i + 1].start()], budget)
    last = text[matches[-1].start():]
    tail = _tail_sections(last)
    _emit(documents, contract_id, matches[-1].group(1), last_clause_body(last), budget)
    for (label, start), nxt in zip(tail, [*tail[1:], ("", len(last))]):
        section = last[start:nxt[1]]
        if label == "Phụ lục":
            for number, body in annex_units(section):
                _emit(documents, contract_id, number, body, budget)
        else:
            _emit(documents, contract_id, label, section, budget)
    return documents
