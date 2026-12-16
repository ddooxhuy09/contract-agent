"""Topic-guided statute lookup; retrieves evidence without deciding a verdict."""
from __future__ import annotations

import re
import unicodedata
from datetime import date

from langchain_core.documents import Document

from app.agents.effectivity import evaluate_document_effectivity
from app.agents.labor_code_resolver import resolve_labor_code_document
from app.agents.legal_citations import trim_to_provision
from app.core.dates import parse_as_of
from app.core.logging import logger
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
    (r"đám\s*cưới|phép\s*năm|(?:dùng|trừ|sử\s*dụng)\s*phép\b|nghỉ\s*việc\s*riêng|nghỉ[^.\n]{0,40}kết\s*hôn", (115, 113)),
    (r"thai\s*sản|mang\s*thai|lao\s*động\s*nữ|kết\s*hôn|sinh\s*con", (137, 138, 34)),
    (r"tranh\s*chấp|khởi\s*kiện|khiếu\s*nại|tòa\s*án", (190, 187, 188)),
    (r"chấm\s*dứt|thôi\s*việc|nghỉ\s*việc(?!\s*riêng)|tịch\s*thu|giữ.{0,30}lương|lương.{0,30}(?:tháng\s*cuối|kỳ\s*cuối)", (35, 48, 40, 94)),
    (r"trả\s*lương|tiền\s*lương|kỳ\s*hạn.{0,20}lương|lương[^.\n]{0,45}thanh\s*toán|thanh\s*toán[^.\n]{0,45}lương", (97, 95, 94)),
    (r"mức\s*lương|lương[^.\n]{0,45}(?:bao\s*nhiêu|tối\s*thiểu)", (90, 91)),
    (r"nội\s*dung\s*(?:chủ\s*yếu|bắt\s*buộc)|thông\s*tin\s*các\s*bên", (21,)),
    (r"thử\s*việc", (24, 25, 26)),
    (r"bảo\s*mật|bí\s*mật\s*(?:kinh\s*doanh|công\s*nghệ)", (21,)),
    (r"sửa\s*đổi|bổ\s*sung\s*hợp\s*đồng|phụ\s*lục", (33, 22)),
    (r"nghỉ\s*phép|nghỉ\s*hằng\s*năm|nghỉ\s*không\s*hưởng\s*lương|ngày\s*nghỉ|nghỉ\s*hằng\s*tuần|nghỉ\s*ngơi", (113, 111, 115)),
)


def topic_articles(text: str, *, all_topics: bool = False) -> tuple[int, ...]:
    """Keep QA focused by default; full clause review needs every topic in the body."""
    text = unicodedata.normalize("NFC", text)
    heading = text.splitlines()[0] if text else ""
    # A heading names the main issue(s), possibly several ("Thời giờ làm việc và làm thêm giờ");
    # incidental words in the body do not, so the body decides only when the heading matches nothing.
    hits = [articles for pattern, articles in _TOPICS if re.search(pattern, text if all_topics else heading, re.I)]
    if not hits:
        hits = [next((articles for pattern, articles in _TOPICS if re.search(pattern, text, re.I)), ())]
    intent = []
    if re.search(r"thử\s*việc", text, re.I):
        intent.extend((24, 25, 26))
    if re.search(r"thời\s*(?:giờ|gian)\s*làm\s*việc(?:\s*bình\s*thường)?|\d+\s*giờ\s*/\s*ngày", text, re.I):
        intent.append(105)
    if re.search(r"(?:cắt|trừ)[^.\n]{0,35}(?:lương|khiển\s*trách)|(?:lương)[^.\n]{0,35}(?:kỷ\s*luật|khiển\s*trách)", text, re.I):
        intent.extend((127, 102, 124))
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
    if re.search(r"bàn\s*giao", text, re.I) and re.search(r"báo\s*trước", text, re.I):
        intent.extend((35, 48, 5))
    if re.search(r"chấm\s*dứt|thôi\s*việc|nghỉ\s*việc(?!\s*riêng)", text, re.I):
        intent.extend((35, 48))
        if re.search(r"bàn\s*giao", text, re.I):
            intent.append(5)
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


