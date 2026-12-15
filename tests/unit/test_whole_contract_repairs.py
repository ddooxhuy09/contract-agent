from contextlib import contextmanager
from datetime import date
import json
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from PIL import Image

from app.agents import labor_completeness as completeness
from app.agents import risk_flagger
from app.agents.clause_parser import _extract_clauses
from app.document import parser
from app.document.chunker import annex_units, find_headings


@pytest.mark.parametrize("heading", ["ĐIỀU", "ĐIÊU", "Điêu"])
def test_ocr_heading_variant_keeps_the_same_article_numbers(heading):
    text = f"{heading} 1: Công việc\nNội dung.\n{heading} 2: Tiền lương\nNội dung."
    assert [m.group(1) for m in find_headings(text)] == ["1", "2"]
    assert [c.clause_number for c in _extract_clauses(text)] == ["1", "2"]


@pytest.mark.parametrize("title", ["HỢP ĐÓNG LAO ĐỌNG", "HỢP ĐÔNG LAO ĐỘNG", "Hợp đồng lao đọng"])
def test_ocr_tone_errors_do_not_disable_labor_checklist(title):
    from app.agents.clause_parser import _extract_contract_type

    text = title + "\nĐiều 1: Công việc\nCông việc theo hợp đồng."
    assert completeness.is_labor_contract(None, text)
    assert _extract_contract_type(text) == "Hợp đồng lao động"


def test_labor_category_normalization_does_not_classify_an_unrelated_service_title():
    assert not completeness.is_labor_contract(None, "HỢP ĐỒNG DỊCH VỤ\nĐiều 1. Cung cấp dịch vụ.")


def test_ocr_stretched_pass_must_retain_whole_page(monkeypatch):
    calls = []

    def candidate(image):
        calls.append(image.size)
        if len(calls) == 1:
            return "chữ méo " * 100, 45, 100, 50
        return "Điều 1. Nội dung rõ " * 95, 96, 95, 0

    monkeypatch.setattr(parser, "_ocr_candidate", candidate)
    text = parser._ocr_image(Image.new("L", (3508, 2480), "white"))
    assert "Điều 1." in text
    assert calls == [(3508, 2480), (1754, 2480)]


def test_ocr_confident_narrow_fragment_cannot_replace_full_page(monkeypatch):
    original = "Nội dung chưa rõ nhưng phải giữ " * 100
    passes = iter([(original, 45, 100, 40), ("Tiêu đề", 99, 5, 0), (original, 44, 100, 40)])
    monkeypatch.setattr(parser, "_ocr_candidate", lambda image: next(passes))
    assert parser._ocr_image(Image.new("L", (3508, 2480), "white")) == original


def test_annex_articles_do_not_replace_main_articles():
    text = "Điều 1. Lương\nLương chính 18 triệu.\nPHỤ LỤC 02\nĐiều 1. Thưởng\nThưởng có điều kiện.\nĐiều 2. Hiệu lực\nTheo hợp đồng."
    assert [m.group(1) for m in find_headings(text)] == ["1"]
    assert [c.clause_number for c in _extract_clauses(text)] == ["1", "PL02.1", "PL02.2"]
    assert "18 triệu" not in annex_units(text)[0][1]
    assert "Thưởng có điều kiện" in annex_units(text)[0][1]


def test_unnumbered_annex_and_degree_attachment_have_distinct_scope():
    text = "Điều 1. Lương\nLương chính.\nPHỤ LỤC HỢP ĐỒNG\n1. Thưởng\nCó điều kiện.\n2. Thời hạn\nTheo hợp đồng."
    assert [n for n, _ in annex_units(text)] == ["PL01.1", "PL01.2"]
    assert annex_units("Điều 1. Hiệu lực\nHợp đồng.\nBẰNG CỬ NHÂN\nChuyên ngành: Kế toán") == []


