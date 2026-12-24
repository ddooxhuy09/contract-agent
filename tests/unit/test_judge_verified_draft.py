import copy
import json

import pytest
from langchain_core.documents import Document

from app.agents import risk_flagger as rf


def test_review_compares_unquoted_legal_percentage_with_verified_evidence(monkeypatch, judge_input):
    draft, _ = judge_input
    body = 'Tiền lương thử việc bằng 60% mức lương của công việc.'
    law = 'Tiền lương thử việc ít nhất phải bằng 85% mức lương của công việc đó.'
    finding = {'title': 'Tiền lương thử việc', 'reason': 'Mức 60% thấp hơn tối thiểu 80% theo nguồn.',
               'severity': 'critical', 'contract_quote': body,
               'legal_citations': [{'title': 'Điều 26 Bộ luật Lao động', 'quote': law, 'evidence_path': 'law.D26'}],
               'evidence_paths': ['law.D26']}
    draft['findings'] = [finding]
    docs = [Document(page_content='Điều 26. Tiền lương thử việc\n' + law,
                     metadata={'path': 'law.D26', 'doc_number': '45/2019/QH14', 'status_flag': 1})]
    calls = []

    def chat(prompt, **kwargs):
        calls.append(prompt)
        if len(calls) == 1:
            return json.dumps(draft)
        assert 'reason_percentages_without_quote' in prompt
        assert '"80"' in prompt and '"85"' in prompt and '"60"' in prompt
        corrected = {**finding, 'draft_index': 0, 'reason': 'Mức 60% thấp hơn tối thiểu 85% theo nguồn.'}
        return json.dumps({'severity': 'critical', 'loai': 'vi_pham', 'findings': [corrected]})

    monkeypatch.setattr(rf, 'chat_completion', chat)
    result = rf._judge('Nguồn đầy đủ.', 'configured', '1', verify_rule=True, contract_text=body,
                       clause_text=body, legal_text=law, source_context=law, legal_docs=docs)
    assert len(calls) == 2 and result['findings'][0]['reason'].endswith('85% theo nguồn.')


def test_reviewed_finding_references_preserve_and_revalidate_each_full_finding(monkeypatch, judge_input):
    draft, arguments = judge_input
    draft['findings'].append({**copy.deepcopy(draft['findings'][0]), 'title': 'Nhận định thứ hai'})
    changed = {**copy.deepcopy(draft['findings'][1]), 'title': 'Nhận định đã sửa', 'draft_index': 1}
    added = {**copy.deepcopy(draft['findings'][0]), 'title': 'Nhận định bổ sung'}
    calls = []

    def chat(prompt, **kwargs):
        calls.append(prompt)
        if len(calls) == 1:
            return json.dumps(draft, ensure_ascii=False)
        assert '"draft_index":0' in prompt and '"draft_index":1' in prompt
        return json.dumps({'severity': 'critical', 'loai': 'vi_pham',
                           'findings': [{'draft_index': 0}, changed, added],
                           'verified_draft_fields': ['actions', 'impact', 'revised_clause', 'recommendation']})

    monkeypatch.setattr(rf, 'chat_completion', chat)
    result = rf._judge('Nguồn đầy đủ.', 'configured', '1', **arguments)
    assert len(calls) == 2
    assert [f['title'] for f in result['findings']] == [draft['findings'][0]['title'], changed['title'], added['title']]
    assert result['findings'][0] == draft['findings'][0]
    assert result['findings'][0] is not draft['findings'][0]
    assert all('draft_index' not in finding for finding in result['findings'])
    assert not rf._findings_feedback(result, arguments['clause_text'], arguments['legal_docs'], None,
                                     contract_context=arguments['contract_text'])


def test_review_must_explicitly_account_for_removed_finding(monkeypatch, judge_input):
    draft, arguments = judge_input
    draft['findings'].append({**copy.deepcopy(draft['findings'][0]), 'title': 'Nhận định trùng cần bỏ'})
    replies = iter([draft, {'severity': 'critical', 'loai': 'vi_pham',
                            'findings': [{'draft_index': 0}, {'draft_index': 1, 'remove': True}]}])
    monkeypatch.setattr(rf, 'chat_completion', lambda *args, **kwargs: json.dumps(next(replies)))
    result = rf._judge('Nguồn đầy đủ.', 'configured', '1', **arguments)
    assert result['findings'] == [draft['findings'][0]]


