"""Rule-based query rewrite for legal retrieval (no extra LLM hop)."""

from __future__ import annotations

import re
import unicodedata

from langchain_core.messages import BaseMessage

_FILLER = re.compile(
    r"\b(các|của|và|hoặc|một|những|này|đó|the|and|or|a|an|to|of|for|with|"
    r"quy định|theo|về|trong|khi|nếu|sẽ|được|phải|có)\b",
    re.IGNORECASE,
)

_LEGALITY_FOLLOWUP = re.compile(
    r"(đúng\s*luật|hợp\s*pháp|trái\s*luật|vi\s*phạm|"
    r"có\s*(?:được|sao)\s*không|có\s*ổn\s*không|"
    r"như\s*vậy\s*(?:có|thì)|vậy\s*thì)",
    re.IGNORECASE,
)

# Combined patterns → retrieval boosts (prefer BLLĐ over tangential instruments).
_TOPIC_BOOSTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"(?:(?:mang\s*thai|thai\s*sản|kết\s*hôn).{0,60}(?:chấm\s*dứt|sa\s*thải|đuổi)|"
            r"(?:chấm\s*dứt|sa\s*thải|đuổi).{0,60}(?:mang\s*thai|thai\s*sản|kết\s*hôn))",
            re.I | re.DOTALL,
        ),
        "cấm đơn phương chấm dứt hợp đồng lao động nữ mang thai kết hôn Bộ luật Lao động",
    ),
    (
        re.compile(r"nghỉ\s*thai\s*sản|chế\s*độ\s*thai\s*sản|thời\s*gian\s*nghỉ\s*sinh", re.I),
        "nghỉ thai sản thời gian nghỉ sinh Bộ luật Lao động Luật bảo hiểm xã hội",
    ),
    (
        re.compile(
            r"(?:làm\s*thêm|OT).{0,40}(?:không\s*(?:trả|tính)|không\s*lương)|"
            r"không\s*(?:trả|tính).{0,40}(?:làm\s*thêm|lương\s*làm\s*thêm)",
            re.I | re.DOTALL,
        ),
        "làm thêm giờ trả lương hệ số Bộ luật Lao động",
    ),
    (
        re.compile(
            r"(?:không\s*(?:đóng|tham\s*gia).{0,20})?(?:BHXH|BHYT|bảo\s*hiểm\s*xã\s*hội)",
            re.I,
        ),
        "bảo hiểm xã hội bảo hiểm y tế bắt buộc Bộ luật Lao động",
    ),
    (
        re.compile(
            r"(?:giữ|lưu\s*giữ|bàn\s*giao).{0,40}(?:CCCD|CMND|bản\s*gốc|bằng\s*cấp)",
            re.I | re.DOTALL,
        ),
        "không được giữ bản chính giấy tờ tùy thân Bộ luật Lao động",
    ),
    (
        re.compile(r"phạt\s*tiền|khấu\s*trừ\s*(?:lương|tiền\s*lương)|kỷ\s*luật\s*phạt", re.I),
        "cấm phạt tiền cắt lương kỷ luật lao động Bộ luật Lao động",
    ),
    (
        re.compile(r"(?:không\s*được\s*)?khởi\s*kiện|kiện\s*ra\s*Tòa|tranh\s*chấp\s*lao\s*động", re.I),
        "giải quyết tranh chấp lao động Tòa án Bộ luật Lao động",
    ),
)

_TOPIC_LABELS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"mang\s*thai|thai\s*sản", re.I), "mang thai thai sản"),
    (re.compile(r"đám\s*cưới|nghỉ.{0,40}kết\s*hôn|phép\s*năm|nghỉ\s*việc\s*riêng", re.I), "nghỉ việc riêng nghỉ phép năm"),
    (re.compile(r"đơn\s*phương|chấm\s*dứt|sa\s*thải", re.I), "đơn phương chấm dứt sa thải"),
    (re.compile(r"nghỉ\s*thai\s*sản", re.I), "nghỉ thai sản"),
    (re.compile(r"làm\s*thêm|overtime|\bOT\b", re.I), "làm thêm giờ"),
    (re.compile(r"BHXH|BHYT|bảo\s*hiểm", re.I), "bảo hiểm xã hội"),
    (re.compile(r"CCCD|bản\s*gốc|giấy\s*tờ", re.I), "giấy tờ tùy thân"),
    (re.compile(r"phạt\s*tiền|khấu\s*trừ|kỷ\s*luật", re.I), "kỷ luật phạt tiền"),
    (re.compile(r"khởi\s*kiện|Tòa\s*án|tranh\s*chấp", re.I), "tranh chấp khởi kiện"),
)


