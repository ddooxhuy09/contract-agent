import asyncio

import pytest
from langchain_core.documents import Document

from app.agents import qa_agent as qa


@pytest.mark.parametrize('intro', ['theo quy định tại', 'trừ trường hợp quy định tại', 'theo'])
def test_cross_reference_requires_coordinates_in_its_own_full_source(intro):
    reference = f'{intro} khoản 2 Điều 91'
    evidence = [{'article': 7, 'path': 'law.D7', 'quote': 'Only a shortened preview.',
                 'deep_link': 'https://example.test/source'}]
    context = f'[L1] Điều 7. Thực hiện {reference}.'
    issues, verified = [], []
    linked = qa._linked_legal_citations(f'Áp dụng {reference} [L1].', evidence, ['L1'], verified, issues,
                                      legal_context=context)
    assert not issues and verified == evidence
    assert 'https://example.test/source' in linked
    for wrong in [f'Điều 91 cho phép thực hiện [L1].', f'Áp dụng {intro} khoản 2 Điều 92 [L1].']:
        issues = []
        qa._linked_legal_citations(wrong, evidence, ['L1'], issues=issues, legal_context=context)
        assert issues


def test_multiple_literal_exceptions_do_not_become_article_mismatches():
    text = ('Không phải báo trước khi không được bố trí đúng công việc, trừ trường hợp quy định tại Điều 29; '
            'không được trả lương đúng hạn, trừ trường hợp quy định tại khoản 4 Điều 97; '
            'đủ tuổi theo quy định tại Điều 169.')
    evidence = [{'article': 35, 'path': 'law.D35', 'quote': 'Preview.', 'deep_link': 'https://example.test'}]
    issues = []
    qa._linked_legal_citations(text + ' [L1]', evidence, ['L1'], issues=issues,
                              legal_context='[L1] Điều 35. ' + text)
    assert not issues


def test_cross_reference_cannot_borrow_text_from_another_source():
    evidence = [{'article': 7, 'quote': 'Quy định riêng.'}, {'article': 8, 'quote': 'Theo quy định tại Điều 91.'}]
    issues = []
    qa._linked_legal_citations('Theo quy định tại Điều 91 [L1].', evidence, ['L1'], issues=issues,
                              legal_context='[L1] Điều 7. Quy định riêng.\n[L2] Điều 8. Theo quy định tại Điều 91.')
    assert issues


def test_background_facts_follow_heading_not_clause_number_and_survive_planner(monkeypatch):
    main = 'Điều 4. Chấm dứt hợp đồng\nKhông được nghỉ trước hạn.'
    background = 'Điều 17. Công việc và thời hạn hợp đồng\nHợp đồng xác định thời hạn 18 tháng.'

    class Repo:
        def get_text_by_clause(self, contract_id, number):
            assert contract_id == 'owned' and number == '4'
            return main

        def list_clauses(self, contract_id):
            assert contract_id == 'owned'
            return [('4', main), ('1', 'Điều 1. Bảo mật\nThông tin bí mật.'), ('17', background)]

    monkeypatch.setattr(qa, 'get_contract_chunks', lambda: Repo())
    monkeypatch.setattr(qa, 'retrieve_contract', lambda *args: [Document(page_content=main, metadata={'clause_number': '4'})])
    monkeypatch.setattr(qa, '_general_legal_query', lambda *args: {'relevant_contract_clauses': ['4']})
    monkeypatch.setattr(qa, 'retrieve_legal', lambda *args, **kw: [])
    monkeypatch.setattr(qa, 'augment_legal_evidence', lambda docs, *args, **kw: docs)
    monkeypatch.setattr(qa, 'augment_insurance_evidence', lambda docs, *args: docs)
    monkeypatch.setattr(qa, 'matching_law_blurbs', lambda *args: [])
    state = qa._qa_input('Điều 4 có loại trừ quyền nghỉ việc không?', 'owned', 'selected')
    result = asyncio.run(qa._retrieve_sources(state))
    assert result['_valid_clause_numbers'] == ['4', '17']
    assert main in result['_contract_context'] and background in result['_contract_context']
    assert 'Thông tin bí mật' not in result['_contract_context']


@pytest.mark.parametrize('question, expected', [
    ('Điều khoản này có loại trừ được quyền nghỉ việc theo luật không?', True),
    ('Có thể thỏa thuận trái pháp luật trong hợp đồng không?', True),
    ('Nghỉ việc phải báo trước bao nhiêu ngày?', False),
])
def test_contract_rights_limits_retrieve_agreement_principles_only_when_asked(question, expected):
    from app.agents.qa_evidence import topic_articles
    assert (15 in topic_articles(question)) is expected


