import re
import unicodedata
from datetime import date

from pydantic import ValidationError

from app.schemas.contract import ContractAnalysis, Party, Clause
from app.core.logging import logger
from app.core.dates import parse_vn_date
from app.core.masking import mask_for_log
from app.core.prompt_guard import fence
from app.core.prompts import EXTRACTION_PROMPT
from app.core.settings import get_settings
from app.agents.llm_client import chat_completion, DEFAULT_PROVIDER
from app.agents.json_parsing import parse_json_object
from app.document.chunker import annex_units, find_headings, last_clause_body
from app.agents.clause_text import sentences_matching

# Fields the LLM fallback is allowed to fill in when the rule-based regexes came up empty.
# "parties" and "clauses" are handled separately (list-shaped, not simple None-checks).
_LLM_FILLABLE_FIELDS = [
    "contract_type", "execution_date", "start_date", "end_date", "duration",
    "contract_value", "payment_terms", "payment_method", "termination_clause",
    "penalty_clause", "indemnity", "force_majeure", "governing_law",
    "dispute_resolution", "confidentiality", "severability", "amendments",
]


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    return re.sub(r"\s+", " ", text).strip()


def _first_sentence(text: str, keywords: list[str], accept=None, min_len: int = 10) -> str | None:
    """First sentence / list item mentioning one of ``keywords`` (in priority order).

    DOCX paragraphs put a whole Điều on one line, so a line-based snippet pulled in
    unrelated duties (confidentiality field holding the insurance and training-cost items).
    """
    for kw in keywords:
        for hit in sentences_matching(text, kw, accept):
            if len(hit) >= min_len:
                return hit
    return None


def _find_first_match(text: str, patterns: list[str]) -> str | None:
    for pattern in patterns:
        m = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if m:
            val = m.group(1).strip()
            if val and len(val) > 1:
                return val
    return None


# ============================================================
#  Nhóm 1: Các bên tham gia
# ============================================================

_PARTY_A_RE = re.compile(
    r"(?:BÊN\s+A|Bên\s+A)\s*:?\s*\(?\s*(?P<role>[^)\n]*?)\s*\)?\s*\n",
    re.IGNORECASE,
)
_PARTY_B_RE = re.compile(
    r"(?:BÊN\s+B|Bên\s+B)\s*:?\s*\(?\s*(?P<role>[^)\n]*?)\s*\)?\s*\n",
    re.IGNORECASE,
)

_COMPANY_NAME_RE = re.compile(
    r"(?:Công\s+ty|CÔNG\s+TY|Doanh\s+nghiệp)\s*[:\t]+\s*(.+)",
    re.IGNORECASE,
)

_EMPLOYEE_TABLE_RE = re.compile(
    r"(?:Họ\s+và\s+tên|HỌ\s+TÊN|Họ\s+tên)\s*\|?\s*[:\t]+\s*(.+?)(?:\t|\||\n|Ngày\s+sinh|Giới\s+tính|Sinh\s+ngày|$)",
    re.IGNORECASE,
)

_CMND_RE = re.compile(
    r"(?:CMND|CCCD)\s*(?:số\s*)?\s*[:\|\t\-\s]+\s*(\d{9,12})",
    re.IGNORECASE,
)

_ADDRESS_RE = re.compile(
    r"(?:Địa\s+chỉ(?:\s+(?:thường\s+trú|tạm\s+trú|cư\s+trú|liên\s+hệ))?|Đia\s+chỉ|Nơi\s+cư\s+trú|Thường\s+trú)\s*[:\|\t]+\s*(.+?)(?:\t|\||\n|Điện\s+thoại|$)",
    re.IGNORECASE,
)


def _extract_parties(text: str) -> list[Party]:
    parties = []

    party_a_match = _PARTY_A_RE.search(text)
    party_b_match = _PARTY_B_RE.search(text)

    _extract_party_a(text, party_a_match, parties)
    _extract_party_b(text, party_b_match, parties)

    return parties