@pytest.mark.parametrize('items', [
    [{'draft_index': 0}],
    [{'draft_index': 0}, {'draft_index': 0}],
    [{'draft_index': -1}, {'draft_index': 1}],
    [{'draft_index': 0}, {'draft_index': 2}],
    [{'draft_index': False}, {'draft_index': 1}],
    [{'draft_index': '0'}, {'draft_index': 1}],
    [{'draft_index': 0}, {'draft_index': 1, 'remove': False}],
    [{'draft_index': 0}, {'draft_index': 1, 'remove': True, 'reason': 'không đúng khung'}],
])
def test_incomplete_or_invalid_finding_references_fail_closed(monkeypatch, judge_input, items):
    draft, arguments = judge_input
    draft['findings'].append(copy.deepcopy(draft['findings'][0]))
    replies = iter([draft, {'severity': 'critical', 'loai': 'vi_pham', 'findings': items}])
    monkeypatch.setattr(rf, 'chat_completion', lambda *args, **kwargs: json.dumps(next(replies)))
    with pytest.raises(rf.JudgeUnparsable):
        rf._judge('Nguồn đầy đủ.', 'configured', '1', **arguments)


@pytest.mark.parametrize('unverified_draft', [False, True])
def test_finding_references_never_bypass_quote_validation_or_restore_rejected_draft(monkeypatch, judge_input, unverified_draft):
    draft, arguments = judge_input
    bad = copy.deepcopy(draft['findings'][0])
    bad['contract_quote'] = 'Một câu không có trong hợp đồng.'
    first = {**draft, 'findings': [bad]} if unverified_draft else draft
    replacement = {'draft_index': 0} if unverified_draft else {**bad, 'draft_index': 0}
    replies = iter([first, {'severity': 'critical', 'loai': 'vi_pham', 'findings': [replacement]}])
    monkeypatch.setattr(rf, 'chat_completion', lambda *args, **kwargs: json.dumps(next(replies)))
    with pytest.raises(rf.JudgeUnparsable):
        rf._judge('Nguồn đầy đủ.', 'configured', '1', **arguments)


def test_findings_and_actions_restore_complete_public_result_without_duplicate_fallback_fields(monkeypatch, judge_input):
    draft, arguments = judge_input
    draft.pop('recommendation')
    replies = iter([draft, {
        'severity': 'critical', 'loai': 'vi_pham',
        'verified_draft_fields': ['findings', 'impact', 'actions', 'revised_clause'],
    }])
    monkeypatch.setattr(rf, 'chat_completion', lambda *args, **kwargs: json.dumps(next(replies), ensure_ascii=False))
    result = rf._judge('Nguồn đầy đủ.', 'configured', '1', **arguments)
    item = rf._risk_from_judgement(
        result, clause_ref='Điều 1', clause_text=arguments['clause_text'],
        legal_docs=arguments['legal_docs'], scope_summary=arguments['clause_text'],
        as_of_date=None, finding_types=True,
    )
    assert item is not None
    assert item.actions == draft['actions']
    assert draft['actions'][0] in item.recommendation
    assert item.findings[0].reason == draft['findings'][0]['reason']
    assert item.legal_citations[0].evidence_path == 'law.D94.K1'


@pytest.mark.parametrize('repair_succeeds', [True, False])
def test_repair_feedback_targets_invalid_finding_instead_of_missing_derived_summary(monkeypatch, judge_input, repair_succeeds):
    draft, arguments = judge_input
    rejected = copy.deepcopy(draft)
    rejected['findings'][0]['reason'] = 'Hợp đồng chưa ghi điều khoản trả lương nên vi phạm.'
    calls = []

    def chat(prompt, **kwargs):
        calls.append(prompt)
        if len(calls) == 1:
            return json.dumps(rejected, ensure_ascii=False)
        assert 'Không buộc chép lại luật: nhận xét thiếu nội dung' in prompt
        assert 'contract_quote phải là trích nguyên văn có thật trong hợp đồng đang xét' not in prompt
        return json.dumps(draft if repair_succeeds else rejected, ensure_ascii=False)

    monkeypatch.setattr(rf, 'chat_completion', chat)
    if repair_succeeds:
        result = rf._judge('Nguồn đầy đủ.', 'configured', '1', **arguments)
        assert result['_compact_retry'] is True
        assert result['findings'] == draft['findings']
    else:
        with pytest.raises(rf.JudgeUnparsable):
            rf._judge('Nguồn đầy đủ.', 'configured', '1', **arguments)
    assert len(calls) == 2


