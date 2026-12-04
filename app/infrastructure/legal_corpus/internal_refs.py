"""Extract same-document Điều/Khoản/Điểm/Chương citations → legal_path_relations."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from app.infrastructure.legal_corpus.muc_luc_paths import MucLucIndex, MucLucNode

# Longest-first roman (XIII before X).
_ROMAN: list[tuple[str, int]] = [
    ("XXVI", 26),
    ("XXV", 25),
    ("XXIV", 24),
    ("XXIII", 23),
    ("XXII", 22),
    ("XXI", 21),
    ("XX", 20),
    ("XIX", 19),
    ("XVIII", 18),
    ("XVII", 17),
    ("XVI", 16),
    ("XV", 15),
    ("XIV", 14),
    ("XIII", 13),
    ("XII", 12),
    ("XI", 11),
    ("IX", 9),
    ("VIII", 8),
    ("VII", 7),
    ("VI", 6),
    ("IV", 4),
    ("V", 5),
    ("III", 3),
    ("II", 2),
    ("X", 10),
    ("I", 1),
]
_ROMAN.sort(key=lambda kv: len(kv[0]), reverse=True)

# Citation points at another named instrument: "… của Luật … số 41/2019/QH14"
_EXTERNAL_AFTER = re.compile(
    r"^\s+của\s+(?:Luật|Bộ\s*luật|Nghị\s*định|Thông\s*tư|Nghị\s*quyết)"
    r"(?!\s+này\b)[^.]{0,80}?\bsố\s+\d{1,4}/\d{4}/",
    re.IGNORECASE,
)
_EXTERNAL_BEFORE = re.compile(
    r"(?:Luật|Bộ\s*luật|Nghị\s*định|Thông\s*tư|Nghị\s*quyết)"
    r"[^.]{0,60}?\bsố\s+\d{1,4}/\d{4}/[A-ZĐ0-9.\-]+\s*$",
    re.IGNORECASE,
)
# "… Điều 13 Luật Hòa giải", "… Điều 22 Quyết định số 39/2008" (no "của"/số needed).
# Case-sensitive: lowercase "quyết định"/"luật" are ordinary words.
_DOC_TYPE = (
    r"(?:Luật|Bộ\s+[Ll]uật|Nghị\s+định|Nghị\s+quyết|Thông\s+tư(?:\s+liên\s+tịch)?"
    r"|Quyết\s+định|Pháp\s+lệnh|Hiến\s+pháp|Chỉ\s+thị)"
)
_EXTERNAL_NUMBERED = re.compile(
    rf"^\s*(?:của\s+)?{_DOC_TYPE}\b[^.\n;:]{{0,100}}?(?:\bsố\s+)?\d{{1,5}}/\d{{4}}/",
    re.IGNORECASE,
)
_EXTERNAL_NAMED = re.compile(
    rf"^\s*,?\s*(?:của\s+)?{_DOC_TYPE}\b(?!\s+(?:này|nói\s+trên|trên)\b)(?!\s*(?:[.,;:)]|$))"
)
# Skip a following citation chain: "Điều 9, Điều 13 của Luật Đất đai".
_TRAILING_CITES = re.compile(
    r"^(?:\s*(?:,|\bvà\b|\bhoặc\b)\s*(?:các\s+)?(?:Điều|điều|khoản|Khoản|điểm|Điểm)\s+\w+)+"
)
# Amending clauses cite the amended instrument: "Khoản 1 Điều 10 được sửa đổi…",
# "Sửa đổi, bổ sung các khoản 1, 2 Điều 178", "bổ sung khoản 6 vào sau khoản 5 Điều 8".
_AMEND = r"(?:sửa\s+đổi|bổ\s+sung|bãi\s+bỏ|thay\s+thế|đính\s+chính|h[uủ]ỷ?\s+bỏ)"
_AMEND_AFTER = re.compile(rf"^\s*(?:được\s+|đã\s+được\s+)?{_AMEND}", re.IGNORECASE)
_AMEND_BEFORE = re.compile(
    rf"(?:{_AMEND}\s*(?:,\s*{_AMEND}\s*)?(?:toàn\s+bộ\s+|một\s+số\s+|các\s+)?"
    r"(?:(?:điểm|khoản|điều)\s*,?\s*)*(?:của\s+)?"
    r"|\bvào\s+(?:sau\s+|trước\s+|cuối\s+)?)$",
    re.IGNORECASE,
)

_POINT_LETTER = r"[a-zđ]"
_ROMAN_OR_INT = r"(?:XXVI|XXV|XXIV|XXIII|XXII|XXI|XX|XIX|XVIII|XVII|XVI|XV|XIV|XIII|XII|XI|IX|VIII|VII|VI|IV|V|III|II|X|I|\d+)"

# Longest-first citation patterns (structural targets).
# Lists share the trailing khoản/Điều: "điểm a và điểm b khoản 1 Điều 3",
# "điểm a, b và c khoản 1 Điều 3", "khoản 1, khoản 2 và 3 Điều 3", "khoản 2; điểm đ
# khoản 3 Điều này", "điểm a đến điểm d khoản 1", "điểm e, khoản 2, Điều 14",
# "khoản 1 của Điều này". Without a trailing Điều the article is the source's own
# ("điểm b khoản này", "điểm a khoản 1"); separators never cross a line.
_SEP = r"[ \t]*(?:,|;|\bvà\b|\bhoặc\b)(?:[ \t]*(?:và|hoặc)\b)?[ \t]*"
_RANGE = r"[ \t]+đến[ \t]+"
_LETTER = rf"{_POINT_LETTER}(?![A-Za-zÀ-ỹđĐ])"
_POINTS = rf"(?<![A-Za-zÀ-ỹđĐ])(?:các\s+)?điểm\s*{_LETTER}(?:(?:{_SEP}|{_RANGE})(?:điểm\s*)?{_LETTER})*"
_CLAUSE_NUMS = (
    rf"(?:\d+(?:(?:{_SEP}|{_RANGE})(?:khoản\s*)?\d+)*(?![\dA-Za-zÀ-ỹ])|này\b)"
)
_CLAUSE_ITEM = rf"(?:{_POINTS},?\s+(?:của\s+)?)?(?<![A-Za-zÀ-ỹđĐ])(?<![Tt]ài\s)(?:các\s+)?khoản\s*{_CLAUSE_NUMS}"
_PAT_CLAUSE_LIST_ART = re.compile(
    rf"{_CLAUSE_ITEM}(?:{_SEP}{_CLAUSE_ITEM})*(?:,?\s+(?:của\s+)?điều\s+(\d+|này)\b)?",
    re.IGNORECASE,
)
_RE_CLAUSE_ITEM = re.compile(
    rf"(?:({_POINTS}),?\s+(?:của\s+)?)?(?<![A-Za-zÀ-ỹđĐ])(?<![Tt]ài\s)(?:các\s+)?khoản\s*({_CLAUSE_NUMS})",
    re.IGNORECASE,
)
_RE_LETTER_TOK = re.compile(
    r"(?<![A-Za-zÀ-ỹđĐ])(đến|[a-zđ])(?![A-Za-zÀ-ỹđĐ])", re.IGNORECASE
)
_LETTER_ORDER = "a b c d đ e g h i k l m n o p q r s t u v x y".split()
# A bare "điểm a khoản 1" followed by these points into an appendix/other structure.
_BARE_NOT_ARTICLE = re.compile(
    r"^\s*(?:của\s+)?(?:Mục|mục|Phần|phần|Phụ\s+lục|phụ\s+lục|Chương|chương|Biểu|biểu)\b"
)


def _expand(tokens: list[str], order: list[str] | None = None) -> list[str]:
    """``["1", "đến", "3", "5"]`` → ``["1", "2", "3", "5"]`` (letters use ``order``)."""
    out: list[str] = []
    i = 0
    while i < len(tokens):
        if tokens[i] == "đến" and out and i + 1 < len(tokens):
            lo, hi = out[-1], tokens[i + 1]
            if order is None:
                out.extend(str(n) for n in range(int(lo) + 1, int(hi) + 1))
            elif lo in order and hi in order:
                out.extend(order[order.index(lo) + 1 : order.index(hi) + 1])
            i += 2
            continue
        if tokens[i] != "đến":
            out.append(tokens[i])
        i += 1
    return out


# Article heading labels ("Điều 4." in "Điều 4. Tên điều", "## **Điều 5. …**") are not
# citations; the title after the label is kept (it may cite "khoản 1 Điều 1 Thông tư này").
_ARTICLE_HEADING = re.compile(
    rf"^[ \t#*]*Điều\s+\d+{_POINT_LETTER}?\s*\.", re.IGNORECASE | re.MULTILINE
)
_PAT_ART_RANGE = re.compile(
    r"(?:các\s+)?(?:điều|Điều)\s+(?:từ\s+(?:Điều\s+)?)?(\d+)\s+đến\s+(?:Điều\s+)?(\d+)",
    re.IGNORECASE,
)
_PAT_ARTS_LIST = re.compile(
    r"(?:các\s+)?(?:điều|Điều)\s+(\d+(?:\s*(?:,|\bvà\b|\bhoặc\b)\s*(?:Điều\s+)?\d+)+)",
    re.IGNORECASE,
)
_PAT_ART = re.compile(
    r"(?<![A-Za-zÀ-ỹ])(?:Điều|điều)\s+(\d+|này)\b",
    re.IGNORECASE,
)
_PAT_CHAPTER = re.compile(
    rf"(?<![A-Za-zÀ-ỹ])(?:Chương|chương)\s+({_ROMAN_OR_INT})\b",
    re.IGNORECASE,
)
_CLAUSE_THIS = re.compile(
    r"(?:khoản|Khoản)\s+(\d+|này)\s+(?:Điều|điều)\s+này",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class StructuralRef:
    """Unresolved structural suffix pieces (no doc root)."""

    article: int | None = None  # None = "Điều này"
    clause: int | None = None
    point: str | None = None
    chapter: int | None = None
    use_source_article: bool = False
    use_source_clause: bool = False


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").replace("\u00a0", " ")


def _roman_or_int(token: str) -> int | None:
    t = (token or "").strip()
    if not t:
        return None
    if t.isdigit():
        return int(t)
    up = t.upper()
    for roman, val in _ROMAN:
        if up == roman:
            return val
    values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    if not re.fullmatch(r"[IVXLCDM]+", up):
        return None
    total = sum(
        -values[c] if i + 1 < len(up) and values[c] < values[up[i + 1]] else values[c]
        for i, c in enumerate(up)
    )
    if not 0 < total < 4000:
        return None
    remaining = total
    canonical = ""
    for value, token in [
        (1000, "M"),
        (900, "CM"),
        (500, "D"),
        (400, "CD"),
        (100, "C"),
        (90, "XC"),
        (50, "L"),
        (40, "XL"),
        (10, "X"),
        (9, "IX"),
        (5, "V"),
        (4, "IV"),
        (1, "I"),
    ]:
        count, remaining = divmod(remaining, value)
        canonical += token * count
    return total if canonical == up else None


def _point_token(letter: str) -> str:
    ch = (letter or "").lower()
    return "dd" if ch == "đ" else ch


def _path_root(ltree_path: str) -> str:
    """``96122.P1.C1.D14.K1`` → ``96122``."""
    return (ltree_path or "").split(".", 1)[0]


def _source_article_num(source_path: str) -> int | None:
    for p in reversed(source_path.split(".")):
        if re.fullmatch(r"D\d+", p):
            return int(p[1:])
    return None


def _source_clause_num(source_path: str) -> int | None:
    for p in reversed(source_path.split(".")):
        if re.fullmatch(r"K\d+", p):
            return int(p[1:])
    return None


def citation_body(text: str, source_path: str) -> str:
    """Exclude neighboring provision headings that leak into persisted chunks."""
    article = _source_article_num(source_path)
    clause = _source_clause_num(source_path)
    point = source_path.rsplit(".", 1)[-1]
    out = []
    for line in text.splitlines(keepends=True):
        cleaned = line.replace("**", "").replace("__", "").lstrip(" #\t")
        art_match = re.match(r"Điều\s+(\d+)\s*\.", cleaned, re.I)
        clause_match = re.match(r"(\d+)\.\s", cleaned)
        point_match = re.match(r"([a-zđ])\)\s", cleaned, re.I)
        if article is not None and art_match and int(art_match[1]) != article:
            break
        if clause is not None and clause_match and int(clause_match[1]) > clause:
            break
        if (
            re.fullmatch(r"[a-z]+", point)
            and point_match
            and _point_token(point_match[1]) != point
        ):
            break
        out.append(line)
    return "".join(out)


def _window_has_external(text: str, start: int, end: int) -> bool:
    """Skip citations that attach to another named instrument by số hiệu."""
    after = text[end : end + 160].replace("[", "").replace("]", "")
    if re.match(rf"^\s*(?:của\s+)?{_DOC_TYPE}\s+này\b", after, re.I):
        return False
    if _EXTERNAL_NUMBERED.search(after):
        return True
    if _EXTERNAL_AFTER.search(after) or _AMEND_AFTER.search(after):
        return True
    chain = _TRAILING_CITES.match(after)
    tail = after[chain.end() :] if chain else after
    if _EXTERNAL_NAMED.search(tail) or _EXTERNAL_NUMBERED.search(tail):
        return True
    before = text[max(0, start - 120) : start]
    if _EXTERNAL_BEFORE.search(before) or _AMEND_BEFORE.search(before):
        return True
    return False


def normalize_citation_text(text: str) -> str:
    text = _nfc(text).translate(str.maketrans({c: "-" for c in "‐‑‒–—−"}))
    return re.sub(r"(?<=\w)[ \t]*([/-])[ \t]*(?=\w)", r"\1", text)


def external_list_spans(text: str) -> list[tuple[int, int]]:
    """Explicit instrument followed by 'tại:' governs the following list only."""
    pattern = rf"{_DOC_TYPE}[^.\n;:]{{0,140}}\d{{1,5}}/\d{{4}}/[\w.-]+[^.\n;:]{{0,80}}\btại\s*:\s*\n"
    spans = []
    for match in re.finditer(pattern, text, re.I):
        blank = re.search(r"\n[ \t]*\n", text[match.end() :])
        spans.append((match.end(), match.end() + blank.start() if blank else len(text)))
    return spans


def parse_internal_refs(
    text: str, *, allow_external: bool = False
) -> list[StructuralRef]:
    """Parse citation phrases from chunk body (same-doc only)."""
    body = normalize_citation_text(text)
    if not allow_external:
        for start, end in reversed(external_list_spans(body)):
            body = body[:start] + " " * (end - start) + body[end:]
    body = _ARTICLE_HEADING.sub("", body)
    if not body.strip():
        return []

    occupied: list[tuple[int, int]] = []
    refs: list[StructuralRef] = []

    def _claim(start: int, end: int) -> bool:
        for a, b in occupied:
            if start < b and end > a:
                return False
        occupied.append((start, end))
        return True

    def _add(m: re.Match[str], ref: StructuralRef) -> None:
        if not _claim(m.start(), m.end()):
            return
        if not allow_external and _window_has_external(body, m.start(), m.end()):
            return
        refs.append(ref)

    for m in _PAT_CLAUSE_LIST_ART.finditer(body):
        if not _claim(m.start(), m.end()):
            continue
        if not allow_external and _window_has_external(body, m.start(), m.end()):
            continue
        art_tok = (m.group(1) or "này").lower()
        art = None if art_tok == "này" else int(art_tok)
        bare = m.group(1) is None
        if bare and _BARE_NOT_ARTICLE.search(body[m.end() : m.end() + 40]):
            continue
        for item in _RE_CLAUSE_ITEM.finditer(m.group(0)):
            nums = item.group(2).lower()
            this_clause = nums == "này"
            # Bare "khoản 2" (no Điều, no điểm) is too often money/accounts: skip.
            if bare and not item.group(1) and not this_clause:
                continue
            clauses = (
                [None]
                if this_clause
                else [int(x) for x in _expand(re.findall(r"\d+|đến", nums))]
            )
            # Points belong to the first khoản of their item.
            letters = (
                _expand(
                    [t.lower() for t in _RE_LETTER_TOK.findall(item.group(1))],
                    _LETTER_ORDER,
                )
                if item.group(1)
                else []
            )
            for i, clause in enumerate(clauses):
                for pt in letters if i == 0 and letters else [None]:
                    refs.append(
                        StructuralRef(
                            article=art,
                            clause=clause,
                            point=_point_token(pt) if pt else None,
                            use_source_article=art is None,
                            use_source_clause=this_clause,
                        )
                    )

    for m in _CLAUSE_THIS.finditer(body):
        ctok = m.group(1).lower()
        _add(
            m,
            StructuralRef(
                use_source_article=True,
                clause=None if ctok == "này" else int(ctok),
                use_source_clause=(ctok == "này"),
            ),
        )

    for m in _PAT_ART_RANGE.finditer(body):
        a, b = int(m.group(1)), int(m.group(2))
        if a > b:
            a, b = b, a
        if not _claim(m.start(), m.end()):
            continue
        if not allow_external and _window_has_external(body, m.start(), m.end()):
            continue
        for n in range(a, b + 1):
            refs.append(StructuralRef(article=n))

    for m in _PAT_ARTS_LIST.finditer(body):
        nums = [int(x) for x in re.findall(r"\d+", m.group(0))]
        if not _claim(m.start(), m.end()):
            continue
        if not allow_external and _window_has_external(body, m.start(), m.end()):
            continue
        for n in nums:
            refs.append(StructuralRef(article=n))

    for m in _PAT_ART.finditer(body):
        tok = m.group(1).lower()
        if tok == "này":
            _add(m, StructuralRef(use_source_article=True))
        else:
            _add(m, StructuralRef(article=int(tok)))

    chapter_pattern = (
        re.compile(r"(?<![A-Za-zÀ-ỹ])Chương\s+([IVXLCDM]+|\d+)\b", re.I)
        if allow_external
        else _PAT_CHAPTER
    )
    for m in chapter_pattern.finditer(body):
        n = _roman_or_int(m.group(1))
        if n is None:
            continue
        _add(m, StructuralRef(chapter=n))

    return refs


def _index_by_article(index: MucLucIndex) -> dict[int, MucLucNode]:
    out: dict[int, MucLucNode] = {}
    ambiguous: set[int] = set()
    for n in index.nodes:
        if n.level != "Article":
            continue
        leaf = n.path.rsplit(".", 1)[-1]
        m = re.fullmatch(r"D(\d+)", leaf)
        if m:
            number = int(m.group(1))
            if number in out:
                ambiguous.add(number)
            out[number] = n
    for number in ambiguous:
        del out[number]
    return out


def _index_by_chapter(index: MucLucIndex) -> dict[int, MucLucNode]:
    out: dict[int, MucLucNode] = {}
    ambiguous: set[int] = set()
    for n in index.nodes:
        if n.level != "Chapter":
            continue
        leaf = n.path.rsplit(".", 1)[-1]
        m = re.fullmatch(r"C(\d+)", leaf)
        if m:
            number = int(m.group(1))
            if number in out:
                ambiguous.add(number)
            out[number] = n
    for number in ambiguous:
        del out[number]
    return out


def resolve_structural_ref(
    ref: StructuralRef,
    *,
    source_path: str,
    index: MucLucIndex,
    articles: dict[int, MucLucNode] | None = None,
    chapters: dict[int, MucLucNode] | None = None,
    nodes_by_path: dict[str, MucLucNode] | None = None,
) -> str | None:
    """Return structural path (no doc root), e.g. ``P1.C3.D14.K1.a``."""
    arts = articles if articles is not None else _index_by_article(index)
    chs = chapters if chapters is not None else _index_by_chapter(index)

    if ref.chapter is not None and ref.article is None and not ref.use_source_article:
        if ref.clause is None and ref.point is None:
            node = chs.get(ref.chapter)
            return node.path if node else None

    art_num = ref.article
    if ref.use_source_article or (
        art_num is None
        and (ref.clause is not None or ref.point is not None or ref.use_source_clause)
    ):
        art_num = _source_article_num(source_path)

    if art_num is None:
        return None

    # Never silently replace a missing provision with its parent.
    art = arts.get(art_num)
    if ref.use_source_article or ref.use_source_clause:
        parts = source_path.split(".")[1:]
        for i in range(len(parts) - 1, -1, -1):
            if re.fullmatch(r"D\d+", parts[i]):
                exact = ".".join(parts[: i + 1])
                art = (
                    nodes_by_path
                    if nodes_by_path is not None
                    else {n.path: n for n in index.nodes}
                ).get(exact)
                if art is not None and art.level != "Article":
                    art = None
                break
    if art is None:
        return None

    clause_num = ref.clause
    if ref.use_source_clause:
        clause_num = _source_clause_num(source_path)
        if clause_num is None:
            return None

    if clause_num is None:
        return art.path

    nodes = (
        nodes_by_path if nodes_by_path is not None else {n.path: n for n in index.nodes}
    )
    clause = nodes.get(f"{art.path}.K{clause_num}")
    if clause is None:
        return None
    if ref.point is None:
        return clause.path

    point = nodes.get(f"{clause.path}.{ref.point}")
    return point.path if point else None


def extract_path_relations(
    chunks: list[dict[str, Any]],
    index: MucLucIndex,
    *,
    path_root: str | None = None,
    unresolved: list[dict[str, str]] | None = None,
) -> list[dict[str, str]]:
    """Build ``{source_path, target_path, ref_type}`` rows from chunk texts.

    Target paths use the same ltree root as each source chunk (doc_id or doc_num).
    """
    arts = _index_by_article(index)
    chs = _index_by_chapter(index)
    nodes = {n.path: n for n in index.nodes}
    rows: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    for ch in chunks:
        ctype = ch.get("chunk_type") or "body"
        if ctype not in ("body", "effectivity"):
            continue
        source = ch.get("path") or ""
        text = citation_body(ch.get("chunk_text") or "", source)
        if not source or not text:
            continue
        root = path_root or _path_root(source)
        for ref in parse_internal_refs(text):
            structural = resolve_structural_ref(
                ref,
                source_path=source,
                index=index,
                articles=arts,
                chapters=chs,
                nodes_by_path=nodes,
            )
            if not structural:
                if unresolved is not None:
                    unresolved.append(
                        dict(
                            source_path=source,
                            identifier=root,
                            reference=str(ref),
                            reason="missing_internal_provision",
                        )
                    )
                continue
            target = f"{root}.{structural}" if root else structural
            if target == source:
                continue
            key = (source, target)
            if key in seen:
                continue
            seen.add(key)
            rows.append(
                {
                    "source_path": source,
                    "target_path": target,
                    "ref_type": "dan_chieu",
                }
            )
    return rows


def _level(token: str) -> str:
    if re.fullmatch(r"D\d+[a-z]*", token):
        return "Article"
    if token.startswith("K"):
        return "Clause"
    if re.fullmatch(r"C\d+", token):
        return "Chapter"
    if re.fullmatch(r"[a-z]+", token):
        return "Point"
    return "Other"


def index_from_paths(paths: list[str]) -> MucLucIndex:
    """Structural nodes (no doc root) implied by chunk paths and their ancestors."""
    seen: dict[str, MucLucNode] = {}
    for p in paths:
        parts = p.split(".")[1:]
        for i in range(1, len(parts) + 1):
            sp = ".".join(parts[:i])
            if sp not in seen:
                seen[sp] = MucLucNode(
                    id=sp,
                    title="",
                    level=_level(parts[i - 1]),
                    path=sp,
                    parent_path=".".join(parts[: i - 1]) or None,
                    is_leaf=False,
                )
    nodes = list(seen.values())
    return MucLucIndex(
        nodes=nodes,
        id_to_node=dict(seen),
        id_to_path={},
        cut_leaves=[],
        appendix_roots=[],
    )