def _extract_party_a(text: str, match, parties: list[Party]):
    if not match:
        return

    role = (match.group("role") or "Người sử dụng lao động").strip()
    start = match.end()
    next_party = _PARTY_B_RE.search(text, start)
    end = next_party.start() if next_party else start + 2000
    block = text[start:end]

    name = None
    address = None
    tax_id = None
    representative = None

    m = _COMPANY_NAME_RE.search(block)
    if m:
        name = m.group(1).strip()

    m = re.search(r"Mã\s+số\s+(?:thuế|doanh\s+nghiệp)\s*[:\t]+\s*(\d+)", block, re.IGNORECASE)
    if m:
        tax_id = m.group(1).strip()

    m = _ADDRESS_RE.search(block)
    if not m:
        m = re.search(r"(?:Địa\s+chỉ|Đia\s+chỉ)\s*[:\|\t]+\s*(.+?)(?:\t|\||\n|Điện\s+thoại|$)", block, re.IGNORECASE)
    if m:
        address = m.group(1).strip()

    m = re.search(r"(?:Đại\s+diện|ĐẠI\s+DIỆN)\s*[:\t]+\s*(.+)", block, re.IGNORECASE)
    if m:
        representative = m.group(1).strip()[:120]

    if name:
        parties.append(Party(name=name, role=role, address=address, tax_id=tax_id, representative=representative))


def _extract_party_b(text: str, match, parties: list[Party]):
    role = (match.group("role") or "Người lao động").strip() if match else "Người lao động"

    name = None
    address = None
    id_number = None

    # Never borrow the employer's address or representative's ID for the employee.
    block = text[match.end():] if match else text
    if not match:
        employee = _EMPLOYEE_TABLE_RE.search(block)
        if employee:
            block = block[employee.start():]
    heading = re.search(r"(?im)^\s*Điều\s+\d+[.:]", block)
    if heading:
        block = block[:heading.start()]

    m = _EMPLOYEE_TABLE_RE.search(block)
    if m:
        name = m.group(1).strip()
        name = re.sub(r"\s*\|.*$", "", name).strip()

    m = _CMND_RE.search(block)
    if m:
        id_number = m.group(1).strip()  # personal ID — never the tax_id field

    m = _ADDRESS_RE.search(block)
    if m:
        address = m.group(1).strip()
        address = re.sub(r"\s*\|.*$", "", address).strip()
        address = re.sub(r"^[:\|\s]+", "", address)

    if name:
        parties.append(Party(name=name, role=role, address=address, id_number=id_number))


# ============================================================
#  Nhóm 2: Hiệu lực & Thực thi
# ============================================================

_DATE_VI = r"(?<!\d)\d{1,2}\s*(?:/|\.|\-|tháng)\s*\d{1,2}\s*(?:/|\.|\-|năm)\s*(?:\d{4}|\d{2})(?!\d)"

_EXECUTION_PATTERNS = [
    r"(?:Hôm\s+nay|hôm\s+nay),?\s*ngày\s+(" + _DATE_VI + ")",
    r"(?:ngày\s+ký|ký\s+kết|ngày\s+lập)\s*[:\-–]?\s*(" + _DATE_VI + ")",
]

_START_DATE_PATTERNS = [
    r"Từ\s+ngày\s*[:\|\t]+\s*(" + _DATE_VI + ")",
    r"[Tt]ừ\s+ngày\s+(" + _DATE_VI + ")",
    r"(?:có\s+hiệu\s+lực|hiệu\s+lực)\s+(?:từ|kể\s+từ)\s+(?:ngày\s+)?(" + _DATE_VI + ")",
    r"bắt\s+đầu\s+(?:từ|kể\s+từ)\s+(?:ngày\s+)?(" + _DATE_VI + ")",
]

_END_DATE_PATTERNS = [
    r"Đến\s+ngày\s*[:\|\t]+\s*(" + _DATE_VI + ")",
    r"(?:đến|cho\s+đến)\s+(?:hết\s+)?(?:ngày\s+)?(" + _DATE_VI + ")",
    r"kết\s+thúc\s+(?:vào|ngày)\s+(" + _DATE_VI + ")",
]