def test_clean_minimal_draft_does_not_offer_absent_fields_for_review(monkeypatch, judge_input):
    _, arguments = judge_input
    calls = []

    def chat(prompt, **kwargs):
        calls.append(prompt)
        result = {'severity': 'ok', 'loai': 'khong_co', 'issue': ''}
        if len(calls) == 2:
            assert 'Các trường có thể giữ nguyên trong draft_to_verify: []' in prompt
            result['verified_draft_fields'] = []
        return json.dumps(result)

    monkeypatch.setattr(rf, 'chat_completion', chat)
    result = rf._judge('Nguồn đầy đủ.', 'configured', '1', **arguments)
    assert len(calls) == 2 and result['_semantic_review'] is True
    assert result['severity'] == 'ok'


def test_repair_receives_full_unverified_remedy_without_restoring_it(monkeypatch, judge_input):
    draft, arguments = judge_input
    rejected = copy.deepcopy(draft)
    rejected['findings'][0]['contract_quote'] = 'Một câu không có trong hợp đồng.'
    rejected['revised_clause'] = 'Bản sửa nháp phải được rà lại theo nguồn.'
    repaired = copy.deepcopy(draft)
    repaired['revised_clause'] = 'Công ty trả lương trực tiếp, đầy đủ, đúng hạn.'
    calls = []

    def chat(prompt, **kwargs):
        calls.append(prompt)
        if len(calls) == 1:
            return json.dumps(rejected, ensure_ascii=False)
        assert rejected['revised_clause'] in prompt
        assert rejected['actions'][0] in prompt
        assert rejected['recommendation'] in prompt
        return json.dumps(repaired, ensure_ascii=False)

    monkeypatch.setattr(rf, 'chat_completion', chat)
    result = rf._judge('Đánh giá hợp đồng.', 'vilao', '1', **arguments)
    assert len(calls) == 2
    assert result['revised_clause'] == repaired['revised_clause']
    assert result['_compact_retry'] is True


@pytest.fixture
def judge_input():
    body = 'Công ty giữ lương cho đến khi người lao động bàn giao xong.'
    law = 'Người sử dụng lao động phải trả lương trực tiếp, đầy đủ, đúng hạn cho người lao động.'
    finding = {'title': 'Giữ lương', 'reason': 'Giữ lương đến bàn giao trái yêu cầu trả đúng hạn.',
               'severity': 'critical', 'contract_quote': body,
               'legal_citations': [{'title': 'Điều 94 Bộ luật Lao động', 'quote': law, 'evidence_path': 'law.D94.K1'}],
               'evidence_paths': ['law.D94.K1']}
    draft = {'severity': 'critical', 'loai': 'vi_pham', 'findings': [finding],
             'actions': ['Bỏ điều kiện giữ lương.'], 'impact': [], 'revised_clause': None,
             'recommendation': 'Trả lương đúng hạn.'}
    docs = [Document(page_content='Điều 94. Nguyên tắc trả lương\n1. ' + law,
                     metadata={'path': 'law.D94.K1', 'doc_number': '45/2019/QH14', 'status_flag': 1})]
    arguments = dict(verify_rule=True, contract_text=body, clause_text=body,
                     source_context=law, legal_text=law, legal_docs=docs)
    return draft, arguments


def test_reviewed_fields_restore_full_findings_and_are_validated_again(monkeypatch, judge_input):
    draft, arguments = judge_input
    prompts, validated = [], []
    validate = rf._citation_feedback

    def check(result, *args, **kwargs):
        validated.append(copy.deepcopy(result))
        return validate(result, *args, **kwargs)

    def chat(prompt, **kwargs):
        prompts.append(prompt)
        return json.dumps(draft if len(prompts) == 1 else {
            'severity': 'critical', 'loai': 'vi_pham',
            'verified_draft_fields': ['findings', 'impact', 'actions', 'revised_clause', 'recommendation'],
        }, ensure_ascii=False)

    monkeypatch.setattr(rf, '_citation_feedback', check)
    monkeypatch.setattr(rf, 'chat_completion', chat)
    result = rf._judge('Nguồn và schema đầy đủ.', 'configured', '2', **arguments)
    assert result['_semantic_review'] is True and len(prompts) == 2
    assert 'verified_draft_fields' not in prompts[0]
    assert 'verified_draft_fields' in prompts[1] and arguments['legal_text'] in prompts[1]
    assert 'KHÔNG phải khung phải chép lại trong lượt rà này' in prompts[1]
    assert 'BỎ HẲN trường đã có trong verified_draft_fields' in prompts[1]
    assert len([item for item in validated if item.get('findings')]) == 2
    for field in ('findings', 'impact', 'actions', 'revised_clause', 'recommendation'):
        assert result[field] == draft[field]
    assert all(r['legal_citations'] == draft['findings'][0]['legal_citations'] for r in validated)
    assert result['issue'] == draft['findings'][0]['reason']
    assert 'verified_draft_fields' not in result


