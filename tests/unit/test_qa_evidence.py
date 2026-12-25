from langchain_core.documents import Document
import pytest

from app.agents import qa_evidence as evidence
from app.agents.qa_agent import _verified_contract_citations
from app.infrastructure.retrieval.query_rewrite import ground_qa_retrieval_query


@pytest.fixture(autouse=True)
def isolate_document_lookup(monkeypatch):
    monkeypatch.setattr(evidence, "get_legal_docs", lambda: None)


def test_topic_index_selects_same_evidence_for_prohibition_and_compliance():
    assert evidence.topic_articles("Điều 1. Thời hạn và công việc hợp đồng") == (20,)
    assert evidence.topic_articles("Thời hạn trả lương") == (97, 95, 94)
    for body in ("Công ty giữ bản gốc CCCD", "Công ty không giữ bản gốc CCCD"):
        assert evidence.topic_articles(body) == (17,)
    assert evidence.topic_articles("Điều 7. Kỷ luật\nĐi muộn trừ 200.000 đồng") == (127, 124, 102, 122, 129, 125)
    assert evidence.topic_articles("Điều 8. Đào tạo\nNộp chứng chỉ và hoàn phí đào tạo") == (62, 40)
    assert evidence.topic_articles("Điều 40. Tranh chấp\nGiải quyết trong 30 ngày") == (190, 187, 188)
    assert evidence.topic_articles("Điều 2. Thử việc") == (24, 25, 26, 27)
    assert evidence.topic_articles("Giá thuê căn hộ") == ()


def test_topic_index_uses_every_heading_topic_and_ignores_incidental_body_words():
    # Heading with two issues gets both; body words ("kết hôn", "khấu trừ") no longer override the heading.
    assert evidence.topic_articles("Điều 4. Thời giờ làm việc và làm thêm giờ") == (105, 111, 98, 107, 108)
    assert evidence.topic_articles("Điều 7. Ngày nghỉ\nNghỉ kết hôn 03 ngày") == (113, 111, 115)
    assert evidence.topic_articles("Điều 7. Kỳ hạn trả lương\nKhấu trừ thuế TNCN") == (97, 95, 94)
    assert evidence.topic_articles("Điều 14. Chấm dứt hợp đồng")[0] == 35


@pytest.mark.parametrize("text", [
    "Thời hạn hợp đồng", "Giữ bản chính văn bằng", "Kỷ luật trừ lương",
    "Đào tạo và hoàn trả học phí", "Thời giờ làm việc", "Làm thêm giờ",
    "Bảo hiểm xã hội", "Nghỉ việc riêng", "Bảo vệ thai sản", "Tranh chấp",
    "Chấm dứt hợp đồng", "Kỳ hạn trả lương", "Mức lương tối thiểu",
    "Nội dung bắt buộc", "Thử việc", "Bảo mật", "Sửa đổi hợp đồng", "Nghỉ phép",
])
def test_all_topic_patterns_tolerate_ocr_diacritics_without_changing_text(text):
    import unicodedata

    plain = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    variants = [plain.replace("đ", "d").replace("Đ", "D"), plain.replace("d", "đ").replace("D", "Đ")]
    expected = evidence.topic_articles(text, all_topics=True)
    assert expected
    for variant in variants:
        assert evidence.topic_articles(variant, all_topics=True) == expected
        assert evidence.topic_articles(variant) == evidence.topic_articles(text)


def test_ocr_mixed_clause_keeps_termination_alongside_pay_and_private_leave_scope():
    text = ("Điều 9. Quyền và nghĩa vụ\n"
            "Công ty có quyền đơn phương chấm đứt hợp đồng.\n"
            "Chỉ trả lương 5.300.000 đồng, 70%. Không làm thêm giờ.\n"
            "Nghĩ việc riêng theo thỏa thuận.")
    articles = evidence.topic_articles(text, all_topics=True)
    assert {35, 48, 40, 94, 97, 95, 98, 107, 115, 113} <= set(articles)
    assert 35 not in evidence.topic_articles("Nghĩ việc riêng theo thỏa thuận.")
    assert "chấm đứt" in text and "5.300.000 đồng, 70%" in text


def test_retrieval_matching_preserves_regex_escapes_and_does_not_guess_numbers():
    assert evidence.retrieval_matches(r"\D+\s+\d+", "Lương 5300000")
    assert not evidence.retrieval_matches(r"\D+", "5300000")
    assert not evidence.retrieval_matches(r"70%", "703")
    assert not evidence.retrieval_matches(r"35", "36")
    assert evidence.topic_articles("Giá thuê căn hộ") == ()