def test_annex_receives_main_contract_pay_and_not_identity(monkeypatch):
    monkeypatch.setattr(risk_flagger, "get_contract_chunks", lambda: SimpleNamespace(list_contents=lambda cid: [
        "Điều 1. Các bên\nTên nhân viên.", "Điều 2. Lương\nLương chính 18 triệu.",
        "PHỤ LỤC 02\n1. Lương 15 triệu.", "PHỤ LỤC 02\n2. Hiệu lực kể từ ngày ký.",
    ]))
    context = risk_flagger._referenced_clauses("Lương 15 triệu.", "PHỤ LỤC 02", "contract")
    assert "18 triệu" in context and "Tên nhân viên" not in context
    assert "Hiệu lực kể từ ngày ký" in context


def test_historical_checklist_uses_2012_article_and_source_window(monkeypatch):
    from app.agents import labor_code_resolver

    law = {"doc_id": "old", "doc_num": "10/2012/QH13", "title": "Bộ luật Lao động 2012",
           "status_flag": 2, "eff_from": "2013-05-01", "eff_to": "2021-01-01"}
    calls = []
    monkeypatch.setattr(completeness, "resolve_rules_code_document", lambda d: None)
    monkeypatch.setattr(completeness, "resolve_labor_code_document", lambda d: law)

    def provision(doc_id, article, clause, point, **kwargs):
        calls.append((doc_id, article, clause, kwargs["as_of_date"]))
        return {"quote": "Nội dung hợp đồng lao động phải có.", "path": f"old.D23.K1.{point}"}

    monkeypatch.setattr(labor_code_resolver, "fetch_provision", provision)
    risk = completeness.check_labor_completeness("HỢP ĐỒNG LAO ĐỘNG", as_of_date="2020-01-06")[0]
    assert "Điều 23" in risk.issue and "10/2012/QH13" in risk.legal_basis
    assert all(c.doc_number == "10/2012/QH13" and c.article == "Điều 23" for c in risk.legal_citations)
    assert all(c[1:] == (23, 1, "2020-01-06") for c in calls)


def test_2012_mandatory_insurance_does_not_invent_unemployment_requirement():
    assessments = completeness.assess_mandatory_fields("Hợp đồng lao động. BHXH, BHYT.", as_of_date="2020-01-06")
    insurance = next(a for a in assessments if a.field.key == "social_insurance")
    assert insurance.status == "co"
    assert insurance.field.law_ref == "Điều 23 khoản 1 điểm i"
    assert "Bảo hiểm thất nghiệp" not in insurance.missing


def test_2019_fixed_rule_numbers_are_not_emitted_for_historical_contract():
    from app.agents.labor_red_flags import check_labor_red_flags

    assert check_labor_red_flags("Hợp đồng lao động. Kỷ luật phạt tiền.", as_of_date="2020-01-06") == []


def test_historical_training_anchor_uses_2012_text_and_dated_lookup(monkeypatch):
    from app.agents import qa_evidence

    law = {"doc_id": "old", "doc_num": "10/2012/QH13", "title": "Bộ luật Lao động 2012", "status_flag": 2,
           "eff_from": "2013-05-01", "eff_to": "2021-01-01"}
    calls = []

    def lookup(doc_id, pattern, limit, **kwargs):
        calls.append((pattern, kwargs["as_of_date"]))
        return [("Điều 62. Chi phí đào tạo nghề\n3. Các khoản chi có chứng từ hợp lệ.", "old.D62.K3")]

    monkeypatch.setattr(qa_evidence, "resolve_labor_code_document", lambda d: law)
    monkeypatch.setattr(qa_evidence, "get_legal_chunks", lambda: SimpleNamespace(find_article_chunks=lookup))
    docs = qa_evidence.augment_legal_evidence([], "Hợp đồng lao động đào tạo", "2020-01-06", articles=(62,))
    assert docs[0].metadata["doc_number"] == "10/2012/QH13"
    assert calls == [(r"\.D62(\.|$)", date(2020, 1, 6))]