def rewrite_qa_query(question: str, max_chars: int = 400) -> str:
    """Free, rule-based query expansion for ad-hoc QA questions.

    Strips Vietnamese/English filler tokens and punctuation so the vector & FTS
    queries hit exact legal/clause wording instead of diluted question text.
    Returns the original question unchanged if stripping would leave nothing.
    """
    text = unicodedata.normalize("NFC", question or "")
    text = re.sub(r"[!?.,;:()\"'«»–—]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    tokens = []
    for tok in text.split(" "):
        t = tok.strip()
        if not t or (len(t) <= 1 and not t.isdigit()):
            continue
        if _FILLER.fullmatch(t):
            continue
        tokens.append(t)
    rewritten = " ".join(tokens) if tokens else text
    return rewritten[:max_chars]


def expand_legal_topic_query(query: str, max_chars: int = 420) -> str:
    """Append BLLĐ-oriented keywords when the question matches known labor topics.

    Stops retrieval from latching onto tangential instruments (e.g. BHXH leave
    timing) when the user is really asking about termination-for-pregnancy.
    """
    text = unicodedata.normalize("NFC", query or "").strip()
    if not text:
        return text
    boosts: list[str] = []
    for pat, boost in _TOPIC_BOOSTS:
        if pat.search(text):
            boosts.append(boost)
    # Split-term fallback: pregnancy + legality/termination without adjacent match
    has_preg = bool(re.search(r"mang\s*thai|thai\s*sản|kết\s*hôn", text, re.I))
    has_term = bool(
        re.search(r"chấm\s*dứt|sa\s*thải|đuổi|đúng\s*luật|hợp\s*pháp|vi\s*phạm", text, re.I)
    )
    if has_preg and has_term:
        boosts.append(
            "cấm đơn phương chấm dứt hợp đồng lao động nữ mang thai Bộ luật Lao động"
        )
    if not boosts:
        return rewrite_qa_query(text, max_chars=max_chars)
    merged = f"{text} {' '.join(dict.fromkeys(boosts))}"
    return re.sub(r"\s+", " ", merged).strip()[:max_chars]


def _extract_topic_labels(blob: str) -> list[str]:
    out: list[str] = []
    for pat, label in _TOPIC_LABELS:
        if pat.search(blob) and label not in out:
            out.append(label)
    return out


def _strip_answer_prose(text: str) -> str:
    """Drop 'Kết luận:' / 'Căn cứ:' scaffolding so it doesn't dominate FTS."""
    t = text or ""
    t = re.sub(r"(?i)kết\s*luận\s*:\s*", " ", t)
    t = re.sub(r"(?i)căn\s*cứ\s*:\s*", " ", t)
    t = re.sub(r"(?i)khuyến\s*nghị\s*:\s*", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def contract_clause_references(question: str) -> list[str]:
    """Separate references to this contract from explicitly named statutes."""
    refs: list[str] = []
    for match in re.finditer(r"\bĐiều\s+(\d+)\b", question, re.I):
        tail = question[match.end():]
        if re.match(
            r"\s*(?:(?:của|trong|theo)\s+)?(?:Bộ\s+luật|BLLĐ|Luật\b|Nghị\s+định|Thông\s+tư)",
            tail, re.I,
        ):
            continue
        if match.group(1) not in refs:
            refs.append(match.group(1))
    return refs


def ground_qa_retrieval_query(question: str, history: list, clause_texts: list[str]) -> str:
    """Search the referenced contract's content rather than its article number."""
    revision = revision_review_context(question, history)
    if revision:
        # The old clause may describe the opposite obligation; never prepend it to a proposed replacement.
        return expand_legal_topic_query(revision, max_chars=6000)
    if not clause_texts or asks_replacement_value(question):
        # Choosing a value has its own scope; a mixed clause would add unrelated legal topics.
        return augment_qa_retrieval_query(question, history)
    # Contract numbering is an address, not a statute-search keyword.
    for number in contract_clause_references(question):
        question = re.sub(
            rf"(?i)\bĐiều\s+{number}\b(?!\s*(?:(?:của|trong|theo)\s+)?(?:Bộ\s+luật|BLLĐ|Luật\b|Nghị\s+định|Thông\s+tư))",
            "điều khoản hợp đồng", question,
        )
    query = augment_qa_retrieval_query(question, history)
    # Bound contract evidence; generic/topic questions retain the existing query.
    content = "\n".join(clause_texts)[:1200]
    content = re.sub(r"(?im)^\s*Điều\s+\d+\s*[.:]?\s*", "", content)
    content = re.sub(r"(?m)^\s*\d+(?:\.\d+)*\.?\s+", "", content)
    return expand_legal_topic_query(f"{content}\n{query}", max_chars=1600)


def _previous_suggested_revision(question: str, history: list) -> str:
    """Extract only one quoted replacement from the preceding answer, never its verdict."""
    if not history or type(history[-1]).__name__ != "AIMessage":
        return ""
    proposals = history[-1].additional_kwargs.get('proposals')
    if isinstance(proposals, list) and proposals:
        refs = set(contract_clause_references(question))
        candidates = [p for p in proposals if isinstance(p, dict) and isinstance(p.get('revised_text'), str)
                      and (not refs or refs == {str(p.get('clause_number'))})]
        if len(candidates) != 1 or not candidates[0]['revised_text'].strip():
            return ''
        return (
            'Bản sửa đã gợi ý ở lượt trước, được người dùng yêu cầu đánh giá lại:\n'
            + candidates[0]['revised_text'].strip()
            + '\n\nYêu cầu tiếp theo của người dùng: ' + question
        )
    answer = unicodedata.normalize("NFC", str(history[-1].content))
    suggestion = re.search(
        r"(?ims)^#{1,4}\s*Gợi ý câu chữ\s*\n(.*?)(?=^#{1,4}\s|\Z)", answer,
    )
    if not suggestion:
        return ""
    quotes = list(re.finditer(r"(?m)(?:^>[^\n]*(?:\n|$))+", suggestion[1]))
    refs = set(contract_clause_references(question))
    if len(quotes) > 1 and refs:
        matches = []
        end = 0
        for quote in quotes:
            scope = suggestion[1][end:quote.end()].replace("**", "")
            if refs == set(contract_clause_references(scope)):
                matches.append(quote)
            end = quote.end()
        quotes = matches
    if len(quotes) != 1:
        return ""
    draft = re.sub(r"(?m)^>\s?", "", quotes[0][0]).strip()
    if not draft:
        return ""
    previous_question = next(
        (str(message.content) for message in reversed(history[:-1])
         if type(message).__name__ == "HumanMessage"), "",
    )
    previous_refs = set(contract_clause_references(previous_question))
    if refs and (not previous_refs or not refs.issubset(previous_refs)):
        return ""
    return (
        f"Bản sửa đã gợi ý ở lượt trước, được người dùng yêu cầu đánh giá lại:\n{draft}"
        f"\n\nYêu cầu tiếp theo của người dùng: {question}"
    )


def split_qa_turn(question: str) -> tuple[str, str]:
    """The UI's attachment envelope carries reference data, not the user's instruction."""
    request, separator, attachment = (question or '').replace('\r\n', '\n').partition('\n\nTrích đoạn đính kèm:\n')
    return request.strip(), attachment.strip() if separator else ''


def asks_replacement_value(question: str) -> bool:
    """A question about choosing a value is not a request for a full replacement clause."""
    return bool(re.search(r"(?:sửa|đổi|thay).{0,100}(?:thành|bằng)\s*(?:bao\s*nhiêu|gì|thế\s*nào|như\s*thế\s*nào)\b", question, re.I)
                and not re.search(r'["“][^"”\n]{20,}["”]', question))


def revision_review_context(question: str, history: list | None = None) -> str:
    """Resolve proposed wording without carrying over earlier AI legal conclusions."""
    question = unicodedata.normalize("NFC", question or "").strip()
    # Asking which replacement to choose does not supply replacement wording.
    if asks_replacement_value(question):
        return ""
    # Formatting instructions do not supply replacement wording.
    intent_question = re.sub(r"\bbắt\s+đầu\s+bằng\b", "bắt đầu", question, flags=re.I)
    refers_to_draft = re.search(
        r"(?:bản|nội\s*dung|điều\s*khoản|phương\s*án)\s*(?:mới|sửa|đó|vừa)"
        r"|(?:bạn|AI).{0,30}(?:gợi\s*ý|đề\s*xuất)|(?:câu\s*chữ|bản)\s*(?:đã\s*)?gợi\s*ý",
        question, re.I,
    )
    supplied_wording = re.search(
        r"(?:thành|như\s*sau|như\s*này)\s*:?[ \t]*\S"
        r"|(?:sửa|thay|đổi|viết\s*lại).{0,100}\bbằng\s*:?[ \t]*\S"
        r"|(?:bản\s*(?:mới|sửa)|nội\s*dung\s*mới)(?:\s+của\s+(?:tôi|mình|em))?\s+là\s+\S"
        r"|:\s*\S|[\"“][^\"”\n]{20,}[\"”]", intent_question, re.I,
    )
    if refers_to_draft and not supplied_wording:
        suggested = _previous_suggested_revision(question, history or [])
        if suggested:
            return suggested
    intent = re.compile(
        r"(?:tôi|mình|em|chúng\s+tôi)\s*(?:(?:muốn|định|đã|sẽ)\s*)?(?:sửa|đổi|thay|viết\s*lại)"
        r"|(?:sửa|thay|đổi|viết\s*lại).{0,100}(?:thành|như\s*sau|như\s*này|bằng|:)"
        r"|(?:bản|nội\s*dung|điều\s*khoản|phương\s*án)\s*(?:sửa\s*đổi|sửa\s*lại|mới|đề\s*xuất)",
        re.I | re.S,
    )
    # Negated edits in scenario facts are not instructions to review replacement wording.
    intent_text = re.sub(
        r'\b(?:không|chưa|chẳng)\s+(?:(?:được|cần|muốn|định|phải|nên)\s+)*'
        r'(?:sửa(?:\s*đổi)?|thay(?:\s*đổi)?|đổi|viết\s*lại)\b', '', intent_question, flags=re.I,
    )
    if intent.search(intent_text):
        wants_review = refers_to_draft or re.search(
            r"kiểm\s*tra|đánh\s*giá|đúng\s*luật|hợp\s*pháp|(?:ổn|được)\s*(?:không|chưa)",
            question, re.I,
        )
        return question if supplied_wording or wants_review else ""
    followup = re.match(r"(?:vậy|thế|còn\s*nếu|nếu\s*đổi|bản\s*đó|phương\s*án\s*đó|đúng\s*luật\s*không|có\s*được\s*không)", question, re.I)
    if followup:
        for message in reversed(history or []):
            if type(message).__name__ != "HumanMessage":
                continue
            previous = unicodedata.normalize("NFC", str(message.content))
            if intent.search(previous) and revision_review_context(previous):
                return f"{previous}\n\nYêu cầu tiếp theo của người dùng: {question}"
            # An unrelated user turn breaks the proposed-clause follow-up chain.
            if not re.match(r"(?:vậy|thế|còn|bản\s*đó|phương\s*án\s*đó|đúng\s*luật|có\s*được)", previous, re.I):
                break
    return ""


def augment_qa_retrieval_query(
    question: str,
    history: list[BaseMessage] | list | None,
    *,
    max_chars: int = 420,
) -> str:
    """Resolve follow-ups without dumping prior answer prose into the legal search.

    Old behaviour concatenated the last AI answer (incl. 'Kết luận: HĐ không quy định
    nghỉ thai sản') onto 'đúng luật không?', so retrieval stayed on BHXH leave timing
    instead of BLLĐ termination-for-pregnancy. We now pull topic keywords + Điều refs.
    """
    q = unicodedata.normalize("NFC", (question or "").strip())
    if not history or not is_qa_followup(q):
        return expand_legal_topic_query(q, max_chars=max_chars)

    # Resolve a chain from user questions; an earlier off-topic AI answer is not its subject.
    prior = qa_followup_context(q, history)

    clause_nums = re.findall(r"(?i)Điều\s*(\d+)", prior)
    topics = _extract_topic_labels(f"{prior} {q}")
    short_or_deictic = is_qa_followup(q)

    if short_or_deictic and (topics or clause_nums):
        parts: list[str] = [q, "Bộ luật Lao động", *topics]
        if clause_nums:
            parts.append(f"Điều {clause_nums[-1]} hợp đồng")
        parts.append(prior)
        return expand_legal_topic_query(" ".join(parts), max_chars=max_chars)

    if topics:
        return expand_legal_topic_query(f"{' '.join(topics)} {q}", max_chars=max_chars)
    return expand_legal_topic_query(f"{prior} {q}" if prior else q, max_chars=max_chars)


def qa_followup_context(question: str, history: list | None) -> str:
    """Use the nearest independent user question to resolve a follow-up chain."""
    if not is_qa_followup(question):
        return ""
    questions = []
    for message in reversed(history or []):
        if type(message).__name__ != "HumanMessage":
            continue
        previous = split_qa_turn(str(message.content))[0]
        if previous:
            questions.append(previous)
            if not is_qa_followup(previous):
                break
    return "\n".join(reversed(questions))[-2000:]


def is_qa_followup(question: str) -> bool:
    """Resolve references and subject-free amounts, never merely short questions."""
    text = unicodedata.normalize("NFC", question or "").strip().rstrip("?!. ")
    if re.fullmatch(
        r"(?:(?:vậy|thế|như\s*vậy)(?:\s*thì)?\s*)?"
        r"(?:(?:có\s*)?(?:đúng\s*luật|hợp\s*pháp|trái\s*luật|vi\s*phạm|được|ổn|sao)\s*không|"
        r"giải\s*thích\s*(?:thêm|rõ\s*hơn)|nói\s*rõ\s*hơn)|"
        r"(?:điều\s*khoản|quy\s*định|trường\s*hợp|việc|bản\s*sửa|phương\s*án)\s*(?:đó|này)[\s\S]*|"
        r"nhưng(?:\s*mà)?\s+[\s\S]+\s+thì\s*sao",
        text, re.I,
    ):
        return True
    # shortcut: subject-free amount/rate questions; extend only for reviewed omissions.
    return bool(re.fullmatch(
        r"(?:(?:vậy|thế)(?:\s*thì)?\s+)?"
        r"(?:(?:phải|cần|được)\s+)?(?:(?:mức|tỷ\s*lệ)\s+)?"
        r"(?:(?:đóng|nộp|trả|hưởng)\s+)?"
        r"(?:tối\s*(?:đa|thiểu|ta)\s+)?(?:là\s+)?"
        r"bao\s*nhiêu(?:\s*(?:phần\s*trăm|%|tiền))?",
        text, re.I,
    ))


def rewrite_legal_query(
    title: str | None,
    summary: str | None,
    contract_type: str | None = None,
    max_chars: int = 400,
) -> str:
    """Build retrieval query from clause context — no fixed số hiệu bias.

    Ranking by Bộ luật/Luật → … → Thông tư happens later in GraphRAG ordering.
    """
    parts = []
    ct = (contract_type or "").strip()
    if ct:
        # Collapse noisy headers like "Hợp đồng LAO ĐỘNG Số: 204/2026/HĐLĐ …"
        if re.search(r"hợp\s*đồng\s*lao\s*động|\bHĐLĐ\b", ct, re.I):
            parts.append("Hợp đồng lao động")
        else:
            # Drop contract serial numbers that dilute FTS/vector
            ct = re.sub(r"Số\s*:\s*\S+", " ", ct, flags=re.I)
            ct = re.sub(r"\b\d{1,4}/\d{4}/[A-ZĐ0-9.-]+\b", " ", ct)
            parts.append(re.sub(r"\s+", " ", ct).strip()[:80])
    if title:
        parts.append(title.strip())
    # Guard: title and summary often carry the SAME text from callers that pass
    # the question to both slots. Duplicating bloats the FTS query (ts_rank_cd is
    # length-normalised) and drops retrieval quality.
    if summary and summary.strip() != (title or "").strip():
        # Prefer clause body; strip job_context noise already folded by caller
        # but keep legal keywords (làm thêm, BHXH, kỷ luật, …).
        parts.append(summary.strip())
    text = " ".join(parts)
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"\s+", " ", text).strip()
    # Drop very short filler tokens but keep legal/number tokens
    tokens = []
    for tok in text.split(" "):
        if len(tok) <= 1:
            continue
        if _FILLER.fullmatch(tok):
            continue
        tokens.append(tok)
    rewritten = " ".join(tokens) if tokens else text
    # Topic boosts also help clause-risk GraphRAG (pregnancy fire, OT unpaid…).
    return expand_legal_topic_query(rewritten, max_chars=max_chars)