def complete_legal_articles(docs: list[Document], as_of_date: str | None = None) -> list[Document]:
    """Give QA the whole provision found by retrieval, including fallback GraphRAG hits."""
    result, seen = [], set()
    for doc in docs:
        meta = doc.metadata
        match = re.search(r'(?:^|\.)D(\d+)(?:\.|$)', meta.get('path') or '')
        if not meta.get('doc_id') or not match:
            result.append(doc)
            continue
        key = (meta['doc_id'], match[1])
        if key in seen:
            continue
        seen.add(key)
        parts = meta.get('evidence_chunks')
        if not parts:
            repo = get_legal_chunks()
            parts = repo.find_article_chunks(key[0], rf'\.D{key[1]}(\.|$)', 64,
                                             **({'as_of_date': parse_as_of(as_of_date)} if as_of_date else {})) if repo else []
        if parts:
            doc = Document(page_content=_article_text(parts), metadata={
                **meta, 'article': int(key[1]), 'evidence_paths': [path for _, path in parts],
                'evidence_chunks': parts,
            })
        result.append(doc)
    return result


def _exact_documents(repo, law, articles, as_of_date=None):
    result = []
    for article in articles:
        chunks = repo.find_article_chunks(law["doc_id"], rf"\.D{article}(\.|$)", 64,
                                         **({"as_of_date": parse_as_of(as_of_date)} if as_of_date else {}))
        content = _article_text(chunks)
        if content:
            result.append(Document(page_content=content, metadata={
                **law, "doc_number": law["doc_num"], "path": chunks[0][1],
                "article": article, "role": "topic_anchor", "evidence_paths": [x[1] for x in chunks],
                "evidence_chunks": [(text, path) for text, path in chunks],
            }))
    return result


def augment_ip_evidence(docs: list[Document], as_of_date: str | None) -> list[Document]:
    """Keep the copyright ownership provisions ahead of broad IP keyword matches."""
    rows = get_legal_docs().find_rows_by_title("Luật Sở hữu trí tuệ", parse_as_of(as_of_date))
    for row in rows:
        # The article index is for this statute only; do not apply it to a successor law.
        if row[1] != "50/2005/QH11":
            continue
        law = dict(zip(("doc_id", "doc_num", "title", "doc_type", "status_flag", "eff_flag",
                        "eff_from", "eff_to", "issue_date", "source_url"), row))
        if evaluate_document_effectivity(law, as_of_date).ok_to_cite:
            return _exact_documents(get_legal_chunks(), law, (19, 20, 39)) + docs
    return docs


def augment_contract_interpretation_evidence(docs: list[Document], as_of_date: str | None) -> list[Document]:
    """Supply interpretation rules as a supplement, never a compliance verdict."""
    documents, chunks = get_legal_docs(), get_legal_chunks()
    row = next((r for r in documents.find_rows_by_title("Bộ luật Dân sự", parse_as_of(as_of_date))
                if r[1] == "91/2015/QH13"), None) if documents else None
    if not row or chunks is None:
        return docs
    law = dict(zip(("doc_id", "doc_num", "title", "doc_type", "status_flag", "eff_flag",
                    "eff_from", "eff_to", "issue_date", "source_url"), row))
    if not evaluate_document_effectivity(law, as_of_date).ok_to_cite:
        return docs
    existing = {(d.metadata.get("doc_number"), d.metadata.get("article")) for d in docs}
    return docs + [d for d in _exact_documents(chunks, law, (404,))
                   if (d.metadata["doc_number"], d.metadata["article"]) not in existing]


