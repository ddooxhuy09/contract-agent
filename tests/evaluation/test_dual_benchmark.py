import pytest

from evaluation.dual_benchmark import (
    binary_verdict, classification, validate_contracts, workflow_verdict,
)


def test_contract_pairs_are_complete_and_inputs_have_no_labels():
    inputs, refs = validate_contracts()
    assert len(inputs) == len(refs) == 48
    assert all('legal_refs' not in r and 'pair_id' not in r for r in inputs)
    assert all('Điều 62' not in r['text'] for r in inputs)


@pytest.mark.parametrize(('text', 'expected'), [
    ('**Kết luận: Sai**. Điều khoản trái luật.', 'Sai'),
    ('Đúng. Thời hạn 60 ngày phù hợp.', 'Đúng'),
    ('Câu hỏi yêu cầu đúng hay sai nhưng chưa thể kết luận.', None),
    ('Đúng\nSai', None),
    ('Kết luận: Không đủ dữ kiện.', None),
])
def test_verdict_requires_an_explicit_unambiguous_conclusion(text, expected):
    assert binary_verdict(text) == expected


def test_missing_or_unchecked_workflow_is_not_automatically_compliant():
    base = {'status': 'completed', 'analysis': {'clauses': [{'clause_number': '2'}],
            'coverage': {'chua_kiem': 0}}, 'risks': []}
    assert workflow_verdict(base) == 'Đúng'
    assert workflow_verdict({**base, 'status': 'failed'}) is None
    assert workflow_verdict({**base, 'analysis': {'clauses': []}}) is None
    assert workflow_verdict({**base, 'analysis': {**base['analysis'], 'coverage': {'chua_kiem': 1}}}) is None
    assert workflow_verdict({**base, 'risks': [{'clause_ref': 'Điều 2', 'severity': 'warning'}]}) == 'Sai'
    assert workflow_verdict({**base, 'risks': [{'clause_ref': 'Thiếu nội dung', 'severity': 'critical'}]}) == 'Đúng'


def test_unresolved_positive_stays_in_recall_denominator():
    m = classification([{'gold': 'Sai', 'prediction': 'Sai'}, {'gold': 'Sai', 'prediction': None},
                        {'gold': 'Đúng', 'prediction': 'Đúng'}, {'gold': 'Đúng', 'prediction': 'Sai'}])
    assert m['expected'] == 4 and m['accuracy'] == .5
    assert m['recall'] == .5 and m['precision'] == .5 and m['f1'] == .5
    assert m['unresolved'] == 1
