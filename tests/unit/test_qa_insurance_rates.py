import asyncio
import re
from datetime import date

import pytest
from langchain_core.documents import Document
from langchain_core.messages import HumanMessage

from app.agents import qa_agent as qa
from app.agents import qa_evidence as evidence


@pytest.fixture
def corpus(monkeypatch):
    records = {
        '19/VBHN-VPQH': ('social', '19/VBHN-VPQH', 'Luật Bảo hiểm xã hội', 'Văn bản hợp nhất',
                          1, 'Còn hiệu lực', date(2026, 7, 1), None, date(2026, 2, 12), 'https://example.org/social'),
        '188/2025/NĐ-CP': ('health', '188/2025/NĐ-CP', 'Bảo hiểm y tế', 'Nghị định',
                            1, 'Còn hiệu lực', date(2025, 8, 15), None, date(2025, 7, 1), 'https://example.org/health'),
        '374/2025/NĐ-CP': ('unemployment', '374/2025/NĐ-CP', 'bảo hiểm thất nghiệp', 'Nghị định',
                            1, 'Còn hiệu lực', date(2026, 1, 1), None, date(2025, 12, 31), 'https://example.org/unemployment'),
        '58/2020/NĐ-CP': ('accident', '58/2020/NĐ-CP', 'tai nạn lao động', 'Nghị định',
                           4, 'Hết hiệu lực một phần', date(2020, 7, 15), None, date(2020, 5, 27), 'https://example.org/accident'),
    }
    lookups = []

    class Documents:
        def find_row_by_doc_num(self, numbers, **identity):
            lookups.append((numbers, identity))
            return records.get(numbers[0])

    class Chunks:
        def find_article_chunks(self, doc_id, regex, limit, *, as_of_date=None):
            assert as_of_date == date(2026, 12, 8)
            number = re.search(r'D(\d+)', regex)[1]
            return [(f'Điều {number}. Nguồn thử nghiệm {doc_id}.', f'{doc_id}.D{number}.K1')]

    monkeypatch.setattr(evidence, 'get_legal_docs', Documents)
    monkeypatch.setattr(evidence, 'get_legal_chunks', Chunks)
    return records, lookups


def test_rates_include_contribution_bases_and_keep_other_question_sources(corpus):
    old = Document(page_content='Nguồn khác cũng được hỏi.', metadata={'doc_number': 'OTHER', 'article': 7})
    docs = evidence.augment_insurance_evidence([old], 'công ty đóng bảo hiểm bao nhiêu phần trăm?', '2026-12-08')
    keys = {(d.metadata['doc_number'], d.metadata['article']) for d in docs}
    assert {('19/VBHN-VPQH', a) for a in (2, 31, 33, 34)} <= keys
    assert {('188/2025/NĐ-CP', 6), ('374/2025/NĐ-CP', 4),
            ('374/2025/NĐ-CP', 7), ('58/2020/NĐ-CP', 4), ('58/2020/NĐ-CP', 5)} <= keys
    assert old in docs
    assert all(d.metadata['evidence_chunks'] for d in docs if d is not old)
    assert all(identity.get('issue_date') and identity.get('name_hint') and identity.get('doc_type')
               for _, identity in corpus[1])


@pytest.mark.parametrize('employment_source', [False, True])
def test_insurance_drafting_loads_details_only_with_employment_evidence(corpus, employment_source):
    original = [Document(page_content='Nghĩa vụ tham gia bảo hiểm.', metadata={
        'doc_number': '45/2019/QH14' if employment_source else 'commercial-insurance',
        'article': 168 if employment_source else 7,
    })]
    docs = evidence.augment_insurance_evidence(original, 'tôi muốn sửa chế độ bảo hiểm cụ thể hơn nữa', '2026-12-08')
    if employment_source:
        assert {'19/VBHN-VPQH', '188/2025/NĐ-CP', '374/2025/NĐ-CP'} <= {d.metadata['doc_number'] for d in docs}
        assert original[0] in docs
    else:
        assert docs is original and not corpus[1]


@pytest.mark.parametrize('asks_cap', [False, True])
def test_actual_rate_questions_prefer_implementing_rules_without_losing_requested_caps(corpus, asks_cap):
    caps = [Document(page_content='Mức trần.', metadata={'doc_number': number, 'article': article})
            for number, article in [('25/2008/QH12', 13), ('74/2025/QH15', 33)]]
    focus = 'Mức đóng bảo hiểm tối đa?' if asks_cap else 'Công ty đóng bảo hiểm bao nhiêu phần trăm?'
    result = evidence.augment_insurance_evidence(caps, focus, '2026-12-08')
    assert all((doc in result) is asks_cap for doc in caps)


