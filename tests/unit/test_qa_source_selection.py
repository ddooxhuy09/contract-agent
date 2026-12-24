"""Verify source selection without making provider requests or using benchmark labels."""
import asyncio
import copy
import json
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document

from app.agents import qa_agent as qa


@pytest.fixture(autouse=True)
def stub_general_qa_ranker():
    """Exercise the real selector instead of the parent graph-test stub."""


@pytest.fixture(autouse=True)
def no_provider_calls(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Unit tests must not call a model")
    monkeypatch.setattr(qa, 'chat_completion', forbidden)
    monkeypatch.setattr(qa, 'get_settings', lambda: SimpleNamespace(
        llm_provider='vilao', vilao_qa_planner_reasoning_effort='provider_default'))


def documents():
    return [Document(page_content=f'Điều {number}. Nguyên văn đầy đủ.\n1. Điều kiện.\n2. Ngoại lệ.',
                     metadata={'doc_number': 'SYNTHETIC', 'article': number,
                               'path': f'law.D{number}.K1', 'evidence_paths': [f'law.D{number}.K1'],
                               'evidence_chunks': [(f'Đủ điều kiện và ngoại lệ {number}.', f'law.D{number}.K1')]})
            for number in range(1, 5)]


def test_selection_keeps_independent_rights_dependencies_and_full_original_sources(monkeypatch):
    docs = documents()
    original = copy.deepcopy(docs)
    calls = []

    def completion(prompt, provider, **kwargs):
        calls.append((prompt, provider, kwargs))
        return json.dumps({'ranked_source_ids': ['C3', 'C1', 'C4', 'C2'],
                           'selected_source_ids': ['C3', 'C1'], 'dependency_source_ids': ['C4']})

    monkeypatch.setattr(qa, 'chat_completion', completion)
    result = qa._rank_general_legal_sources(docs, 'Hai quyền độc lập có điều kiện gì?\nA. Một phương án', '2026-01-01', 'configured')
    assert result == [docs[2], docs[0], docs[3]]
    assert all(item is docs[docs.index(item)] for item in result)
    assert docs == original
    prompt, provider, options = calls[0]
    assert provider == 'configured' and options == {'json_mode': True, 'max_completion_tokens': 8192}
    assert 'A. Một phương án' in prompt and '2026-01-01' in prompt
    for doc in docs:
        assert json.dumps(doc.page_content, ensure_ascii=False)[1:-1] in prompt


def test_explicit_articles_and_calendar_rules_survive_selection(monkeypatch):
    docs = documents()
    docs[1].metadata['role'] = 'requested_article'
    docs[2].metadata['role'] = 'time_calculation'
    monkeypatch.setattr(qa, 'chat_completion', lambda *a, **k: json.dumps({
        'ranked_source_ids': ['C4', 'C1', 'C3', 'C2'], 'selected_source_ids': ['C1'], 'dependency_source_ids': []}))
    assert qa._rank_general_legal_sources(docs, 'Tính hạn theo Điều được hỏi', None, 'configured') == [docs[0], docs[2], docs[1]]


@pytest.mark.parametrize('article', [73, 314])
def test_withheld_wages_keep_independent_payment_duty_in_selected_law(monkeypatch, article):
    docs = documents()
    docs[2].metadata['article'] = article
    docs[2].page_content = 'Điều về nghĩa vụ.\n1. Người sử dụng lao động phải trả lương trực tiếp, đầy đủ, đúng hạn.\n2. Ngoại lệ.'
    monkeypatch.setattr(qa, 'chat_completion', lambda *a, **k: json.dumps({
        'ranked_source_ids': ['C1', 'C2', 'C3', 'C4'], 'selected_source_ids': ['C1'], 'dependency_source_ids': []}))
    assert qa._rank_general_legal_sources(docs, 'Công ty giữ lương sau khi tôi nghỉ việc, tôi yêu cầu gì?', None, 'configured') == [docs[0], docs[2]]
    docs[2].metadata['doc_number'] = 'DIFFERENT-REGIME'
    assert qa._rank_general_legal_sources(docs, 'Công ty giữ lương sau khi tôi nghỉ việc, tôi yêu cầu gì?', None, 'configured') == [docs[0]]


def test_handover_selection_keeps_termination_distinct_from_leave_and_ignores_choice_topics(monkeypatch):
    calls = []

    def completion(prompt, *a, **k):
        calls.append(prompt)
        return json.dumps({'ranked_source_ids': ['C1', 'C2', 'C3', 'C4'],
                           'selected_source_ids': ['C1'], 'dependency_source_ids': []})

    monkeypatch.setattr(qa, 'chat_completion', completion)
    qa._rank_general_legal_sources(documents(), 'Tôi nghỉ việc, công ty yêu cầu bàn giao thêm.', None, 'configured')
    assert 'Đề có bàn giao đi kèm báo trước hoặc nghỉ việc' in calls[-1]
    qa._rank_general_legal_sources(documents(), 'Điều kiện nào?\nA. Một\nB. Hai\nC. Ba\nD. Nghỉ việc bàn giao', None, 'configured')
    assert 'Đề có bàn giao đi kèm báo trước hoặc nghỉ việc' not in calls[-1]


@pytest.mark.parametrize('response', [
    '{', '{}', '[]',
    {'ranked_source_ids': ['C1', 'C2'], 'selected_source_ids': ['C1'], 'dependency_source_ids': []},
    {'ranked_source_ids': ['C1', 'C2', 'C3', 'C3'], 'selected_source_ids': ['C1'], 'dependency_source_ids': []},
    {'ranked_source_ids': ['C1', 'C2', 'C3', 'C4'], 'selected_source_ids': [], 'dependency_source_ids': []},
    {'ranked_source_ids': ['C1', 'C2', 'C3', 'C4'], 'selected_source_ids': ['C99'], 'dependency_source_ids': []},
    {'ranked_source_ids': ['C1', 'C2', 'C3', 'C4'], 'selected_source_ids': ['C1'], 'dependency_source_ids': ['C1']},
    {'ranked_source_ids': ['C1', 'C2', 'C3', 'C4'], 'selected_source_ids': [{'id': 'C1'}], 'dependency_source_ids': []},
    {'ranked_source_ids': ['C1', 'C2', 'C3', 'C4'], 'selected_source_ids': 'C1', 'dependency_source_ids': []},
])
def test_invalid_selection_preserves_all_candidates(monkeypatch, response):
    docs = documents()
    monkeypatch.setattr(qa, 'chat_completion', lambda *a, **k: response if isinstance(response, str) else json.dumps(response))
    assert qa._rank_general_legal_sources(docs, 'Câu hỏi', None, 'configured') is docs


@pytest.mark.parametrize('count', [0, 1])
def test_empty_or_single_candidate_needs_no_model_call(count):
    docs = documents()[:count]
    assert qa._rank_general_legal_sources(docs, 'Câu hỏi', None, 'configured') is docs


def test_provider_and_budget_errors_propagate_without_a_silent_extra_request(monkeypatch):
    failure = RuntimeError('synthetic budget/provider stop')
    calls = []

    def completion(*args, **kwargs):
        calls.append(True)
        raise failure

    monkeypatch.setattr(qa, 'chat_completion', completion)
    with pytest.raises(RuntimeError) as caught:
        qa._rank_general_legal_sources(documents(), 'Câu hỏi', None, 'configured')
    assert caught.value is failure and len(calls) == 1


def test_selection_uses_configured_planner_effort_only_for_vilao(monkeypatch):
    calls = []
    monkeypatch.setattr(qa, 'get_settings', lambda: SimpleNamespace(
        llm_provider='vilao', vilao_qa_planner_reasoning_effort='low'))
    monkeypatch.setattr(qa, 'chat_completion', lambda *a, **k: calls.append(k) or '{}')
    qa._rank_general_legal_sources(documents(), 'Câu hỏi', None, 'configured')
    assert calls[0]['reasoning_effort'] == 'low'


def test_selection_happens_after_augmentation_before_context_and_source_ids(monkeypatch):
    docs = documents()
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *a: [])
    monkeypatch.setattr(qa, '_general_legal_query', lambda *a: {'instrument_names': ['Luật Tổng hợp'], 'query': 'nguồn'})
    monkeypatch.setattr(qa, 'retrieve_general_legal', lambda *a, **k: docs[:1])
    monkeypatch.setattr(qa, 'complete_legal_articles', lambda found, *a: found)
    monkeypatch.setattr(qa, 'augment_legal_evidence', lambda *a, **k: docs[:2])
    monkeypatch.setattr(qa, 'augment_insurance_evidence', lambda *a: docs)

    def completion(*args, **kwargs):
        return json.dumps({'ranked_source_ids': ['C3', 'C1', 'C4', 'C2'],
                           'selected_source_ids': ['C3'], 'dependency_source_ids': []})

    monkeypatch.setattr(qa, 'chat_completion', completion)
    monkeypatch.setattr(qa, 'matching_law_blurbs', lambda *a: (_ for _ in ()).throw(AssertionError('Untracked evidence after selection')))
    result = asyncio.run(qa._retrieve_sources(qa._qa_input('Quy định cần áp dụng?', 'missing', 'configured', '2026-01-01')))
    assert len(result['_legal_evidence']) == 1 and result['_legal_evidence'][0]['article'] == 3
    assert 'Điều 3.' in result['_legal_context'] and 'Điều 1.' not in result['_legal_context']
    assert set(result['_legal_provisions']) == {'L1.1'}
    assert result['_legal_provisions']['L1.1']['text'] == docs[2].metadata['evidence_chunks'][0][0]