def _extract_dates(text: str) -> dict:
    start_date = _find_first_match(text, _START_DATE_PATTERNS)
    end_date = _find_first_match(text, _END_DATE_PATTERNS)

    if not start_date:
        m = re.search(r"Từ\s+ngày\s*.*?(\d{1,2}\s+tháng\s+\d{1,2}\s+năm\s+\d{4})", text, re.IGNORECASE)
        if m:
            start_date = m.group(1).strip()

    if not end_date:
        m = re.search(r"Đến\s+ngày\s*.*?(\d{1,2}\s+tháng\s+\d{1,2}\s+năm\s+\d{4})", text, re.IGNORECASE)
        if m:
            end_date = m.group(1).strip()

    return {
        field: value if parse_vn_date(value) else None
        for field, value in {
            "execution_date": _find_first_match(text, _EXECUTION_PATTERNS),
            "start_date": start_date,
            "end_date": end_date,
        }.items()
    }


def _extract_force_majeure(text: str) -> str | None:
    return _first_sentence(text, [r"bất\s+khả\s+kháng", r"force\s*majeure"])


# ============================================================
#  Nhóm 3: Tài chính
# ============================================================

_VALUE_PATTERNS = [
    r"(?:Lương\s+căn\s+bản|Lương\s+cơ\s+bản|Mức\s+lương\s+căn\s+bản)\s*[:\|\t]+\s*\|?\s*(.+?)(?:\s*\||\s*\n|\s*$)",
    r"(?:giá\s+trị\s+hợp\s+đồng|tổng\s+giá\s+trị)\s*[:\-–]\s*(.+)",
    r"(?:thù\s+lao|tiền\s+công)\s*[:\-–]\s*(.+)",
]

_PAYMENT_METHOD_PATTERNS = [
    r"(?:Hình\s+thức\s+trả\s+lương|phương\s+thức\s+thanh\s+toán)\s*[:\|\t]+\s*\|?\s*(.+?)(?:\s*\||\s*\n|\s*$)",
    r"thanh\s+toán\s+bằng\s+(tiền\s+mặt|chuyển\s+khoản)",
]

_PAYMENT_TERMS_PATTERNS = [
    r"(?:tiến\s+độ\s+thanh\s+toán|điều\s+khoản\s+thanh\s+toán)\s*[:\-–]?\s*(.+)",
]


def _extract_finance(text: str) -> dict:
    value = _find_first_match(text, _VALUE_PATTERNS)

    method = _find_first_match(text, _PAYMENT_METHOD_PATTERNS)
    if not method:
        method = _first_sentence(text, [r"trả\s+lương\s+vào\s+ngày"])

    terms = _find_first_match(text, _PAYMENT_TERMS_PATTERNS)
    if not terms:
        terms = _first_sentence(text, [r"thanh\s+toán\s+đầy\s+đủ"])

    return {
        "contract_value": value,
        "payment_method": method,
        "payment_terms": terms,
    }


# ============================================================
#  Nhóm 4: Vi phạm, Phạt & Giải quyết tranh chấp
# ============================================================


def _extract_termination(text: str) -> str | None:
    return _first_sentence(
        text,
        [r"(?:Tạm\s+hoãn|tạm\s+hoãn).*chấm\s+dứt", r"chấm\s+dứt\s+hợp\s+đồng\s+lao\s+động", r"đơn\s+phương\s+chấm\s+dứt"],
        accept=lambda s: "bồi thường" not in s.lower(),
        min_len=15,
    )


def _extract_penalty(text: str) -> dict:
    penalty = _first_sentence(text, [r"phạt\s+vi\s+phạm", r"mức\s+phạt", r"tiền\s+phạt", r"phạt\s+tiền"])
    indemnity = _first_sentence(
        text, [r"bồi\s+thường", r"bồi\s+hoàn"], accept=lambda s: not penalty or s != penalty
    )

    return {"penalty_clause": penalty, "indemnity": indemnity}


def _extract_dispute(text: str) -> str | None:
    return _first_sentence(
        text,
        [r"(?:trọng\s+tài|tòa\s+án)\s+có\s+thẩm\s+quyền", r"giải\s+quyết\s+tranh\s+chấp", r"tranh\s+chấp"],
        min_len=15,
    )


# ============================================================
#  Nhóm 5: Điều khoản chung khác
# ============================================================