@pytest.mark.parametrize('wording', ['dùng phép', 'trừ phép', 'sử dụng phép'])
def test_bare_leave_question_includes_annual_leave_instead_of_only_maternity(wording):
    question = f'tôi không thấy quy định về việc nghỉ chăm vợ bầu thì có cần {wording} không'
    assert evidence.topic_articles(question)[:2] == (115, 113)


def test_pregnancy_overtime_retrieves_special_protection_before_general_rules():
    for text in ['Không yêu cầu người mang thai làm thêm giờ.',
                 'Người mang thai phải làm thêm giờ nếu đã đồng ý.']:
        articles = evidence.topic_articles('Thỏa thuận\n' + text)
        assert 137 in articles and 107 in articles
        assert articles.index(137) < articles.index(107)
    assert 137 not in evidence.topic_articles('Ngày nghỉ\nNghỉ kết hôn theo quy định.')


def test_ending_probation_retrieves_the_right_to_cancel_beside_the_termination_grounds():
    # Without Điều 27 the judge measured a lawful probation exit against Điều 36 alone.
    text = ('Điều 4. Tạm hoãn, chấm dứt hợp đồng\nTrong thời gian thử việc, nếu bên B không đáp ứng được yêu cầu '
            'thì bên A có quyền chấm dứt hợp đồng lao động trước thời hạn.')
    assert {27, 35} <= set(evidence.topic_articles(text, all_topics=True))
    # Chat keeps the first five articles: the wage articles must stay ahead of Điều 27.
    assert evidence.topic_articles('Thử việc thì trả lương khi nào?') == (24, 25, 26, 97, 95, 94, 27)
    assert 27 not in evidence.topic_articles('Điều 4. Chấm dứt hợp đồng\nBên A báo trước 30 ngày.', all_topics=True)


def test_article_merge_removes_next_article_and_duplicate_overlap():
    rows = [
        ("Điều 17. Giấy tờ\n2. Bảo đảm bằng tiền.\n## Điều 18. Ký hợp đồng", "x.D17.K2"),
        ("Điều 17. Giấy tờ\n1. Giữ bản chính.\n2. Bảo đảm bằng tiền.", "x.D17.K1"),
    ]
    result = evidence._article_text(rows)
    assert result == "Điều 17. Giấy tờ\n1. Giữ bản chính.\n2. Bảo đảm bằng tiền."
    assert "Điều 18" not in result


@pytest.mark.parametrize('role', ['seed', 'labor_scope', 'related'])
def test_qa_completes_partial_sources_with_all_clauses_and_paths(monkeypatch, role):
    rows = [
        ('Điều 115. Nghỉ việc riêng\n1. Hưởng nguyên lương.\nc) Cha, mẹ, vợ, chồng, con chết: nghỉ 03 ngày;', 'law.C7.D115.K1.c'),
        ('Điều 115. Nghỉ việc riêng\n2. Anh chị em ruột chết: nghỉ không hưởng lương 01 ngày.', 'law.C7.D115.K2'),
        ('Điều 115. Nghỉ việc riêng\n3. Thỏa thuận nghỉ không lương.\n## Điều 116. Công việc đặc biệt', 'law.C7.D115.K3'),
    ]
    calls = []

    class Repo:
        def find_article_chunks(self, doc_id, pattern, limit):
            calls.append((doc_id, pattern))
            return rows

    monkeypatch.setattr(evidence, 'get_legal_chunks', lambda: Repo())
    docs = [Document(page_content=rows[1][0], metadata={
        'doc_id': 'law', 'path': 'law.C7.D115.K2', 'role': role, 'doc_number': '45/2019/QH14'}),
        Document(page_content=rows[2][0], metadata={'doc_id': 'law', 'path': 'law.C7.D115.K3'})]
    result = evidence.complete_legal_articles(docs)
    assert len(result) == 1 and result[0].metadata['role'] == role
    assert '03 ngày' in result[0].page_content and '01 ngày' in result[0].page_content
    assert 'Điều 116' not in result[0].page_content
    assert result[0].metadata['evidence_paths'] == [path for _, path in rows]
    assert calls == [('law', r'\.D115(\.|$)')]


