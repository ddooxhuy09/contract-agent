"""Employment-contract completeness vs Bộ luật Lao động Điều 21 (mandatory contents).

Also extracts job/workplace text used for sector-scope RAG (only focus industry
circulars when the contract's job section mentions that sector).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, replace

from app.agents.labor_code_resolver import resolve_labor_code_document, resolve_rules_code_document
from app.core.dates import parse_as_of
from app.core.masking import PiiVault
from app.document.chunker import find_headings
from app.schemas.contract import ContractAnalysis, LegalCitation, RiskItem


CO, CHUA_DAY_DU, THIEU, KHONG_AP_DUNG = "co", "chua_day_du", "thieu", "khong_ap_dung"
CAN_XAC_MINH = "can_xac_minh"


@dataclass(frozen=True, slots=True)
class Part:
    """One sub-requirement of a mandatory item (e.g. «giới tính» inside «thông tin NLĐ»)."""

    label: str
    pattern: re.Pattern[str]
    # Exclusions are present content; flag them in a note, not as an absent provision.
    negate: re.Pattern[str] | None = None
    pii_kind: str | None = None


@dataclass(frozen=True, slots=True)
class MandatoryField:
    key: str
    label: str
    point: str  # điểm of Điều 21 khoản 1 (matches the corpus path leaf: a b c d dd e g h i k)
    parts: tuple[Part, ...]
    severity: str = "warning"  # missing content → warning
    # Job contexts where the item can legitimately be stated as «không áp dụng».
    na_when: re.Pattern[str] | None = None
    na_unless: re.Pattern[str] | None = None
    article: int = 21

    @property
    def law_ref(self) -> str:
        shown = "đ" if self.point == "dd" else self.point
        return f"Điều {self.article} khoản 1 điểm {shown}"


@dataclass(frozen=True, slots=True)
class FieldAssessment:
    field: MandatoryField
    status: str  # co | chua_day_du | thieu | khong_ap_dung | can_xac_minh
    found: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()
    note: str = ""
    masked: tuple[str, ...] = ()
    unverified: tuple[str, ...] = ()


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "")


def _pat(*alts: str) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{a})" for a in alts), re.IGNORECASE)


_OFFICE_JOB = _pat(
    r"\bAI\b", r"MLOps", r"phần\s*mềm", r"lập\s*trình", r"nghiên\s*cứu", r"văn\s*phòng",
    r"hành\s*chính", r"kế\s*toán", r"nhân\s*sự",
)
_HAZARD_JOB = _pat(
    r"nặng\s*nhọc", r"độc\s*hại", r"nguy\s*hiểm", r"hóa\s*chất", r"công\s*trường",
    r"vận\s*hành\s*máy", r"xưởng",
)
_INSURANCE_EXCLUSION = _pat(
    r"không\s*(?:tham\s*gia\s*)?(?:đóng\s*)?(?:bảo\s*hiểm|BHXH|BHYT|BHTN)",
    r"không\s*có\s*nghĩa\s*vụ\s*đóng\s*(?:bảo\s*hiểm|BHXH|BHYT|BHTN)",
)

# Khoản 1 Điều 21 BLLĐ 2019 — nội dung chủ yếu, split into the sub-items the law lists.
_MANDATORY: tuple[MandatoryField, ...] = (
    MandatoryField(
        "employer_identity",
        "Thông tin NSDLĐ (tên, địa chỉ, người giao kết + chức danh)",
        "a",
        (
            Part("Tên người sử dụng lao động", _pat(r"người\s*sử\s*dụng\s*lao\s*động", r"NSDLĐ", r"công\s*ty")),
            Part("Địa chỉ người sử dụng lao động", _pat(r"địa\s*chỉ", r"trụ\s*sở", r"MST|mã\s*số\s*doanh\s*nghiệp")),
            Part("Họ tên, chức danh người giao kết", _pat(r"đại\s*diện|giám\s*đốc|chức\s*vụ|chức\s*danh")),
        ),
    ),
    MandatoryField(
        "employee_identity",
        "Thông tin NLĐ (họ tên, ngày sinh, giới tính, CCCD/CMND/hộ chiếu)",
        "b",
        (
            Part("Họ tên người lao động", _pat(r"(?:ông|bà)\s+\S+", r"họ\s*(?:và\s*)?tên", r"bên\s*B\s*:"), pii_kind="HO_TEN"),
            Part("Ngày sinh", _pat(r"ngày\s*(?:tháng\s*(?:năm\s*)?)?sinh|sinh\s*ngày"), pii_kind="NGAY_THANG_SINH"),
            Part("Giới tính", _pat(r"giới\s*tính"), pii_kind="GIOI_TINH"),
            Part("Số CCCD/CMND/hộ chiếu", _pat(r"CCCD|CMND|căn\s*cước(?:\s*công\s*dân)?|hộ\s*chiếu"), pii_kind="CCCD"),
        ),
    ),
    MandatoryField(
        "employee_residence",
        "Nơi cư trú / địa chỉ hiện tại của NLĐ",
        "b",
        (
            # Không dùng bare "địa chỉ" — sẽ khớp địa chỉ NSDLĐ trên cùng văn bản.
            Part(
                "Nơi cư trú của người lao động",
                _pat(
                    r"nơi\s*cư\s*trú",
                    r"\bcư\s*trú\s*(?:tại\b|[:：])",
                    r"địa\s*chỉ\s*hiện\s*tại",
                    r"địa\s*chỉ\s*thường\s*trú",
                    r"địa\s*chỉ\s*tạm\s*trú",
                    r"chỗ\s*ở\s*(?:hiện\s*tại|thường\s*trú)",
                    r"(?:thường|tạm)\s*trú(?:\s*và\s*tạm\s*trú)?\s*(?:tại\b|[:：])",
                ),
                pii_kind="DIA_CHI",
            ),
        ),
    ),
    MandatoryField(
        "job_and_workplace",
        "Công việc và địa điểm làm việc",
        "c",
        (
            Part("Công việc phải làm", _pat(r"công\s*việc|chức\s*danh|chức\s*vụ|nội\s*dung\s*công\s*việc")),
            # «Đơn vị / phòng» là bộ phận, không phải địa điểm làm việc cụ thể.
            Part("Địa điểm làm việc cụ thể", _pat(
                r"(?:(?:địa\s*điểm|nơi)\s*làm\s*việc|tại\s*địa\s*điểm)\s*[:：][ \t]*"
                r"(?![ \t]*(?:chưa\s*(?:có|xác\s*định|thỏa\s*thuận)|sẽ\s*thỏa\s*thuận)\b)"
                r"[^\n;]*[^\W_]",
                r"làm[^.\n]{0,100}tại\s*trụ\s*sở\s*(?:bên\s*A|công\s*ty)",
                r"làm\s*việc\s*tại\s+[^\n;]+",
            )),
        ),
    ),
    MandatoryField(
        "term",
        "Thời hạn hợp đồng lao động",
        "d",
        (
            Part("Loại hợp đồng", _pat(r"xác\s*định\s*thời\s*hạn|loại\s*hợp\s*đồng|hợp\s*đ[ồô]ng\s*(?:lao\s*động\s*)?(?:có|không)\s*thời\s*hạn")),
            Part("Thời hạn / ngày bắt đầu – kết thúc", _pat(r"thời\s*hạn|từ\s*ngày.+đến")),
        ),
    ),
    MandatoryField(
        "wage",
        "Mức lương, hình thức / thời hạn trả lương, phụ cấp và khoản bổ sung",
        "dd",
        (
            Part("Mức lương", _pat(
                r"(?:mức\s*lương|lương(?:\s*(?:cơ\s*bản|công\s*việc|chính))?)"
                r"\s*(?:[:：]|là|bằng)?\s*\d[\d.,]*(?:\s*[x×*]\s*\d[\d.,]*)?"
                r"(?:\s*=\s*\d[\d.,]*)?\s*(?:VNĐ|VND|đồng|triệu)\b",
                r"\d[\d.,]*\s*(?:VNĐ|VND|đồng)\s*/\s*(?:tháng|giờ|ngày)",
            )),
            Part("Hình thức trả lương", _pat(r"hình\s*thức\s*trả\s*lương|trả\s*lương\s*(?:bằng|qua)|chuyển\s*khoản|tiền\s*mặt")),
            Part("Thời hạn trả lương", _pat(
                r"(?:kỳ|thời)\s*hạn\s*trả\s*lương\s*[:：]?\s*(?:\d+|một|hai|ba|nửa)\s*(?:ngày|tuần|tháng)\s*(?:một\s*)?lần",
                r"trả\s*lương\s*(?:định\s*kỳ\s*)?(?:mỗi|sau)\s*(?:\d+|một|hai|ba|nửa)\s*(?:ngày|tuần|tháng)",
                r"(?:thời\s*(?:hạn|gian)|ngày)\s*trả\s*lương[^\n;]{0,30}?\d{1,2}\b",
                r"trả\s*lương\s*(?:vào|định\s*kỳ|hằng\s*tháng|hàng\s*tháng)",
                r"trả\s*lương\s*(?:định\s*kỳ\s*)?(?:hằng|hàng)\s*(?:tháng|tuần|ngày)\b",
                r"(?:lương\s*(?:được\s*)?)?trả\s*(?:lương\s*)?(?:định\s*kỳ\s*)?(?:bằng\s*(?:chuyển\s*khoản|tiền\s*mặt)\s*)?"
                r"(?:một\s*lần\s*)?(?:vào\s*)?ngày\s*\d{1,2}\b",
                r"trả\s*lương\s*(?:định\s*kỳ\s*)?(?:vào\s*)?(?:ngày\s*)?(?:cuối|đầu)(?:\s*cùng|\s*tiên)?\s*tháng",
            )),
            Part("Phụ cấp và các khoản bổ sung", _pat(
                r"phụ\s*cấp|khoản\s*bổ\s*sung|tiền\s*thưởng|thưởng\s",
                r"(?:hỗ\s*trợ|trợ\s*cấp)[^;\n]{0,160}(?:cộng|chi\s*trả|trả\s*cùng)[^;\n]{0,80}(?:lương|thu\s*nhập)",
                r"(?:hỗ\s*trợ|trợ\s*cấp)\s+(?:hằng|hàng)\s*tháng",
            )),
        ),
    ),
    MandatoryField(
        "pay_raise",
        "Chế độ nâng bậc, nâng lương",
        "e",
        (Part("Chế độ nâng bậc, nâng lương", _pat(r"nâng\s*bậc|nâng\s*lương|xét\s*nâng\s*lương|điều\s*chỉnh\s*lương")),),
    ),
    MandatoryField(
        "working_hours_rest",
        "Thời giờ làm việc, thời giờ nghỉ ngơi",
        "g",
        (
            Part("Thời giờ làm việc", _pat(
                r"thời\s*(?:giờ|gian)\s*làm\s*việc|giờ\s*làm\s*việc|\d+\s*tiếng\s*/\s*ngày|\d+\s*giờ\s*/\s*(?:ngày|tuần)",
                r"(?:sáng|chiều|ca)\s*(?:từ\s*)?\d{1,2}\s*(?:h|giờ)\s*\d{0,2}\s*(?:đến|[-–])\s*\d{1,2}\s*(?:h|giờ)",
            )),
            # «ngày nghỉ cuối tuần» trong câu bắt làm thêm giờ không phải chế độ nghỉ ngơi.
            Part(
                "Thời giờ nghỉ ngơi",
                _pat(
                    r"thời\s*giờ\s*nghỉ\s*ngơi", r"nghỉ\s*ngơi", r"nghỉ\s*giữa\s*(?:giờ|ca)",
                    r"nghỉ\s*(?:hằng|hàng)\s*tuần", r"nghỉ\s*phép", r"nghỉ\s*hằng\s*năm", r"nghỉ\s*lễ",
                ),
            ),
        ),
    ),
    MandatoryField(
        "ppe",
        "Trang bị bảo hộ lao động",
        "h",
        (Part("Trang bị bảo hộ lao động", _pat(r"bảo\s*hộ\s*lao\s*động|trang\s*(?:thiết\s*)?bị\s*bảo\s*hộ|phương\s*tiện\s*bảo\s*vệ")),),
        na_when=_OFFICE_JOB,
        na_unless=_HAZARD_JOB,
    ),
    MandatoryField(
        "social_insurance",
        "Bảo hiểm xã hội, bảo hiểm y tế và bảo hiểm thất nghiệp",
        "i",
        (
            Part(
                "Bảo hiểm xã hội",
                _pat(r"bảo\s*hiểm\s*xã\s*hội|\bBHXH\b"),
                negate=_INSURANCE_EXCLUSION,
            ),
            Part("Bảo hiểm y tế", _pat(r"bảo\s*hiểm[^.;\n]{0,40}\by\s*tế\b", r"\bBHYT\b"), negate=_INSURANCE_EXCLUSION),
            Part("Bảo hiểm thất nghiệp", _pat(r"bảo\s*hiểm[^.;\n]{0,70}\bthất\s*nghiệp\b", r"\bBHTN\b"), negate=_INSURANCE_EXCLUSION),
        ),
    ),
    MandatoryField(
        "training",
        "Đào tạo, bồi dưỡng, nâng cao trình độ, kỹ năng nghề",
        "k",
        # «Chi phí đào tạo» trong điều khoản bồi thường không phải chế độ đào tạo.
        (Part("Chế độ đào tạo, bồi dưỡng, nâng cao kỹ năng", _pat(r"chế\s*độ\s*đào\s*tạo|được\s*đào\s*tạo|bồi\s*dưỡng|nâng\s*cao\s*trình\s*độ|kỹ\s*năng\s*nghề|đào\s*tạo\s*theo\s*(?:nhu\s*cầu|yêu\s*cầu)\s*công\s*việc")),),
    ),
)


def is_labor_contract(analysis: ContractAnalysis | None, text: str) -> bool:
    blob = _nfc(f"{(analysis.contract_type if analysis else '') or ''} {text[:2000]}")
    # OCR tone errors in a title do not change its contract category; never rewrite the body or figures.
    plain = "".join(c for c in unicodedata.normalize("NFD", blob.casefold().replace("đ", "d"))
                    if unicodedata.category(c) != "Mn")
    return bool(
        re.search(r"\bhop\s*dong\s*lao\s*dong\b|\bhdld\b|nguoi\s*su\s*dung\s*lao\s*dong", plain)
    )


def extract_job_context(text: str, analysis: ContractAnalysis | None = None) -> str:
    """Pull job, workplace and stated applicability facts, without inferring missing facts."""
    parts: list[str] = []
    if analysis and analysis.contract_type:
        parts.append(analysis.contract_type)
    body = _nfc(text)
    # Read actual scope sections regardless of their numbering or order.
    headings = find_headings(body)
    sections = []
    for index, heading in enumerate(headings):
        stop = headings[index + 1].start() if index + 1 < len(headings) else len(body)
        block = body[heading.start():stop].strip()
        title = block.split("\n", 1)[0]
        if re.search(r"loại\s*hợp\s*đồng|thời\s*hạn|công\s*việc|chức\s*danh|bối\s*cảnh|điều\s*kiện\s*áp\s*dụng", title, re.I):
            priority = 0 if re.search(r"loại\s*hợp\s*đồng|thời\s*hạn", title, re.I) else 1
            sections.append((priority, block[:1500]))
    if sections:
        parts.extend(block for _, block in sorted(sections, key=lambda item: item[0]))
    else:
        for clause in (analysis.clauses if analysis else []) or []:
            title = (clause.title or "").lower()
            if any(k in title for k in ("công việc", "thời hạn", "chức danh", "bối cảnh", "điều kiện áp dụng")):
                parts.append(f"{clause.title or ''} {clause.summary or ''}")
    # Identity lines often carry company industry hint
    identity = re.split(r"(?im)^\s*(?:\*{0,2}\s*)?Điều\s+\d+\b", body, maxsplit=1)[0]
    m2 = re.search(r"công\s*ty[^\n]{5,160}", identity, re.I)
    if m2:
        parts.append(m2.group(0))
    employer = re.split(r"(?:người\s*lao\s*động|bên\s*B)\s*[:：]", identity, maxsplit=1, flags=re.I)[0]
    address = re.search(r"địa\s*chỉ\s*[:：]\s*[^\n;]+", employer, re.I)
    if address:
        parts.append("Địa chỉ NSDLĐ (chỉ để đối chiếu nếu cũng là nơi làm việc): " + address[0])
    # Harvest distinctive workplace tokens even if Điều 1 regex misses.
    for pat in (
        r"\bAI\b",
        r"MLOps",
        r"Vision\s*Transformers?",
        r"Phòng\s+Nghiên\s*cứu[^\n.]{0,80}",
        r"Thực\s*tập\s*sinh[^\n.]{0,40}",
    ):
        hit = re.search(pat, body, re.I)
        if hit:
            parts.append(hit.group(0))
    return _nfc(" ".join(dict.fromkeys(p for p in parts if p)))[:1500]


def _employee_section(body: str) -> str | None:
    heading = re.search(r"(?:người\s*lao\s*động|bên\s*B)\s*(?:\([^\n)]{0,50}\))?\s*[:：]", body, re.I)
    if not heading:
        return None
    section = body[heading.start():]
    end = re.search(r"\n\s*(?:\*{0,2}Điều\s*\d|người\s*sử\s*dụng\s*lao\s*động\s*:|bên\s*A\s*:)", section, re.I)
    return section[:end.start()] if end else section


def _personal_value(body: str, part: Part) -> tuple[str, bool]:
    """Check labeled values locally; a token without its vault is evidence to verify, not an absent field."""
    uncertain = False
    for match in part.pattern.finditer(body):
        line_end = body.find("\n", match.end())
        tail = body[match.end():line_end if line_end >= 0 else len(body)].split(";", 1)[0]
        value = re.sub(r"^[\s:：]+", "", tail)
        evidence_end = line_end if line_end >= 0 else len(body)
        if not value and line_end >= 0:
            following = re.match(r"\n[ \t]*([^\n]+)", body[line_end:])
            if following and not re.search(
                r"^[^:：]{0,45}[:：]|^(?:Điều\s*\d|Bên\s*[AB]|Hai\s*bên|Ngày\s*sinh|Giới\s*tính|CCCD|Họ\s*tên)",
                following[1], re.I,
            ):
                value = following[1].strip()
                evidence_end = line_end + following.end()
        if part.pii_kind == "HO_TEN" and re.match(r"(?:ông|bà)\s", match[0], re.I):
            value = re.sub(r"^(?:ông|bà)\s+", "", match[0], flags=re.I) + " " + tail
        value = re.split(r"(?i)(?:ngày\s*sinh|giới\s*tính|số\s*CCCD|địa\s*chỉ)\s*[:：]", value)[0].strip()
        if re.search(r"\[[A-Z_]+_\d+\]|\[(?:đã\s*(?:ẩn|che)|redacted)\]", value, re.I):
            uncertain = True
            continue
        if not re.search(r"[^\W_]", value, re.UNICODE) or re.fullmatch(r"\[[^]]*\]|chưa\s*(?:có|cung\s*cấp)|n/a|null", value, re.I):
            continue
        vault = PiiVault()
        vault.mask(body[match.start():evidence_end])
        return CO, any(token.startswith(f"[{part.pii_kind}_") for token in vault.masked_tokens)
    return (CAN_XAC_MINH if uncertain else THIEU), False


def assess_mandatory_fields(text: str, analysis: ContractAnalysis | None = None, *, as_of_date: str | None = None) -> list[FieldAssessment]:
    """Assess presence on original text; unresolved redactions are distinct from missing values."""
    body = _nfc(text)
    employee = _employee_section(body)
    job = f"{extract_job_context(body, analysis)} {body[:4000]}"
    out: list[FieldAssessment] = []
    for field in _MANDATORY:
        if _content_article(as_of_date) == 23:
            parts = tuple(p for p in field.parts if p.label not in {
                "Họ tên, chức danh người giao kết", "Bảo hiểm thất nghiệp",
            })
            field = replace(field, article=23, parts=parts,
                            label="Bảo hiểm xã hội và bảo hiểm y tế" if field.key == "social_insurance" else field.label)
        found: list[str] = []
        missing: list[str] = []
        notes: list[str] = []
        masked: list[str] = []
        unverified: list[str] = []
        for part in field.parts:
            if part.pii_kind:
                scoped = employee if employee is not None and field.key.startswith("employee_") else body
                checked_part = part
                if field.key == "employee_residence" and employee is not None:
                    checked_part = Part(part.label, _pat(part.pattern.pattern, r"địa\s*chỉ\s*:"), pii_kind=part.pii_kind)
                presence, was_masked = _personal_value(scoped, checked_part)
                if presence == CAN_XAC_MINH:
                    unverified.append(part.label)
                elif presence == THIEU:
                    missing.append(part.label)
                else:
                    found.append(part.label)
                    if was_masked:
                        masked.append(part.label)
                continue
            if not part.pattern.search(body):
                missing.append(part.label)
            else:
                found.append(part.label)
                if part.negate is not None and part.negate.search(body):
                    notes.append("Đã có nội dung bảo hiểm nhưng có thỏa thuận không tham gia đóng; "
                                 "đây không phải nội dung vắng mặt. Tính hợp pháp được kiểm tra ở cảnh báo riêng.")
        if field.key == "training" and missing and re.search(r"chi\s*phí\s*đào\s*tạo", body, re.I):
            found.append("Chi phí / bồi hoàn đào tạo")
            notes.append("Nội dung chi phí hoặc bồi hoàn chưa thể hiện chế độ đào tạo, bồi dưỡng và nâng cao kỹ năng.")
        if field.key == "employee_identity" and "Giới tính" in missing and re.search(
            r"(?:người\s*lao\s*động|NLĐ|bên\s*B)\s*:\s*(?:ông|bà)\b", body, re.I
        ):
            missing.remove("Giới tính")
            unverified.append("Giới tính")
            notes.append("Đã có cách xưng hô “ông/bà”; cần xác nhận thông tin giới tính, không tự suy hoặc kết luận thiếu.")
        if unverified:
            notes.append("Các thông tin sau cần đối chiếu lại với hợp đồng gốc: " + "; ".join(unverified) + ". Chưa thể xác nhận đầy đủ; không kết luận là hợp đồng bị thiếu.")
        if masked:
            notes.append("Các thông tin cá nhân nhạy cảm sau đã có trong hợp đồng và được che trước khi gửi cho AI phân tích để bảo vệ thông tin của bạn: " + "; ".join(masked) + ".")
        if unverified and not missing:
            status = CAN_XAC_MINH
        elif not missing:
            status = CO
        elif found or unverified:
            status = CHUA_DAY_DU
        elif field.na_when is not None and field.na_when.search(job) and not (
            field.na_unless is not None and field.na_unless.search(job)
        ):
            status = CAN_XAC_MINH
            unverified.extend(missing)
            missing.clear()
            notes.append("Chưa có dữ kiện xác định nhu cầu bảo hộ; tên công việc văn phòng/nghiên cứu không tự chứng minh không áp dụng. Cần xác nhận điều kiện và trang bị thực tế.")
        else:
            status = THIEU
        if status == KHONG_AP_DUNG:
            notes.append("Công việc văn phòng/nghiên cứu: có thể ghi rõ «không áp dụng» trong hợp đồng.")
        note = " ".join(dict.fromkeys(notes))
        out.append(FieldAssessment(field, status, tuple(found), tuple(missing), note, tuple(masked), tuple(unverified)))
    return out


def required_content_table(assessments: list[FieldAssessment]) -> list[dict]:
    """JSON-friendly checklist stored on ``ContractAnalysis.required_content``."""
    return [
        {
            "key": a.field.key,
            "noi_dung": a.field.label,
            "can_cu": a.field.law_ref,
            "trang_thai": a.status,
            "da_co": list(a.found),
            "con_thieu": list(a.missing),
            "ghi_chu": a.note or None,
            "nguon_kiem_tra": "van_ban_goc" if not a.unverified else "can_doi_chieu_ban_goc",
            "da_che_khi_gui_llm": list(a.masked),
            "can_xac_minh": list(a.unverified),
        }
        for a in assessments
    ]


def field_is_covered(text: str, field: MandatoryField) -> bool:
    return next((a.status == CO for a in assess_mandatory_fields(text) if a.field is field), False)


def missing_mandatory_fields(text: str) -> list[MandatoryField]:
    """Items that are absent or only partly present (not «không áp dụng»)."""
    return [a.field for a in assess_mandatory_fields(text) if a.status in (THIEU, CHUA_DAY_DU)]


def _reason(a: FieldAssessment) -> str:
    if a.status == CAN_XAC_MINH:
        return f"[Cần xác minh] {a.field.label}: {a.note or 'cần đối chiếu bản gốc; không kết luận thiếu hoàn toàn.'}"
    if a.status == THIEU:
        return f"[Thiếu hoàn toàn] {a.field.label} ({a.field.law_ref})."
    return (
        f"[Chưa đầy đủ] {a.field.label} ({a.field.law_ref}) — đã xác nhận: {'; '.join(a.found) or 'chưa có giá trị gốc'}; "
        f"còn thiếu / chưa ghi rõ: {'; '.join(a.missing)}."
        + (f" {a.note}" if a.note else "")
    )


def _content_article(as_of_date=None):
    return 23 if parse_as_of(as_of_date).year < 2021 else 21


def _content_law(as_of_date):
    labor = resolve_rules_code_document(as_of_date)
    return labor if labor or _content_article(as_of_date) == 21 else resolve_labor_code_document(as_of_date)


def _mandatory_citations(points, labor, as_of_date):
    article = _content_article(as_of_date)
    doc_num = (labor or {}).get("doc_num") or ("10/2012/QH13" if article == 23 else "45/2019/QH14")
    doc_title = (labor or {}).get("title") or "Bộ luật Lao động"

    from app.agents.effectivity import citation_status_for_labor
    from app.agents.labor_code_resolver import fetch_provision
    from app.agents.legal_citations import build_source_deep_link, format_path_location

    eff = citation_status_for_labor(labor, as_of_date)
    citations: list[LegalCitation] = []
    if not labor or eff.ok_to_cite:
        # One citation per affected điểm — exactly that điểm, not the whole Điều 21.
        for point in dict.fromkeys(points):
            prov = fetch_provision(labor["doc_id"], article, 1, point,
                                   **({"as_of_date": as_of_date} if article == 23 else {})) if labor else None
            loc = format_path_location(prov["path"]) if prov else {}
            shown = "đ" if point == "dd" else point
            citations.append(
                LegalCitation(
                    title=f"Điều {article} khoản 1 điểm {shown} — {doc_title}",
                    summary="" if prov else f"Điều {article} khoản 1: nội dung chủ yếu bắt buộc của hợp đồng lao động.",
                    doc_number=str(doc_num),
                    article=loc.get("article") or f"Điều {article}",
                    clause=loc.get("clause") or "Khoản 1",
                    point=loc.get("point"),
                    location=loc.get("location"),
                    quote=prov["quote"] if prov else None,
                    evidence_path=prov["path"] if prov else None,
                    source_url=(labor or {}).get("source_url"),
                    deep_link=build_source_deep_link(
                        (labor or {}).get("source_url"), None, prov.get("source_quote") or prov["quote"],
                        evidence_path=prov["path"],
                    ) if prov else None,
                    status=eff.status_label if labor else "Chưa đối chiếu kho — chưa xác nhận hiệu lực",
                )
            )

    return citations


def enrich_required_content(analysis: dict) -> dict:
    """Hydrate all checklist statuses without rerunning assessment or changing saved snapshots."""
    fields = {field.key: field for field in _MANDATORY}
    as_of = (analysis.get("legal_as_of") or {}).get("ngay_doi_chieu") or analysis.get("execution_date") or analysis.get("start_date")
    article = _content_article(as_of)
    items = [{**item, "can_cu": (item.get("can_cu") or "").replace("Điều 21", f"Điều {article}")}
             for item in analysis.get("required_content") or []] if article == 23 else analysis.get("required_content") or []
    pending = [item for item in items if item.get("key") in fields
               and not any(cite.get("quote") and cite.get("evidence_path")
                           and (article != 23 or cite.get("doc_number") == "10/2012/QH13")
                           for cite in item.get("legal_citations") or [])]
    if not pending:
        return analysis
    labor = _content_law(as_of)
    if not labor:
        return analysis
    citations = _mandatory_citations((fields[item["key"]].point for item in pending), labor, as_of)
    by_point = {cite.point.removeprefix("Điểm ").replace("dd", "đ"): cite.model_dump()
                for cite in citations if cite.point and cite.quote and cite.evidence_path}
    hydrated = []
    for item in items:
        field = fields.get(item.get("key"))
        source = by_point.get(field.point.replace("dd", "đ")) if field else None
        hydrated.append({**item, "legal_citations": [source]} if source and item in pending else item)
    return {**analysis, "required_content": hydrated}


def check_labor_completeness(
    text: str,
    analysis: ContractAnalysis | None = None,
    *,
    as_of_date: str | None = None,
) -> list[RiskItem]:
    """Emit one risk item for Điều 21 mandatory contents that are absent or incomplete."""
    if not is_labor_contract(analysis, text):
        return []

    assessments = assess_mandatory_fields(text, analysis, as_of_date=as_of_date)
    gaps = [a for a in assessments if a.status in (THIEU, CHUA_DAY_DU, CAN_XAC_MINH)]
    if not gaps:
        return []
    not_applicable = [a for a in assessments if a.status == KHONG_AP_DUNG]

    labor = _content_law(as_of_date)
    article = _content_article(as_of_date)
    doc_num = (labor or {}).get("doc_num") or ("10/2012/QH13" if article == 23 else "45/2019/QH14")
    from app.agents.effectivity import citation_status_for_labor
    from app.agents.legal_citations import evidence_confidence

    eff = citation_status_for_labor(labor, as_of_date)
    citations = _mandatory_citations((a.field.point for a in gaps), labor, as_of_date)

    residence_gap = any(a.field.key == "employee_residence" and a.missing for a in gaps)
    topic_labels = [a.field.label.split("(")[0].strip() for a in gaps]
    if residence_gap:
        # Put residence first so the list card surfaces it
        topic_labels = [
            "Thiếu địa chỉ / nơi cư trú NLĐ",
            *[t for t in topic_labels if "cư trú" not in t.lower() and "địa chỉ" not in t.lower()],
        ]
    n_missing = sum(a.status == THIEU for a in gaps)
    n_partial = sum(a.status == CHUA_DAY_DU for a in gaps)
    n_unverified = sum(a.status == CAN_XAC_MINH for a in gaps)
    bullets = [f"- {_reason(a)}".replace("Điều 21", f"Điều {article}") for a in gaps]
    bullets += [f"- [Không áp dụng — nên ghi rõ] {a.field.label}." for a in not_applicable]
    # Regex checks can miss unusual phrasing, so absence is never certain: cap at 0.8.
    conf, notes = evidence_confidence(citations, 0.8)
    if not labor or not eff.verified:
        conf = min(conf, 0.55)
    return [
        RiskItem(
            clause_ref="Hợp đồng (toàn văn)",
            title=(
                "Thiếu địa chỉ / nơi cư trú NLĐ và nội dung bắt buộc khác"
                if residence_gap
                else "Nội dung chủ yếu bắt buộc cần đối chiếu" if n_unverified and not n_missing and not n_partial
                else "Thiếu nội dung chủ yếu bắt buộc của HĐLĐ"
            ),
            issue=(
                (f"Chưa thể xác minh một số nội dung hoặc điều kiện áp dụng theo Điều {article} khoản 1 Bộ luật Lao động "
                 if n_unverified and not n_missing and not n_partial
                 else f"Hợp đồng lao động chưa thể hiện đủ các nội dung chủ yếu theo Điều {article} khoản 1 Bộ luật Lao động ")
                +
                f"({n_missing} mục không tìm thấy giá trị, {n_partial} mục chưa đầy đủ, {n_unverified} mục cần xác minh). "
                + ("Đặc biệt: chưa ghi nơi cư trú / địa chỉ hiện tại của NLĐ. " if residence_gap else "")
                + "Các mục sau không tìm thấy hoặc chưa đủ rõ trong văn bản."
            ),
            severity="warning",
            summary_topics=["Cần xác minh nội dung bắt buộc" if n_unverified and not n_missing and not n_partial else "Thiếu nội dung bắt buộc", f"Điều {article} BLLĐ", *topic_labels[:4]],
            reasons=[
                "Thông tin được kiểm tra trực tiếp trên hợp đồng gốc trước khi che để bảo vệ thông tin cá nhân. "
                "Nếu thông tin đã được che và chưa thể kiểm tra bản gốc, bạn sẽ được nhắc đối chiếu lại, thay vì báo là hợp đồng bị thiếu.",
                *[_reason(a).replace("Điều 21", f"Điều {article}") for a in gaps],
            ],
            impact=[
                "Hợp đồng có nguy cơ bị coi là không đầy đủ nội dung chủ yếu theo pháp luật lao động.",
                "Rủi ro khi thanh tra / tranh chấp về quyền lợi NLĐ chưa được thỏa thuận rõ.",
            ],
            actions=[
                "Đối chiếu bản gốc đối với trường chỉ còn token che trước khi kết luận thiếu hoặc bổ sung.",
                *(["Bổ sung nơi cư trú / địa chỉ hiện tại của NLĐ."] if residence_gap else []),
                f"Bổ sung từng mục còn thiếu / chưa đầy đủ theo Điều {article} khoản 1 Bộ luật Lao động.",
                "Đối chiếu Thông tư hướng dẫn nội dung HĐLĐ (nếu áp dụng) để ghi đủ thông tin định danh và chế độ.",
            ],
            legal_basis=f"Điều {article} khoản 1 Bộ luật Lao động ({doc_num}) — {eff.status_label}",
            legal_citations=citations or None,
            recommendation="\n".join(bullets),
            confidence=round(conf, 2),
            confidence_notes=notes or ["Phát hiện thiếu dựa trên đối chiếu mẫu câu, có thể bỏ sót cách diễn đạt khác."],
        )
    ]
