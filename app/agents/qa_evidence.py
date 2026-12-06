"""Topic-guided statute lookup; retrieves evidence without deciding a verdict."""
from __future__ import annotations

import re
import unicodedata

from langchain_core.documents import Document

from app.agents.effectivity import evaluate_document_effectivity
from app.agents.labor_code_resolver import resolve_labor_code_document
from app.agents.legal_citations import trim_to_provision
from app.infrastructure.retrieval.context import get_legal_chunks, get_legal_docs

# BLLĐ 2019 topic index, checked against the official consolidated 125/VBHN-VPQH.
# These select provisions for compliant and violating text alike, never a label.
_TOPICS = (
    (r"thời\s*hạn(?:\s+và\s+công\s*việc)?\s*(?:của\s*)?hợp\s*đồng|"
     r"loại\s*hợp\s*đồng|xác\s*định\s*thời\s*hạn", (20,)),
    (r"giấy\s*tờ|căn\s*cước|CCCD|CMND|hộ\s*chiếu|văn\s*bằng|bằng\s*cấp|chứng\s*chỉ|đặt\s*cọc", (17,)),
    (r"kỷ\s*luật|phạt\s*tiền|khấu\s*trừ|trừ\s*(?:\d[\d.,]*\s*đồng|lương)|chấm\s*công|đi\s*muộn", (127, 124, 102, 122, 129, 125)),
    (r"đào\s*tạo|học\s*nghề|hoàn\s*trả.{0,30}học\s*phí", (62, 40)),
    (r"thời\s*giờ\s*làm\s*việc|giờ\s*làm\s*việc|ca\s*làm\s*việc", (105,)),
    (r"làm\s*thêm|tăng\s*ca|overtime|\bOT\b", (98, 107)),
    (r"bảo\s*hiểm|BHXH|BHYT", (168,)),
    (r"thai\s*sản|mang\s*thai|lao\s*động\s*nữ|kết\s*hôn|sinh\s*con", (137, 138, 34)),
    (r"tranh\s*chấp|khởi\s*kiện|khiếu\s*nại|tòa\s*án", (190, 187, 188)),
    (r"chấm\s*dứt|thôi\s*việc|nghỉ\s*việc|tịch\s*thu|giữ.{0,30}lương|lương.{0,30}(?:tháng\s*cuối|kỳ\s*cuối)", (35, 48, 40, 94)),
    (r"trả\s*lương|tiền\s*lương|kỳ\s*hạn.{0,20}lương", (97, 95, 94)),
    (r"nội\s*dung\s*(?:chủ\s*yếu|bắt\s*buộc)|thông\s*tin\s*các\s*bên", (21,)),
    (r"thử\s*việc", (24, 25, 26)),
    (r"nghỉ\s*phép|nghỉ\s*hằng\s*năm|nghỉ\s*không\s*hưởng\s*lương|ngày\s*nghỉ|nghỉ\s*hằng\s*tuần|nghỉ\s*ngơi", (113, 111, 115)),
)