def test_review_can_correct_some_fields_and_keep_other_verified_fields(monkeypatch, judge_input):
    draft, arguments = judge_input
    responses = iter([draft, {'severity': 'critical', 'loai': 'vi_pham',
                             'verified_draft_fields': ['findings', 'impact', 'revised_clause'],
                             'actions': ['Bỏ điều kiện giữ lương, trả lương đúng hạn.']}])
    monkeypatch.setattr(rf, 'chat_completion', lambda *a, **kw: json.dumps(next(responses), ensure_ascii=False))
    result = rf._judge('Nguồn và schema đầy đủ.', 'configured', '2', **arguments)
    assert result['findings'] == draft['findings']
    assert result['actions'] == ['Bỏ điều kiện giữ lương, trả lương đúng hạn.']


@pytest.mark.parametrize('valid_quote', [True, False])
def test_explicit_full_field_is_validated_instead_of_overwritten_by_reference(monkeypatch, judge_input, valid_quote):
    draft, arguments = judge_input
    explicit = copy.deepcopy(draft['findings'])
    explicit[0]['title'] = 'Trả lương đúng hạn'
    if not valid_quote:
        explicit[0]['legal_citations'][0]['quote'] = 'Trích dẫn tự tạo không có trong nguồn.'
    responses = iter([draft, {'severity': 'critical', 'loai': 'vi_pham',
                             'verified_draft_fields': ['findings'], 'findings': explicit}])
    monkeypatch.setattr(rf, 'chat_completion', lambda *a, **kw: json.dumps(next(responses), ensure_ascii=False))
    if valid_quote:
        result = rf._judge('Nguồn và schema đầy đủ.', 'configured', '2', **arguments)
        assert result['findings'] == explicit
        assert 'verified_draft_fields' not in result
    else:
        with pytest.raises(rf.JudgeUnparsable):
            rf._judge('Nguồn và schema đầy đủ.', 'configured', '2', **arguments)


@pytest.mark.parametrize('fields, extra', [
    (['severity'], {}), (['legal_citations'], {}), (['pham_vi'], {}), (['unknown'], {}),
    (['findings', 'findings'], {}), (['findings'], {'findings': []}),
    ('findings', {}), ({'findings': True}, {}), ([{}], {}), (None, {}),
])
def test_invalid_or_conflicting_field_references_fail_closed(monkeypatch, judge_input, fields, extra):
    draft, arguments = judge_input
    responses = iter([draft, {'severity': 'critical', 'loai': 'vi_pham',
                             'verified_draft_fields': fields, **extra}])
    monkeypatch.setattr(rf, 'chat_completion', lambda *a, **kw: json.dumps(next(responses), ensure_ascii=False))
    with pytest.raises(rf.JudgeUnparsable):
        rf._judge('Nguồn và schema đầy đủ.', 'configured', '2', **arguments)


def test_rejected_draft_cannot_be_restored_by_field_reference(monkeypatch, judge_input):
    draft, arguments = judge_input
    draft['findings'][0]['legal_citations'][0]['quote'] = 'Câu tự tạo không có trong nguồn.'
    responses = iter([draft, {'severity': 'critical', 'loai': 'vi_pham', 'verified_draft_fields': ['findings']}])
    monkeypatch.setattr(rf, 'chat_completion', lambda *a, **kw: json.dumps(next(responses), ensure_ascii=False))
    with pytest.raises(rf.JudgeUnparsable):
        rf._judge('Nguồn và schema đầy đủ.', 'configured', '2', **arguments)