def test_judge_context_displays_effectivity_at_signing_not_todays_expired_label(monkeypatch):
    doc = Document(page_content="Điều 62. Chi phí đào tạo nghề.", metadata={
        "path": "old.D62", "doc_number": "10/2012/QH13", "title": "Bộ luật Lao động 2012",
        "status_flag": 2, "eff_flag": "Hết hiệu lực toàn bộ", "eff_from": "2013-05-01", "eff_to": "2021-01-01",
    })
    monkeypatch.setattr(risk_flagger, "_retrieve_legal_raw", lambda *a: ([doc], ""))
    monkeypatch.setattr(risk_flagger, "augment_legal_evidence", lambda docs, *a, **k: docs)
    seen = []
    monkeypatch.setattr(risk_flagger, "format_legal_context", lambda docs, **kw: seen.extend(docs) or "context")
    from app.schemas.contract import Clause

    risk_flagger._retrieve_legal(Clause(clause_number="3", title="Đào tạo", summary="Đào tạo nghề"),
                                 "Đào tạo nghề", "Hợp đồng lao động", "2020-01-06")
    assert "Còn hiệu lực" in seen[0].metadata["eff_flag"]
    assert doc.metadata["eff_flag"] == "Hết hiệu lực toàn bộ"


def test_legacy_law_markdown_keeps_article_bodies_without_crawler_anchors():
    from app.infrastructure.legal_corpus.muc_luc_paths import build_muc_luc_index
    from app.infrastructure.legal_corpus.van_ban_chunker import build_body_chunks

    index = build_muc_luc_index([
        {"id": "a23", "level": "Article", "title": "Điều 23", "children": []},
        {"id": "a24", "level": "Article", "title": "Điều 24", "children": []},
    ])
    text = "Lời mở đầu của văn bản pháp luật được giữ riêng.\n**Điều 23. Nội dung hợp đồng**\n1. Hợp đồng phải có các nội dung.\na) Tên và địa chỉ.\nĐiều 24. Phụ lục\n1. Phụ lục là bộ phận hợp đồng."
    chunks = build_body_chunks(text, index, "old")
    article23 = next(c for c in chunks if c["path"].endswith(".D23"))
    assert "Tên và địa chỉ" in article23["chunk_text"]
    assert "Điều 24" not in article23["chunk_text"]
    assert article23["source_element_id"] is None
    assert "Điều 23" not in chunks[0]["chunk_text"]


def test_historical_article_lookup_uses_date_instead_of_todays_cache(monkeypatch):
    from app.infrastructure.db import legal_repository

    queries = []

    class Cursor:
        def execute(self, query, params):
            queries.append((query, params))

        def fetchall(self):
            return [("Quy định lịch sử", "old.D23.K1.a")]

    @contextmanager
    def db():
        @contextmanager
        def cursor():
            yield Cursor()
        yield SimpleNamespace(cursor=cursor)

    monkeypatch.setattr(legal_repository, "get_db", db)
    repo = legal_repository.PgLegalChunkRepository()
    assert repo.find_article_chunks("old", r"\.D23(\.|$)", 12, as_of_date=date(2020, 1, 6))
    query, params = queries[0]
    assert "d.eff_to > %s" in query and "d.eff_from <= %s" in query
    assert params[2:5] == (date(2020, 1, 6),) * 3


