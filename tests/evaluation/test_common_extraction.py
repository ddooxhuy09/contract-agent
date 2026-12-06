import pytest

from evaluation.dual_judge import explicit_label, normalized_quote
from evaluation.index_official_sources import split_articles


@pytest.mark.parametrize(('answer', 'kind', 'expected'), [
    ('## Kết luận\n**Sai**.\u202fĐiều luật quy định khác.', 'Đúng/Sai', 'Sai'),
    ('Đúng. Theo Điều...', 'Đúng/Sai', 'Đúng'),
    ('Kết luận: B. Phương án này...', 'Trắc nghiệm', 'B'),
    ('Cần bổ sung dữ kiện.', 'Trắc nghiệm', None),
    ('Không đủ căn cứ để xác nhận nhận định đúng hay sai.', 'Đúng/Sai', None),
])
def test_only_leading_conclusions_are_extracted(answer, kind, expected):
    assert explicit_label(answer, kind) == expected


def test_formatting_cannot_turn_a_real_quote_into_an_abstention():
    assert normalized_quote('Sai. Thời hạn') in normalized_quote('**Sai**.\u202fThời hạn còn hiệu lực')
    assert normalized_quote('Không được') not in normalized_quote('Được')


def test_official_parser_keeps_first_article_and_skips_repealed_provisions():
    result = split_articles('Điều 1. Phạm vi\nNội dung\nĐiều 2. (được bãi bỏ)\nĐiều 1. trích luật khác')
    assert result == {'1': 'Điều 1. Phạm vi\nNội dung'}