def _extract_governing_law(text: str) -> str | None:
    return _first_sentence(
        text,
        [
            r"pháp\s+luật\s+lao\s+động",
            r"luật\s+áp\s+dụng",
            r"pháp\s+luật\s+(?:áp\s+dụng|điều\s+chỉnh|hiện\s+hành)",
        ],
    )


def _extract_confidentiality(text: str) -> str | None:
    return _first_sentence(text, [r"bảo\s+mật", r"bí\s+mật", r"confidential"], min_len=5)


def _extract_severability(text: str) -> str | None:
    return _first_sentence(
        text, [r"độc\s+lập\s+của\s+điều\s+khoản", r"vô\s+hiệu\s+(?:từng|một)\s+phần", r"severab"]
    )


def _extract_amendments(text: str) -> str | None:
    return _first_sentence(
        text, [r"sửa\s+đổi(?:\s+bổ\s+sung)?", r"phụ\s+lục\s+(?:sửa|hợp\s+đồng)"], min_len=15
    )


# ============================================================
#  Loại hợp đồng
# ============================================================

_CONTRACT_TYPE_RE = re.compile(
    r"(?:HỢP\s+ĐỒNG|Hợp\s+đồng)\s+(?P<type>.+?)(?:\n|\(|$)",
    re.IGNORECASE,
)


def _extract_contract_type(text: str) -> str | None:
    from app.agents.labor_completeness import is_labor_contract

    if is_labor_contract(None, text):
        return "Hợp đồng lao động"
    m = _CONTRACT_TYPE_RE.search(text)
    if m:
        ct = re.sub(r"\s+Số\s*:.*$", "", m.group("type").strip("*_ "), flags=re.I).strip("*_ ")  # drop «Số: 204/…» that follows the title
        if 3 < len(ct) < 120:
            return f"Hợp đồng {ct}"
    for kw in ["HỢP ĐỒNG LAO ĐỘNG", "HỢP ĐỒNG THƯƠNG MẠI", "HỢP ĐỒNG MUA BÁN",
               "HỢP ĐỒNG DỊCH VỤ", "HỢP ĐỒNG THUÊ", "HỢP ĐỒNG HỢP TÁC"]:
        if kw in text.upper():
            return kw.title()
    return None


# ============================================================
#  Trích xuất điều khoản
# ============================================================

def _extract_clauses(text: str) -> list[Clause]:
    """Split the contract into clause units.

    Heading detection is shared with the chunker, which already accepts "Điều 1" with
    the title on the next line and falls back to "Mục X" / "Khoản X" when a document
    has no Điều at all. This parser used to require punctuation after the number and
    had no fallback, so such contracts yielded no clauses and the whole analysis failed.
    """
    clauses = []
    splits = find_headings(text)

    for i, match in enumerate(splits):
        number = match.group(1)
        header_end = match.end()
        if i + 1 < len(splits):
            content = text[header_end:splits[i + 1].start()].strip()
        else:  # same cut as the chunker: signatures and annexes are not part of the last Điều
            content = last_clause_body(text[match.start():])[header_end - match.start():].strip()

        lines = [l.strip() for l in content.split("\n") if l.strip()]
        title = lines[0][:150] if lines else None

        body = _normalize("\n".join(lines))
        if body.startswith("- "):
            body = body[2:]

        clauses.append(Clause(clause_number=number, title=title, summary=body))

    for number, body in annex_units(text):
        clauses.append(Clause(clause_number=number, title=body.splitlines()[0][:150], summary=body))
    return clauses


# ============================================================
#  Hàm chính
# ============================================================


# Input cap for the LLM that fills fields the regexes missed. It does not limit which clauses are
# split out or judged (that runs on the full text).
_LLM_GAPFILL_CHAR_LIMIT = 12000


def _vn_date(value: str | None) -> date | None:
    m = re.search(r"(\d{1,2})\D+(\d{1,2})\D+(\d{4})", value or "")
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def _duration(start: str | None, end: str | None) -> str | None:
    """Term in words from the two dates (end date inclusive), e.g. «6 tháng»."""
    a, b = _vn_date(start), _vn_date(end)
    if not a or not b or b < a:
        return None
    days = (b - a).days + 1
    months = round(days / 30.4375)
    return f"{months} tháng" if months and abs(days / 30.4375 - months) < 0.25 else f"{days} ngày"