@pytest.mark.parametrize("path,quote,accepted", [
    ("law.D127.K2", "Phạt tiền, cắt lương thay việc xử lý kỷ luật lao động.", True),
    ("law.D127.K1", "Phạt tiền, cắt lương thay việc xử lý kỷ luật lao động.", False),
    ("law.D127.K2", "Quy định không tồn tại trong nguồn pháp luật.", False),
])
def test_citation_quote_must_belong_to_the_selected_provision(path, quote, accepted):
    chunks = [("Điều 127. Hành vi bị cấm\n1. Xâm phạm sức khỏe, danh dự.\n2. Phạt tiền, cắt lương thay việc xử lý kỷ luật lao động.", "law.D127.K1"),
              ("Điều 127. Hành vi bị cấm\n2. Phạt tiền, cắt lương thay việc xử lý kỷ luật lao động.", "law.D127.K2")]
    docs = [Document(page_content=chunks[0][0], metadata={"path": chunks[0][1], "doc_number": "45/2019/QH14",
            "title": "Bộ luật Lao động", "status_flag": 1, "eff_from": "2021-01-01", "evidence_chunks": chunks})]
    result = {"severity": "warning", "evidence_paths": [path], "legal_citations": [
        {"title": "Điều 127 Bộ luật Lao động", "quote": quote, "evidence_path": path},
    ]}
    assert (not risk_flagger._citation_feedback(result, docs, as_of_date="2026-01-15")) is accepted


def test_judge_aligns_unique_exact_quote_to_its_retrieved_provision(monkeypatch):
    quote = "Phạt tiền, cắt lương thay việc xử lý kỷ luật lao động."
    docs = [Document(page_content="Điều 127. Hành vi bị cấm\n1. Xâm phạm sức khỏe, danh dự.\n2. " + quote,
                     metadata={"path": "law.D127.K1", "doc_number": "45/2019/QH14", "title": "Bộ luật Lao động",
                               "status_flag": 1, "evidence_chunks": [("Điều 127. Hành vi bị cấm\n2. " + quote, "law.D127.K2")]})]
    prompts = []

    def chat(prompt, **kwargs):
        prompts.append(prompt)
        path = "law.D127.K1"
        return json.dumps({"severity": "warning", "issue": "Phạt tiền kỷ luật.", "evidence_paths": [path],
                           "legal_citations": [{"title": "Điều 127 Bộ luật Lao động", "evidence_path": path, "quote": quote}]})

    monkeypatch.setattr(risk_flagger, "chat_completion", chat)
    result = risk_flagger._judge("Đánh giá", "fake", "5", legal_docs=docs, as_of_date="2026-01-15")
    assert result["evidence_paths"] == ["law.D127.K2"]
    assert result["legal_citations"][0]["evidence_path"] == "law.D127.K2"
    assert len(prompts) == 1



def test_training_repayment_is_not_automatically_fixed_months_of_salary():
    from app.agents.labor_red_flags import _FLAGS, _hits, revised_clause_problems

    flag = next(f for f in _FLAGS if f.key == "training_cost_flat")
    assert not _hits(flag, "Người lao động bồi thường chi phí đào tạo bằng hai lần chi phí khóa học.")
    assert _hits(flag, "Bồi thường chi phí đào tạo bằng 3 tháng lương.")
    ban = next(f for f in _FLAGS if f.key == "ban_lawsuit")
    assert not _hits(ban, "Công ty thông báo không yêu cầu Tòa án giải quyết tranh chấp này.")
    assert revised_clause_problems("Tranh chấp do Giám đốc quyết định.",
                                   "Hai bên thương lượng. Bên B cam kết không yêu cầu Tòa án giải quyết tranh chấp.", check_facts=False)


def test_strict_citations_keep_both_supporting_provisions_of_one_article():
    from app.agents.legal_citations import ground_citations

    docs = [Document(page_content=f"Điều 62. Chi phí đào tạo\n{k}. Quy định tại khoản {k}.",
                     metadata={"path": f"law.D62.K{k}", "doc_number": "45/2019/QH14",
                               "title": "Bộ luật Lao động", "status_flag": 1}) for k in (1, 3)]
    paths = ["law.D62.K1", "law.D62.K3"]
    citations = ground_citations([], paths, docs, strict=True, as_of_date="2026-01-15")
    assert [c.evidence_path for c in citations] == paths
    assert len(ground_citations([], paths, docs, strict=False, as_of_date="2026-01-15")) == 1
