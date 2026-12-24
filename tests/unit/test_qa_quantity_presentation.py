import pytest
import asyncio
import json

from app.agents.qa_agent import _compact_echoed_quantity
from app.agents import qa_agent as qa


@pytest.mark.parametrize('unit', ['ngày', 'ngày làm việc', 'tháng', 'năm'])
def test_only_exact_question_repetition_is_removed_with_value_units_and_all_citations_kept(unit):
    base_unit = unit.split()[0]
    question = f'Thời hạn là bao nhiêu {base_unit} kể từ ngày có quyết định?'
    answer = f'Thời hạn là 17 {unit} kể từ ngày có quyết định [L2] [L4.1].'
    assert _compact_echoed_quantity(question, answer) == f'17 {unit} [L2] [L4.1]'


def test_repeated_unit_typo_in_question_does_not_require_repeating_it_in_the_answer():
    assert _compact_echoed_quantity('Thời hạn là bao nhiêu ngày ngày tính từ ngày nhận?',
                                   'Thời hạn là 23 ngày tính từ ngày nhận [L1].') == '23 ngày [L1]'


@pytest.mark.parametrize('answer', [
    'Thời hạn là ít nhất 17 ngày kể từ ngày có quyết định [L1].',
    'Thời hạn là 17 ngày kể từ ngày có quyết định, trừ trường hợp có thỏa thuận [L1].',
    'Thời hạn là 17 ngày kể từ ngày có quyết định nếu đã nộp đủ hồ sơ [L1].',
    'Thời hạn là 17 ngày hoặc 19 ngày kể từ ngày có quyết định [L1].',
    'Thời hạn không phải là 17 ngày kể từ ngày có quyết định [L1].',
    'Thời hạn là 17 ngày kể từ ngày có quyết định và cần thông báo bằng văn bản [L1].',
    'Thời hạn là 17 ngày kể từ ngày có quyết định.',
])
def test_conditions_negation_new_facts_multiple_values_and_missing_sources_are_preserved(answer):
    question = 'Thời hạn là bao nhiêu ngày kể từ ngày có quyết định?'
    assert _compact_echoed_quantity(question, answer) == answer


def test_multiple_choice_and_multi_question_requests_are_not_reformatted():
    answer = 'Thời hạn là 17 ngày kể từ ngày có quyết định [L1].'
    for question in ['Thời hạn là bao nhiêu ngày kể từ ngày có quyết định? Cần hồ sơ gì?',
                     'Thời hạn là bao nhiêu ngày kể từ ngày có quyết định?\nA. Một\nB. Hai\nC. Ba\nD. Bốn']:
        assert _compact_echoed_quantity(question, answer) == answer


@pytest.mark.parametrize('source_id', ['L1', 'L99'])
def test_rendered_product_answer_is_checked_and_invalid_citations_are_never_laundered(monkeypatch, source_id):
    checked = []

    class Model:
        async def ainvoke(self, messages):
            return type('Response', (), {'content': json.dumps({
                'answer': f'Thời hạn là 17 ngày kể từ ngày có quyết định [{source_id}].',
                'cited_clauses': [], 'cited_legal_sources': [source_id]})})()

    async def check(result, *args):
        checked.append(result['answer'])
        return ''

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **k: Model())
    monkeypatch.setattr(qa, '_grounding_feedback', check)
    state = {**qa._qa_input('Thời hạn là bao nhiêu ngày kể từ ngày có quyết định?', 'missing', 'groq'),
             '_general_question': True,
             '_legal_context': '[L1] Điều 8. Thời hạn là 17 ngày kể từ ngày có quyết định.',
             '_legal_evidence': [{'doc_number': 'SYNTHETIC', 'article': 8, 'path': 'law.D8',
                                  'source_url': 'https://example.test/law'}]}
    if source_id == 'L99':
        monkeypatch.setattr(qa, '_compact_echoed_quantity', lambda *args: pytest.fail('Invalid source reached renderer'))
    result = asyncio.run(qa._generate_node(state))
    if source_id == 'L1':
        assert result['_parse_ok'] and checked == ['17 ngày [L1]']
        assert result['messages'][-1].content.startswith('17 ngày')
    else:
        assert not result['_parse_ok'] and not checked