def augment_insurance_evidence(docs: list[Document], focus: str, as_of_date: str | None) -> list[Document]:
    """Retrieve contribution rates and salary bases from verified instruments, not statutory caps alone."""
    focus = unicodedata.normalize('NFC', focus)
    # Multiple-employer health coverage is a participation rule, not a rate question.
    if (re.search(r'BHYT|bảo\s*hiểm\s*y\s*tế', focus, re.I)
            and re.search(r'(?:hai|nhiều|\b[2-9]\b)[^.\n]{0,35}hợp\s*đồng|hợp\s*đồng[^.\n]{0,30}song\s*song', focus, re.I)):
        documents, chunks = get_legal_docs(), get_legal_chunks()
        if documents is not None and chunks is not None:
            row = documents.find_row_by_doc_num(['40/VBHN-VPQH'], name_hint='Bảo hiểm y tế',
                                                  doc_type='Văn bản hợp nhất', issue_date=date(2026, 3, 16))
            if row and str(row[8])[:10] == '2026-03-16':
                law = dict(zip(('doc_id', 'doc_num', 'title', 'doc_type', 'status_flag', 'eff_flag',
                                'eff_from', 'eff_to', 'issue_date', 'source_url'), row))
                if evaluate_document_effectivity(law, as_of_date).ok_to_cite:
                    exact = _exact_documents(chunks, law, (13,), as_of_date)
                    if exact:
                        keys = {(d.metadata['doc_number'], d.metadata['article']) for d in exact}
                        return exact + [d for d in docs if (d.metadata.get('doc_number'), d.metadata.get('article')) not in keys]
    employment_draft = re.search(r'sửa|soạn|viết\s*lại|cụ\s*thể|chi\s*tiết', focus, re.I) and any(
        doc.metadata.get('doc_number') == '45/2019/QH14' and doc.metadata.get('article') == 168
        for doc in docs
    )
    if (not re.search(r'bảo\s*hiểm|BHXH|BHYT|BHTN', focus, re.I)
            or not (employment_draft or re.search(r'(?:mức|tỷ\s*lệ|phần|tiền)\s*đóng|đóng[^.\n]{0,35}(?:bao\s*nhiêu|phần\s*trăm|%)|trích\s*nộp', focus, re.I))
            or re.search(r'nhân\s*thọ|bảo\s*hiểm\s*(?:xe|tự\s*nguyện)', focus, re.I)):
        return docs
    documents, chunks = get_legal_docs(), get_legal_chunks()
    if documents is None or chunks is None:
        return docs
    # Article indexes belong only to these verified identities; a successor needs its own index.
    families = (
        (('19/VBHN-VPQH', 'Văn bản hợp nhất', 'Bảo hiểm xã hội', date(2026, 2, 12), (2, 31, 33, 34)),
         ('41/2024/QH15', 'Luật', 'Bảo hiểm xã hội', date(2024, 6, 29), (2, 31, 33, 34))),
        (('188/2025/NĐ-CP', 'Nghị định', 'Bảo hiểm y tế', date(2025, 7, 1), (6,)),),
        (('374/2025/NĐ-CP', 'Nghị định', 'bảo hiểm thất nghiệp', date(2025, 12, 31), (4, 5, 7)),),
        (('58/2020/NĐ-CP', 'Nghị định', 'tai nạn lao động', date(2020, 5, 27), (4, 5)),),
        (('158/2025/NĐ-CP', 'Nghị định', 'bảo hiểm xã hội bắt buộc', date(2025, 6, 25), (43,)),),
    )
    exact = []
    for family in families:
        subject = family[0][2]
        requested = [name for name, pattern in (
            ('Bảo hiểm xã hội', r'BHXH|bảo\s*hiểm\s*xã\s*hội'),
            ('Bảo hiểm y tế', r'BHYT|bảo\s*hiểm\s*y\s*tế'),
            ('bảo hiểm thất nghiệp', r'BHTN|bảo\s*hiểm\s*thất\s*nghiệp'),
            ('tai nạn lao động', r'tai\s*nạn\s*lao\s*động'),
        ) if re.search(pattern, focus, re.I)]
        if requested and not employment_draft and not any(name.casefold() in subject.casefold() for name in requested):
            continue
        for number, kind, subject, issued, articles in family:
            row = documents.find_row_by_doc_num([number], name_hint=subject, doc_type=kind, issue_date=issued)
            if not row or str(row[8])[:10] != issued.isoformat():
                continue
            law = dict(zip(('doc_id', 'doc_num', 'title', 'doc_type', 'status_flag', 'eff_flag',
                            'eff_from', 'eff_to', 'issue_date', 'source_url'), row))
            if not evaluate_document_effectivity(law, as_of_date).ok_to_cite:
                continue
            found = _exact_documents(chunks, law, articles, as_of_date)
            if found:
                exact.extend(found)
                break
    if not exact:
        return docs
    keys = {(d.metadata['doc_number'], d.metadata['article']) for d in exact}
    if not re.search(r'trần|tối\s*đa|tối\s*thiểu', focus, re.I):
        # Actual-rate questions do not need duplicate cap provisions once their implementing rule is present.
        if ('188/2025/NĐ-CP', 6) in keys:
            keys.add(('25/2008/QH12', 13))
        if ('374/2025/NĐ-CP', 4) in keys:
            keys.add(('74/2025/QH15', 33))
    logger.info('QA insurance evidence added=%s instruments=%s', len(exact), sorted({d.metadata['doc_number'] for d in exact}))
    return exact + [d for d in docs if (d.metadata.get('doc_number'), d.metadata.get('article')) not in keys]