@pytest.mark.parametrize('answer, invalid', [
    ('Theo Điều 71, nếu không có ngoại lệ thì không được thực hiện [L1][L2].', False),
    ('Theo Điều 72, không được thực hiện [L1][L2].', True),
    ('Điều 71 quy định điều này [L2].', True),
    ('Điều 71 quy định điều này [L1]. Điều 71 quy định điều khác [L2].', True),
    ('Điều 71 quy định điều này [L1][L99].', True),
])
def test_grouped_sources_support_a_shared_claim_without_borrowing_elsewhere(answer, invalid):
    sources = [{'article': 71, 'quote': 'Ngoại lệ của quy tắc.'},
               {'article': 91, 'quote': 'Không được thực hiện trong tình huống này.'}]
    issues = []
    qa._linked_legal_citations(answer, sources, issues=issues)
    assert bool(issues) is invalid


def test_grouped_citations_never_replace_semantic_verification(monkeypatch):
    import json
    state = qa._qa_input('Quy tắc này áp dụng thế nào?', 'grouped-proof', 'selected')
    state.update(_has_context=True, _general_question=True,
                 _legal_context='[L1] Điều 71. Chỉ được làm khi đủ điều kiện.\n[L2] Điều 91. Có ngoại lệ.',
                 _legal_evidence=[{'article': 71, 'quote': 'Chỉ được làm khi đủ điều kiện.',
                                   'deep_link': 'https://example.test/one'},
                                  {'article': 91, 'quote': 'Có ngoại lệ.', 'deep_link': 'https://example.test/two'}])
    checks = []

    async def generate(*args):
        return json.dumps({'answer': 'Điều 71 cho phép làm vô điều kiện [L1][L2].',
                           'needs_clarification': False, 'cited_legal_sources': ['L1', 'L2'], 'proposals': []})

    async def verify(draft, checker_state, *args):
        checks.append(draft)
        return 'Kết luận bỏ mất điều kiện bắt buộc của nguồn.'

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', generate)
    monkeypatch.setattr(qa, '_grounding_feedback', verify)
    result = asyncio.run(qa._generate_node(state))
    assert checks and result['_parse_ok'] is False and 'messages' not in result


@pytest.mark.parametrize('wording, invalid', [
    ('Phải hoàn trả chi phí đào tạo quy định tại Điều 62 [L1].', False),
    ('Phải hoàn trả chi phí đào tạo theo Điều 62 [L1].', False),
    ('Phải hoàn trả chi phí đào tạo theo khoản 3 Điều 62 [L1].', True),
    ('Phải hoàn trả chi phí đào tạo quy định tại Điều 63 [L1].', True),
    ('Điều 62 quy định quyền này [L1].', True),
])
def test_cross_reference_binds_coordinates_not_literal_introductory_words(wording, invalid):
    sources = [{'article': 40, 'quote': 'Phải hoàn trả chi phí đào tạo theo quy định tại Điều 62.'}]
    issues = []
    qa._linked_legal_citations(wording, sources, issues=issues)
    assert bool(issues) is invalid


@pytest.mark.parametrize('condition', ['Nếu', 'Khi', 'Ngay cả khi', 'Dù', 'Mặc dù'])
@pytest.mark.parametrize('consequence, invalid', [
    ('phải hoàn trả chi phí đào tạo theo Điều 62', False),
    ('Điều 63 quy định phải hoàn trả chi phí đào tạo', True),
    ('phải hoàn trả chi phí đào tạo theo khoản 3 Điều 62', True),
])
def test_conditional_premise_does_not_bind_the_consequence_citation(condition, consequence, invalid):
    sources = [{'article': 40, 'quote': 'Hoàn trả chi phí đào tạo quy định tại Điều 62.'}]
    issues = []
    qa._linked_legal_citations(
        f'{condition} không thuộc khoản 2 Điều 35 thì {consequence} [L1].', sources, issues=issues)
    assert bool(issues) is invalid


def test_conditional_citation_still_requires_semantic_verification(monkeypatch):
    import json
    state = qa._qa_input('Nghĩa vụ trong trường hợp này?', 'conditional-proof', 'selected')
    state.update(_has_context=True, _general_question=True,
                 _legal_context='[L1] Điều 40. Hoàn trả chi phí đào tạo quy định tại Điều 62.',
                 _legal_evidence=[{'article': 40, 'quote': 'Hoàn trả chi phí đào tạo quy định tại Điều 62.'}])
    checked = []

    async def generate(*args):
        return json.dumps({'answer': 'Nếu Điều 999 cho phép thì hoàn trả theo Điều 62 [L1].',
                           'needs_clarification': False, 'cited_legal_sources': ['L1'], 'proposals': []})

    async def verify(draft, *args):
        checked.append(draft)
        return 'Tiền đề không có căn cứ.'

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', generate)
    monkeypatch.setattr(qa, '_grounding_feedback', verify)
    result = asyncio.run(qa._generate_node(state))
    assert checked and result['_parse_ok'] is False and 'messages' not in result