@pytest.mark.parametrize('invalid', ['future', 'expired', 'wrong_year'])
def test_rates_reject_unusable_or_colliding_instruments(corpus, invalid):
    records, _ = corpus
    row = list(records['19/VBHN-VPQH'])
    if invalid == 'future':
        row[6] = date(2027, 1, 1)
    elif invalid == 'expired':
        row[4], row[7] = 2, date(2026, 1, 1)
    else:
        row[8] = date(2025, 2, 12)
    records['19/VBHN-VPQH'] = tuple(row)
    docs = evidence.augment_insurance_evidence([], 'Mức đóng BHXH?', '2026-12-08')
    assert all(d.metadata['doc_number'] != '19/VBHN-VPQH' for d in docs)


@pytest.mark.parametrize('question', ['Mức đóng bảo hiểm nhân thọ?', 'Bảo hiểm xe đóng bao nhiêu?', 'Ngày nghỉ lễ có được trả lương không?'])
def test_unrelated_questions_do_not_load_mandatory_contribution_rules(corpus, question):
    original = [Document(page_content='Nguồn cũ')]
    assert evidence.augment_insurance_evidence(original, question, '2026-12-08') is original
    assert not corpus[1]


@pytest.mark.parametrize('question', [
    'Đã đóng BHXH nhiều năm, bị bệnh thì được nghỉ bao lâu?',
    'Đóng BHYT đều nhưng cấp cứu có cần xuất trình thẻ ngay không?',
    'Mức hưởng BHXH khi con ốm tính thế nào?',
])
def test_benefit_questions_do_not_load_contribution_anchors(corpus, question):
    original = [Document(page_content='Quyền hưởng từ nguồn truy hồi')]
    assert evidence.augment_insurance_evidence(original, question, '2026-12-08') is original
    assert not corpus[1]


def test_specific_insurance_rate_keeps_other_regimes_out(corpus):
    docs = evidence.augment_insurance_evidence([], 'Mức đóng BHYT của doanh nghiệp?', '2026-12-08')
    assert {d.metadata['doc_number'] for d in docs} == {'188/2025/NĐ-CP'}


@pytest.mark.parametrize('followup', [False, True])
def test_retrieve_keeps_rate_sources_for_original_and_short_followup(monkeypatch, corpus, followup):
    request = 'đóng bao nhiêu phần trăm?' if followup else 'công ty phải đóng bảo hiểm bao nhiêu'
    state = qa._qa_input(request, 'c', 'standard', as_of_date='2026-12-08')
    if followup:
        state['messages'].insert(0, HumanMessage(content='công ty phải đóng bảo hiểm bao nhiêu'))
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *a: [])
    monkeypatch.setattr(qa, 'retrieve_legal', lambda *a, **k: [Document(
        page_content='Điều 168. Nghĩa vụ tham gia bảo hiểm.',
        metadata={'doc_number': '45/2019/QH14', 'article': 168},
    )])
    monkeypatch.setattr(qa, 'augment_legal_evidence', lambda docs, *a, **k: docs)
    monkeypatch.setattr(qa, 'augment_insurance_evidence', evidence.augment_insurance_evidence)

    async def no_memory(*args):
        return ''

    monkeypatch.setattr(qa, 'load_qa_memory', no_memory)
    result = asyncio.run(qa._retrieve_node(state))
    assert {'19/VBHN-VPQH', '188/2025/NĐ-CP', '374/2025/NĐ-CP', '58/2020/NĐ-CP'} <= {
        source['doc_number'] for source in result['_legal_evidence']}
    assert 'Căn cứ' not in result['_contract_context']
    assert result['_legal_provisions']


@pytest.mark.parametrize('unusable', [None, 'future', 'collision', 'missing'])
def test_parallel_health_contracts_load_dated_participation_rule(corpus, unusable):
    records, lookups = corpus
    row = ['health-consolidation', '40/VBHN-VPQH', 'Văn bản hợp nhất Luật Bảo hiểm y tế',
           'Văn bản hợp nhất', 1, 'Còn hiệu lực', date(2026, 7, 1), None,
           date(2026, 3, 16), 'https://example.org/health-consolidation']
    if unusable == 'future':
        row[6] = date(2027, 1, 1)
    elif unusable == 'collision':
        row[8] = date(2025, 3, 16)
    if unusable != 'missing':
        records['40/VBHN-VPQH'] = tuple(row)
    other = Document(page_content='Nguồn khác', metadata={'doc_number': 'OTHER', 'article': 19})
    result = evidence.augment_insurance_evidence([other],
        'Tôi ký nhiều hợp đồng với các bên khác nhau, tham gia BHYT theo hợp đồng nào?', '2026-12-08')
    assert other in result
    assert any(d.metadata.get('doc_number') == '40/VBHN-VPQH' and d.metadata['article'] == 13
               for d in result) is (unusable is None)
    assert all(d.metadata.get('doc_number') != '188/2025/NĐ-CP' for d in result)


def test_other_insurance_contract_question_does_not_select_health_rule(corpus):
    evidence.augment_insurance_evidence([], 'Có hai hợp đồng bảo hiểm nhân thọ thì xử lý thế nào?', '2026-12-08')
    assert not corpus[1]