def test_contract_review_keeps_its_sources_without_general_question_ranking(monkeypatch):
    docs = documents()
    contract = Document(page_content='Điều 7. Nội dung hợp đồng.', metadata={'clause_number': '7', 'score': .9})
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *a: [contract])
    monkeypatch.setattr(qa, '_general_legal_query', lambda *a: {'query': 'nguồn', 'relevant_contract_clauses': ['7']})
    monkeypatch.setattr(qa, 'retrieve_legal', lambda *a, **k: docs)
    monkeypatch.setattr(qa, 'complete_legal_articles', lambda found, *a: found)
    monkeypatch.setattr(qa, 'augment_legal_evidence', lambda *a, **k: docs)
    monkeypatch.setattr(qa, 'augment_insurance_evidence', lambda *a: docs)
    monkeypatch.setattr(qa, 'matching_law_blurbs', lambda *a: [])
    result = asyncio.run(qa._retrieve_sources(qa._qa_input('Điều 7 có phù hợp?', 'contract', 'configured', '2026-01-01')))
    assert len(result['_legal_evidence']) == 4


@pytest.mark.parametrize('plan', [{}, {'instrument_names': [], 'query': 'search rewrite'}])
def test_general_qa_planner_failure_still_recovers_statutes_before_generic_fallback(monkeypatch, plan):
    docs = documents()
    calls = []
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *a: [])
    monkeypatch.setattr(qa, '_general_legal_query', lambda *a: plan)

    def recover(query, names, date, **kwargs):
        calls.append((query, names, date, kwargs))
        return docs[:1]

    monkeypatch.setattr(qa, 'retrieve_general_legal', recover)
    monkeypatch.setattr(qa, 'retrieve_legal', lambda *a, **k: pytest.fail('Statutory recovery was skipped'))
    monkeypatch.setattr(qa, 'complete_legal_articles', lambda found, *a: found)
    monkeypatch.setattr(qa, 'augment_legal_evidence', lambda found, *a, **k: found)
    monkeypatch.setattr(qa, 'augment_insurance_evidence', lambda found, *a: found)
    monkeypatch.setattr(qa, 'matching_law_blurbs', lambda *a: [])
    result = asyncio.run(qa._retrieve_sources(qa._qa_input(
        'Quyền theo luật được quy định thế nào?', 'missing', 'configured', '2026-01-01')))
    assert calls[0][1:] == ([], '2026-01-01', {})
    assert calls[0][0].startswith('Quyền theo luật được quy định thế nào?')
    assert result['_legal_evidence'][0]['article'] == 1