def test_qa_reuses_hydrated_source_and_does_not_guess_from_title(monkeypatch):
    monkeypatch.setattr(evidence, 'get_legal_chunks', lambda: pytest.fail('must reuse exact source chunks'))
    doc = Document(page_content='partial', metadata={'doc_id': 'law', 'path': 'law.D115.K2',
        'evidence_chunks': [('Điều 115. Nghỉ việc riêng\n1. Quyền nghỉ.', 'law.D115.K1')]})
    result = evidence.complete_legal_articles([doc])
    assert '1. Quyền nghỉ.' in result[0].page_content
    unknown = Document(page_content='Điều 115. Unverified title', metadata={})
    assert evidence.complete_legal_articles([unknown]) == [unknown]


def test_exact_statute_evidence_uses_repository_and_actual_paths(monkeypatch):
    lookups = []
    law = {"doc_id": "law", "doc_num": "45/2019/QH14", "status_flag": 1, "eff_from": "2021-01-01"}

    class Repo:
        def find_article_chunks(self, doc_id, regex, limit):
            lookups.append((doc_id, regex, limit))
            return [("Điều 17. Hành vi bị cấm\n1. Giữ bản chính.", "law.C3.D17.K1")]

    monkeypatch.setattr(evidence, "resolve_labor_code_document", lambda date: law)
    monkeypatch.setattr(evidence, "get_legal_chunks", lambda: Repo())
    wrong = Document(page_content="Điều 137. Thai sản", metadata={"path": "law.D137.K3"})
    result = evidence.augment_legal_evidence([wrong], "Giữ bản gốc CCCD của NLĐ", "2026-11-18")
    assert result[0].metadata["path"] == "law.C3.D17.K1"
    assert result[0].metadata["role"] == "topic_anchor"
    assert result[0].metadata["evidence_paths"] == ["law.C3.D17.K1"]
    assert result[0].metadata["evidence_chunks"] == [("Điều 17. Hành vi bị cấm\n1. Giữ bản chính.", "law.C3.D17.K1")]
    assert lookups == [("law", r"\.D17(\.|$)", 64)]


def test_earlier_code_and_unavailable_evidence_retain_normal_retrieval(monkeypatch):
    original = [Document(page_content="Luật được truy xuất", metadata={})]
    monkeypatch.setattr(evidence, "resolve_labor_code_document", lambda date: {"doc_num": "10/2012/QH13"})
    assert evidence.augment_legal_evidence(original, "Giấy tờ của NLĐ", "2018-01-01") is original
    monkeypatch.setattr(evidence, "resolve_labor_code_document", lambda date: None)
    assert evidence.augment_legal_evidence(original, "Giấy tờ của NLĐ", None) is original


def test_clause_review_keeps_other_instruments_and_all_requested_articles(monkeypatch):
    law = {"doc_id": "law", "doc_num": "45/2019/QH14", "status_flag": 1}
    class Repo:
        def find_article_chunks(self, doc_id, regex, limit):
            import re
            article = re.search(r"D(\d+)", regex)[1]
            return [(f"Điều {article}. Quy định.", f"law.D{article}")]
    monkeypatch.setattr(evidence, "resolve_labor_code_document", lambda date: law)
    monkeypatch.setattr(evidence, "get_legal_chunks", lambda: Repo())
    monkeypatch.setattr(evidence, "get_legal_docs", lambda: None)
    privacy = Document(page_content="Quy định dữ liệu", metadata={"doc_number": "91/2025/QH15", "path": "privacy.D25"})
    result = evidence.augment_legal_evidence(
        [privacy], "HĐLĐ", "2026-11-16", articles=(33, 22, 34, 35, 36, 48),
        limit=None, preserve_retrieved=True,
    )
    assert len(result) == 7 and result[-1] is privacy
    assert [d.metadata["article"] for d in result[:-1]] == [33, 22, 34, 35, 36, 48]


def test_nonlabor_insurance_question_does_not_inject_labor_code(monkeypatch):
    monkeypatch.setattr(evidence, "resolve_labor_code_document", lambda date: (_ for _ in ()).throw(AssertionError("must not resolve labor code")))
    docs = [Document(page_content="Bảo hiểm ô tô", metadata={})]
    assert evidence.augment_legal_evidence(docs, "Bảo hiểm ô tô có bồi thường không?", None) is docs