def augment_legal_evidence(docs: list[Document], focus: str, as_of_date: str | None, *, contract_context: str = "",
                           articles: tuple[int, ...] | None = None, limit: int | None = 5,
                           preserve_retrieved: bool = False, native_articles: tuple[int, ...] = ()) -> list[Document]:
    """``articles`` overrides the topic lookup of ``focus`` (a whole-contract review passes every Điều's topics)."""
    labor_source = any(
        (doc.metadata.get("doc_number") in ("45/2019/QH14", "10/2012/QH13")
         or (doc.metadata.get("doc_type") == "Văn bản hợp nhất"
             and re.search(r"hợp nhất Bộ luật Lao động$", doc.metadata.get("title") or "", re.I)))
        and evaluate_document_effectivity(doc.metadata, as_of_date).ok_to_cite
        for doc in docs
    )
    if not labor_source and not re.search(r"lao\s*động|\bNLĐ\b|\bNSDLĐ\b|\bHĐLĐ\b|BHXH|BHYT", f"{focus}\n{contract_context}", re.I):
        return docs
    articles = articles if articles is not None else topic_articles(focus)
    if not articles and not native_articles:
        return docs
    law = resolve_labor_code_document(as_of_date)
    if not law or not law.get("doc_id") or not evaluate_document_effectivity(law, as_of_date).ok_to_cite:
        return docs
    historical = law["doc_num"] == "10/2012/QH13"
    if historical:
        # Verified counterparts only; other topics retain dated vector retrieval.
        counterparts = {17: 20, 20: 22, 21: 23, 22: 24, 35: 37, 36: 38, 62: 62,
                        105: 104, 107: 106, 109: 108, 111: 110, 113: 111, 168: 186}
        articles = tuple(dict.fromkeys(counterparts[a] for a in articles if a in counterparts))
    elif law["doc_num"] != "45/2019/QH14":
        return docs
    if preserve_retrieved and not historical:
        for doc in docs:
            meta = doc.metadata
            if (meta.get('doc_type') == 'Văn bản hợp nhất'
                    and re.search(r'hợp nhất Bộ luật Lao động$', meta.get('title') or '', re.I)
                    and evaluate_document_effectivity(meta, as_of_date).ok_to_cite):
                law = {**meta, 'doc_num': meta.get('doc_number') or meta.get('doc_num')}
                break
    # Explicit references use the instrument's own numbering; only topic intents are translated.
    articles = tuple(dict.fromkeys([*native_articles, *articles]))
    repo = get_legal_chunks()
    if repo is None:
        return docs
    exact = _exact_documents(repo, law, articles, as_of_date if historical or law.get('doc_type') == 'Văn bản hợp nhất' else None)
    if 90 in articles or 91 in articles:
        documents = get_legal_docs()
        rows = documents.find_rows_by_title("Nghị định quy định mức lương tối thiểu", parse_as_of(as_of_date), limit=1) if documents else []
        if rows:
            wage_law = dict(zip(("doc_id", "doc_num", "title", "doc_type", "status_flag", "eff_flag", "eff_from", "eff_to", "issue_date", "source_url"), rows[0]))
            if evaluate_document_effectivity(wage_law, as_of_date).ok_to_cite:
                exact += _exact_documents(repo, wage_law, (3, 6), as_of_date)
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
    elif not historical and (62 in articles or 113 in articles):
        exact += _exact_documents(repo, law, (4, 15))
    if preserve_retrieved:
        # Clause review can cover several legal instruments; BLLĐ anchors cannot replace them.
        keys = {(d.metadata.get("doc_number"), d.metadata.get("article")) for d in exact}
        return exact + [d for d in docs if (
            d.metadata.get("doc_number"),
            int(m[1]) if (m := re.search(r"\.D(\d+)(?:\.|$)", d.metadata.get("path") or "")) else None,
        ) not in keys]
    # QA keeps its focused evidence budget unless the caller requests a full clause review.
    return exact[:limit]
