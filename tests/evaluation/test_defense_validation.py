import pytest

from evaluation.defense_validation import validate_items


def pair():
    quote = 'Người lao động có quyền được trả lương đầy đủ và đúng thời hạn theo quy định.'
    return [{'label':label, 'statement':label + ' statement', 'rationale':'Source supports label',
             'quote':quote, 'article':'94', 'context':'Người lao động làm việc theo hợp đồng lao động không xác định thời hạn.'}
            for label in ('Đúng','Sai')], {'94':quote}


def test_validation_rejects_invented_source_and_unbalanced_labels():
    items, source = pair()
    validate_items(items, source, contracts=True)
    items[1]['label'] = 'Đúng'
    with pytest.raises(AssertionError):
        validate_items(items, source, contracts=True)
    items, source = pair()
    items[1]['article'] = '99'
    with pytest.raises(AssertionError, match='Invented article'):
        validate_items(items, source, contracts=True)


def test_validation_rejects_quote_not_in_actual_article():
    items, source = pair()
    items[0]['quote'] = 'Điều này không nằm trong văn bản được cung cấp để kiểm chứng nhãn câu hỏi.'
    with pytest.raises(AssertionError, match='Quote absent'):
        validate_items(items, source, contracts=False)