# Topic every LLM-filled free-text field must stay on; off-topic sentences are cut so a field
# never carries a whole Điều (payment_terms holding the insurance support, confidentiality
# holding the insurance + training-cost items…).
_FIELD_TOPIC: dict[str, tuple[str, str | None]] = {
    "payment_terms": (r"thanh\s+toán|trả\s+lương|thù\s+lao", r"bảo\s+hiểm|BHXH|BHYT|hỗ\s+trợ"),
    "payment_method": (r"thanh\s+toán|trả\s+lương|chuyển\s+khoản|tiền\s+mặt", None),
    "termination_clause": (r"chấm\s+dứt|thanh\s+lý", None),
    "penalty_clause": (r"phạt|vi\s+phạm|kỷ\s+luật", None),
    "indemnity": (r"bồi\s+thường|bồi\s+hoàn", None),
    "force_majeure": (r"bất\s+khả\s+kháng|force\s*majeure", None),
    "dispute_resolution": (r"tranh\s+chấp|tòa\s+án|trọng\s+tài|khởi\s+kiện", None),
    "confidentiality": (r"bảo\s+mật|bí\s+mật|confidential", None),
    "severability": (r"vô\s+hiệu|độc\s+lập|severab", None),
    "amendments": (r"sửa\s+đổi|bổ\s+sung|phụ\s+lục", None),
}
_FIELD_MAX_CHARS = 500