@pytest.mark.parametrize('article', [73, 214])
def test_existing_base_article_is_updated_even_without_labor_topic_anchors(monkeypatch, article):
    from types import SimpleNamespace
    from datetime import date

    base = {'doc_id': 'base', 'doc_num': '45/2019/QH14', 'status_flag': 1}
    row = ('consolidated', 'SYNTHETIC/VBHN', 'Văn bản hợp nhất Bộ luật Lao động',
           'Văn bản hợp nhất', 1, None, '2026-01-01', None, '2026-01-01', None)
    lookups = []

    class Chunks:
        def find_article_chunks(self, doc_id, pattern, limit, **kwargs):
            lookups.append((doc_id, pattern, kwargs))
            return [(f'Điều {article}. Nội dung cập nhật.\n1. Quyền có điều kiện.\n2. Ngoại lệ.',
                     f'consolidated.D{article}.K1')]

    monkeypatch.setattr(evidence, 'resolve_labor_code_document', lambda date: base)
    monkeypatch.setattr(evidence, 'get_legal_docs', lambda: SimpleNamespace(find_rows_by_title=lambda *a, **k: [row]))
    monkeypatch.setattr(evidence, 'get_legal_chunks', lambda: Chunks())
    old = Document(page_content=f'Điều {article}. Nội dung cũ.', metadata={
        'doc_number': '45/2019/QH14', 'path': f'base.D{article}.K1', 'article': article})
    insurance = Document(page_content='Quy định hưởng bảo hiểm.', metadata={'doc_number': 'INSURANCE'})
    result = evidence.augment_legal_evidence(
        [insurance, old], 'Điều kiện hưởng bảo hiểm xã hội?', '2026-08-01', articles=(), preserve_retrieved=True)
    assert len(result) == 2 and result[-1] is insurance
    assert result[0].metadata['doc_number'] == 'SYNTHETIC/VBHN'
    assert 'Nội dung cập nhật' in result[0].page_content and 'Ngoại lệ' in result[0].page_content
    assert lookups == [('consolidated', rf'\.D{article}(\.|$)', {'as_of_date': date(2026, 8, 1)})]
    assert old.page_content == f'Điều {article}. Nội dung cũ.'


def test_ip_ownership_retrieves_exact_provisions_and_retains_amendments(monkeypatch):
    from types import SimpleNamespace
    row = ("ip", "50/2005/QH11", "Luật Sở hữu trí tuệ", "Luật", 4, "Hết hiệu lực một phần",
           "2006-07-01", None, "2005-11-29", "https://example.org/ip")
    monkeypatch.setattr(evidence, "get_legal_docs", lambda: SimpleNamespace(find_rows_by_title=lambda *a: [row]))
    calls = []
    def chunks(doc_id, regex, limit):
        import re
        number = re.search(r"D(\d+)", regex)[1]
        calls.append(number)
        return [(f"Điều {number}. Quyền tác giả", f"ip.D{number}")]
    monkeypatch.setattr(evidence, "get_legal_chunks", lambda: SimpleNamespace(find_article_chunks=chunks))
    amendment = Document(page_content="Sửa đổi Luật Sở hữu trí tuệ", metadata={"doc_number": "131/2025/QH15"})
    result = evidence.augment_ip_evidence([amendment], "2026-11-16")
    assert calls == ["19", "20", "39"]
    assert result[-1] is amendment
    assert [d.metadata["article"] for d in result[:-1]] == [19, 20, 39]


def test_ip_article_index_never_applies_to_a_different_statute(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(evidence, "get_legal_docs", lambda: SimpleNamespace(
        find_rows_by_title=lambda *a: [("successor", "1/2030/QH16")]))
    docs = [Document(page_content="Nguồn luật khác", metadata={})]
    assert evidence.augment_ip_evidence(docs, "2031-01-01") is docs


def test_renumbering_does_not_change_statute_search_query():
    original = ground_qa_retrieval_query("Điều 4 của hợp đồng có đúng luật không?", [], ["Điều 4. Bảo hiểm\n4.1. Công ty không đóng BHXH."])
    renumbered = ground_qa_retrieval_query("Điều 34 của hợp đồng có đúng luật không?", [], ["Điều 34. Bảo hiểm\n34.1. Công ty không đóng BHXH."])
    assert original == renumbered
    mixed = ground_qa_retrieval_query("Điều 4 hợp đồng và Điều 4 của BLLĐ khác nhau thế nào?", [], ["Điều 4. Bảo hiểm"])
    assert "Điều 4" in mixed


def test_contract_source_types_are_normalized_without_adding_uncited_sources():
    assert _verified_contract_citations([4, "4", "34", "127", None, {}], {"4", "34"}) == ["4", "34"]
    assert _verified_contract_citations([], {"4"}) == []
    assert _verified_contract_citations("4", {"4"}) == []