def topic_articles(text: str) -> tuple[int, ...]:
    text = unicodedata.normalize("NFC", text)
    heading = text.splitlines()[0] if text else ""
    # A heading names the main issue(s), possibly several ("Thời giờ làm việc và làm thêm giờ");
    # incidental words in the body do not, so the body decides only when the heading matches nothing.
    hits = [articles for pattern, articles in _TOPICS if re.search(pattern, heading, re.I)]
    if not hits:
        hits = [next((articles for pattern, articles in _TOPICS if re.search(pattern, text, re.I)), ())]
    intent = []
    if any(a in (98, 107) for group in hits for a in group) and re.search(r"mang\s*thai|thai\s*sản", text, re.I):
        # A protected worker's overtime needs the special protection before the general overtime rule.
        intent.extend((137, 138))
    if re.search(r"bắt\s*buộc[^.\n]{0,40}(?:ghi|chép|nêu)|phải[^.\n]{0,20}(?:ghi|chép)|nghĩa\s*vụ\s*ghi|không\s*(?:ghi|chép)[^.\n]{0,25}(?:thủ\s*tục|hòa\s*giải|chi\s*tiết|lại)|nội\s*dung[^.\n]{0,15}bắt\s*buộc", text, re.I):
        intent.append(21)
    if 21 in intent and re.search(r"kỷ\s*luật", text, re.I):
        intent.append(122)
        if re.search(r"khiếu\s*nại", text, re.I):
            intent.append(131)
    if re.search(r"hòa\s*giải", text, re.I):
        intent.append(188)
    if re.search(r"kỷ\s*luật|sa\s*thải", text, re.I) and re.search(r"căn\s*cứ|điều\s*kiện", text, re.I):
        intent.append(125)
    if re.search(r"báo\s*trước|thông\s*báo[^.\n]{0,20}chấm\s*dứt", text, re.I) and re.search(r"chấm\s*dứt|nghỉ\s*việc", text, re.I):
        intent.extend((35,36))
        if re.search(r"thỏa\s*thuận", text, re.I):
            intent.append(34)
    return tuple(dict.fromkeys([*intent, *(a for articles in hits for a in articles)]))


def _article_text(rows: list[tuple]) -> str:
    lines = []
    seen = set()
    for text, _path in sorted(rows, key=lambda r: re.sub(r"\d+", lambda m: m.group().zfill(6), r[1])):
        for line in trim_to_provision(text, max_chars=12000).splitlines():
            if line not in seen:
                seen.add(line)
                lines.append(line)
    return "\n".join(lines)


def _exact_documents(repo, law, articles):
    result = []
    for article in articles:
        chunks = repo.find_article_chunks(law["doc_id"], rf"\.D{article}(\.|$)", 64)
        content = _article_text(chunks)
        if content:
            result.append(Document(page_content=content, metadata={
                **law, "doc_number": law["doc_num"], "path": chunks[0][1],
                "article": article, "role": "topic_anchor", "evidence_paths": [x[1] for x in chunks],
                "evidence_chunks": [(text, path) for text, path in chunks],
            }))
    return result


def augment_legal_evidence(docs: list[Document], focus: str, as_of_date: str | None, *, contract_context: str = "",
                           articles: tuple[int, ...] | None = None, limit: int | None = 5) -> list[Document]:
    """``articles`` overrides the topic lookup of ``focus`` (a whole-contract review passes every Điều's topics)."""
    if not re.search(r"lao\s*động|\bNLĐ\b|\bNSDLĐ\b|\bHĐLĐ\b|BHXH|BHYT", f"{focus}\n{contract_context}", re.I):
        return docs
    articles = articles if articles is not None else topic_articles(focus)
    if not articles:
        return docs
    law = resolve_labor_code_document(as_of_date)
    # Article numbers differ in earlier codes; retain normal retrieval for them.
    if not law or law["doc_num"] != "45/2019/QH14" or not evaluate_document_effectivity(law, as_of_date).ok_to_cite:
        return docs
    repo = get_legal_chunks()
    if repo is None:
        return docs
    exact = _exact_documents(repo, law, articles)
    if not exact:
        return docs
    if 190 in articles:
        documents = get_legal_docs()
        row = documents.find_row_by_doc_num(["92/2015/QH13"]) if documents else None
        if row:
            civil = dict(zip(("doc_id", "doc_num", "title", "doc_type", "status_flag", "eff_flag", "eff_from", "eff_to", "issue_date", "source_url"), row))
            if evaluate_document_effectivity(civil, as_of_date).ok_to_cite:
                civil_docs = _exact_documents(repo, civil, (4, 9))
                exact = exact + civil_docs if 21 in articles else civil_docs + exact
    elif 62 in articles or 113 in articles:
        exact += _exact_documents(repo, law, (4, 15))
    # Once direct provisions exist, unrelated vector passages only add scope noise.
    return exact[:limit]
