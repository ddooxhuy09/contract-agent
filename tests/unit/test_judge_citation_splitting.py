import copy

import pytest
from langchain_core.documents import Document

from app.agents import risk_flagger as rf


@pytest.fixture
def source_points():
    prefix = '1. Người lao động được hưởng các quyền sau:'
    points = ['a) Được trả lương đầy đủ;', 'b) Được nghỉ ngơi theo quy định;', 'c) Được bảo đảm an toàn lao động.']
    docs = [Document(page_content=f'Điều 10. Quyền của người lao động\n{prefix}\n{text}',
                     metadata={'path': f'law.D10.K1.{letter}', 'doc_number': '45/2019/QH14', 'status_flag': 1})
            for letter, text in zip('abc', points)]
    citation = {'title': 'Điều 10 khoản 1 Bộ luật Lao động', 'quote': '\n'.join([prefix, *points]),
                'evidence_path': 'law.D10.K1.a'}
    return docs, {'severity': 'critical', 'loai': 'vi_pham', 'legal_citations': [citation],
                  'evidence_paths': ['law.D10.K1.a']}


def test_exact_combined_quote_retains_every_point_with_its_own_source_path(source_points):
    docs, result = source_points
    rf._canonical_evidence_paths(result, docs)
    assert result['evidence_paths'] == [doc.metadata['path'] for doc in docs]
    assert len(result['legal_citations']) == 3
    for citation, doc in zip(result['legal_citations'], docs):
        assert citation['evidence_path'] == doc.metadata['path']
        assert citation['quote'] == doc.page_content.split('\n', 1)[1]
    assert not rf._citation_feedback(result, docs)


@pytest.mark.parametrize('change', ['invented_word', 'missing_point', 'specific_point_title', 'specific_point_title_ascii', 'different_clause', 'ambiguous'])
def test_unproven_or_conflicting_combined_quotes_remain_rejected(source_points, change):
    docs, result = source_points
    citation = result['legal_citations'][0]
    if change == 'invented_word':
        citation['quote'] = citation['quote'].replace('đầy đủ', 'cao gấp đôi')
    elif change == 'missing_point':
        docs = docs[:2]
    elif change == 'specific_point_title':
        citation['title'] = 'Điều 10 khoản 1 điểm a Bộ luật Lao động'
    elif change == 'specific_point_title_ascii':
        citation['title'] = 'Dieu 10 khoan 1 diem a Bo luat Lao dong'
    elif change == 'different_clause':
        docs[1].metadata['path'] = 'law.D10.K2.b'
    else:
        docs[1].page_content = docs[0].page_content
    original = copy.deepcopy(result)
    rf._canonical_evidence_paths(result, docs)
    assert result == original
    assert rf._citation_feedback(result, docs)