def _clean_llm_field(field: str, value, text: str):
    if field in ("execution_date", "start_date", "end_date"):
        if not isinstance(value, str) or not (parsed := parse_vn_date(value)):
            return None
        # A damaged OCR year must not be completed by the model and used to select law.
        source_dates = {
            parse_vn_date(match.group())
            for pattern in (_DATE_VI, r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")
            for match in re.finditer(pattern, text, re.I)
        }
        return value if parsed in source_dates else None
    if not isinstance(value, str) or field not in _FIELD_TOPIC:
        return value
    topic, reject = _FIELD_TOPIC[field]
    reject_rx = re.compile(reject, re.I) if reject else None
    kept = sentences_matching(value, topic, accept=lambda s: not (reject_rx and reject_rx.search(s)))
    return " ".join(kept[:2])[:_FIELD_MAX_CHARS] or None


def _fix_party_ids(parties: list[dict]) -> list[dict]:
    """A personal ID number (CCCD/CMND) is never a tax id."""
    for p in parties:
        person = re.match(r"(?i)^(ông|bà|anh|chị)\b", str(p.get("name") or "")) or re.match(
            r"(?i)^người\s+lao\s+động", str(p.get("role") or "")
        )
        if person and p.get("tax_id"):
            p["id_number"] = p.get("id_number") or p["tax_id"]
            p["tax_id"] = None
    return parties


def _extract_with_llm(text: str, contract_id: str, provider: str) -> dict | None:
    """LLM fallback for whatever the regexes above missed. Runs once per upload (not
    per-clause), so cost stays bounded even though it's a full-contract call.
    """
    if len(text) > _LLM_GAPFILL_CHAR_LIMIT:
        logger.warning(
            f"Contract {contract_id}: LLM gap-fill sees only the first {_LLM_GAPFILL_CHAR_LIMIT} of {len(text)} characters "
            "(regex clause splitting still covers the whole text)"
        )
    prompt = EXTRACTION_PROMPT.format(contract_text=fence(text[:_LLM_GAPFILL_CHAR_LIMIT]))
    options = {}
    settings = get_settings()
    if settings.llm_provider == 'vilao':
        if settings.vilao_extraction_reasoning_effort != 'provider_default':
            options['reasoning_effort'] = settings.vilao_extraction_reasoning_effort
        if settings.vilao_extraction_max_tokens:
            options['max_completion_tokens'] = settings.vilao_extraction_max_tokens
    raw = chat_completion(prompt, provider=provider, **options)
    result = parse_json_object(raw)
    if result is None:
        logger.error(f"Failed to parse LLM extraction output for contract {contract_id}, retrying once")
        raw = chat_completion(prompt, provider=provider, **options)
        result = parse_json_object(raw)
        if result is None:
            logger.error(f"Contract {contract_id}: LLM extraction fallback unparsable after retry, skipping")
    return result


def _fill_gaps_with_llm(analysis: ContractAnalysis, text: str, contract_id: str, provider: str) -> ContractAnalysis:
    try:
        llm_result = _extract_with_llm(text, contract_id, provider)
    except Exception as e:
        logger.error(f"LLM extraction fallback failed for contract {contract_id}: {mask_for_log(e)}")
        return analysis
    if not llm_result:
        return analysis

    data = analysis.model_dump()
    filled_fields = []

    # Only fill fields the rule-based pass left empty — a regex that already matched is
    # trusted over the LLM's guess, since it's a deterministic hit on the actual text.
    for field in _LLM_FILLABLE_FIELDS:
        if not data.get(field) and llm_result.get(field):
            value = _clean_llm_field(field, llm_result[field], text)
            if value:
                data[field] = value
                filled_fields.append(field)

    if not data.get("parties") and llm_result.get("parties"):
        # The prompt tells the model to answer null for anything absent from the text, so an
        # anonymised contract yields parties with no name. Party needs name and role, and one
        # such entry used to fail validation for the whole analysis.
        usable = [p for p in llm_result["parties"]
                  if isinstance(p, dict) and str(p.get("name") or "").strip() and str(p.get("role") or "").strip()]
        dropped = len(llm_result["parties"]) - len(usable)
        if dropped:
            logger.info(f"Contract {contract_id}: dropped {dropped} LLM party entries without a name or role")
        if usable:
            data["parties"] = _fix_party_ids(usable)
            filled_fields.append(f"parties(x{len(usable)})")
    if not data.get("contract_type") and llm_result.get("contract_type"):
        data["contract_type"] = llm_result["contract_type"]
        filled_fields.append("contract_type")

    if not data.get("duration"):
        data["duration"] = _duration(data.get("start_date"), data.get("end_date"))

    if filled_fields:
        logger.info(f"LLM extraction fallback filled gaps for contract {contract_id}: {', '.join(filled_fields)}")
    else:
        logger.info(f"LLM extraction fallback found nothing new for contract {contract_id} (rule-based already complete)")

    try:
        return ContractAnalysis(**data)
    except ValidationError as exc:
        # Keep the rule-based analysis: a gap-fill value the schema rejects must not throw
        # away clauses that were extracted from the real text.
        logger.error(f"Contract {contract_id}: LLM gap-fill rejected by schema, keeping rule-based analysis: {mask_for_log(exc)}")
        return analysis


def parse_contract(text: str, contract_id: str, provider: str = DEFAULT_PROVIDER) -> ContractAnalysis:
    logger.info(f"Parsing contract {contract_id} with rule-based extractor")
    text = unicodedata.normalize("NFC", text)

    dates = _extract_dates(text)
    finance = _extract_finance(text)
    penalty = _extract_penalty(text)

    analysis = ContractAnalysis(
        contract_id=contract_id,
        contract_type=_extract_contract_type(text),
        parties=_extract_parties(text),
        execution_date=dates.get("execution_date"),
        start_date=dates.get("start_date"),
        end_date=dates.get("end_date"),
        duration=_duration(dates.get("start_date"), dates.get("end_date")),
        contract_value=finance.get("contract_value"),
        payment_terms=finance.get("payment_terms"),
        payment_method=finance.get("payment_method"),
        termination_clause=_extract_termination(text),
        penalty_clause=penalty.get("penalty_clause"),
        indemnity=penalty.get("indemnity"),
        force_majeure=_extract_force_majeure(text),
        governing_law=_extract_governing_law(text),
        dispute_resolution=_extract_dispute(text),
        confidentiality=_extract_confidentiality(text),
        severability=_extract_severability(text),
        amendments=_extract_amendments(text),
        clauses=_extract_clauses(text),
    )

    return _fill_gaps_with_llm(analysis, text, contract_id, provider)
