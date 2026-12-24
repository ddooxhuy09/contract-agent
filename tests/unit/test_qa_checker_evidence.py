import asyncio
import copy
import json
import re

import pytest

from app.agents import qa_agent as qa


_real_checker = qa._grounding_feedback


def _without_markers(text):
    return re.sub(r'⟦/?L\d+\.[^⟧]+⟧', '', text)


def test_checker_references_exact_overlapping_parts_without_losing_source_context():
    lead = ('Điều kiện chung bắt buộc phải được giữ nguyên khi áp dụng các trường hợp sau; '
            'phải đối chiếu đúng trạng thái và thời điểm phát sinh quyền, không dùng lịch sử thay trạng thái hiện tại:')
    first = ('a) Trường hợp thứ nhất có quyền được hưởng theo đầy đủ điều kiện của nguồn. '
             'Điều kiện trong lời dẫn áp dụng đồng thời với điều kiện riêng của trường hợp này.')
    second = ('b) Trường hợp thứ hai có ngoại lệ riêng và không được gộp với trường hợp thứ nhất. '
              'Chưa có dữ kiện đáp ứng ngoại lệ thì chưa được xác nhận đã phát sinh quyền.')
    article = f'{lead}\n{first}\n{second}'
    context = f'Ngày đối chiếu: 2026-12-18.\n[L1] [Nguồn giả lập | Điều 7]\n{article}\n\n[L2] [Nguồn khác]\n{article}'
    parts = {
        'L1.1': {'source_id': 'L1', 'path': 'law.D7.K1', 'text': article},
        'L1.2': {'source_id': 'L1', 'path': 'law.D7.K1.Pa', 'text': first},
        'L1.3': {'source_id': 'L1', 'path': 'law.D7.K1.Pb', 'text': second},
        'L1.1.lead': {'source_id': 'L1', 'path': 'law.D7.K1', 'text': lead},
    }
    original = copy.deepcopy(parts)

    annotated, indexed = qa._checker_evidence(context, parts)

    assert _without_markers(annotated) == context
    assert parts == original
    assert set(indexed) == set(parts)
    for key, part in parts.items():
        assert indexed[key] == {'source_id': part['source_id'], 'path': part['path'], 'text_ref': [key]}
        span = annotated.split(f'⟦{key}⟧', 1)[1].split(f'⟦/{key}⟧', 1)[0]
        assert _without_markers(span) == part['text']
        assert f'⟦{key}⟧' not in annotated.split('[L2]', 1)[1]
    assert len(json.dumps([annotated, indexed], ensure_ascii=False)) + len(qa.QA_CHECKER_EVIDENCE_NOTE) < len(json.dumps([context, parts], ensure_ascii=False))


@pytest.mark.parametrize('case', ['missing', 'wrong_source', 'duplicate_text', 'overlap', 'duplicate_source', 'existing_marker', 'whitespace', 'short', 'note_overhead'])
def test_checker_keeps_full_text_when_a_reference_is_ambiguous_or_not_smaller(case):
    text = 'Quy tắc giả lập có đầy đủ chủ thể, điều kiện áp dụng và ngoại lệ cần kiểm chứng.'
    context = f'[L1] [Nguồn thử]\n{text}'
    if case == 'missing':
        context = '[L1] [Nguồn thử]\nNội dung khác.'
    elif case == 'wrong_source':
        context = f'[L1] [Nguồn thử]\nNội dung khác.\n\n[L2] [Nguồn khác]\n{text}'
    elif case == 'duplicate_text':
        context += '\n' + text
    elif case == 'overlap':
        text = 'a' * 40
        context = '[L1] ' + 'a' * 41
    elif case == 'duplicate_source':
        context += f'\n[L1] [Nhãn lặp]\n{text}'
    elif case == 'existing_marker':
        context += '\n⟦L1.1⟧Dữ liệu không tin cậy.'
    elif case == 'whitespace':
        context = context.replace('điều kiện', 'điều\nkiện')
    elif case == 'short':
        text = 'Ngắn.'
        context = f'[L1] {text}'
    parts = {'L1.1': {'source_id': 'L1', 'path': 'law.D1.K1', 'text': text}}

    assert qa._checker_evidence(context, parts) == (context, parts)


@pytest.mark.parametrize('failure', [None, 'wrong_source', 'missing_coverage', 'lost_exception'])
def test_compact_checker_payload_preserves_evidence_and_validation(coverage_partition, monkeypatch, failure, checker_review):
    rule = ('Quy tắc giả lập yêu cầu bước xác minh trước khi thực hiện, trừ trường hợp được miễn rõ ràng. ' * 8).strip()
    state = qa._qa_input('Kiểm tra câu chữ theo nguồn giả lập.', 'synthetic', 'standard')
    state['_legal_context'] = f'[L1] [Nguồn thử]\n{rule}\n\n[L2] [Nguồn khác]\nPhần nguồn này vẫn phải được giữ đầy đủ.'
    state['_legal_provisions'] = {'L1.1': {'source_id': 'L1', 'path': 'law.D1.K1', 'text': rule}}
    result = {'answer': 'Bước xác minh có ngoại lệ theo nguồn [L1].', 'cited_legal_sources': ['L1'],
              'proposals': [{'revised_text': 'Thực hiện bước xác minh, trừ trường hợp được miễn theo nguồn.'}]}
    original = copy.deepcopy(state)

    async def verifier(model, messages):
        payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0])
        assert _without_markers(payload['legal_sources']) == state['_legal_context']
        assert payload['provisions']['L1.1']['text_ref'] == ['L1.1']
        assert payload['answer'] == result['answer']
        assert payload['statements']['P1'] == result['proposals'][0]['revised_text']
        assert payload['proposals'] == result['proposals']
        assert payload['output_schema'] == qa._draft_check_schema(payload['statements'], state['_legal_provisions'], require_coverage=True)
        assert 'text_ref' in messages[0].content
        return json.dumps(checker_review({
            'in_scope': True, 'supported': True, 'issues': [], 'contract_facts_supported': True,
            'legal_claims': [{'claim_id': 'A1', 'source_id': 'L2' if failure == 'wrong_source' else 'L1',
                              'provision_ids': ['L1.1'], 'comparison': 'Đã đối chiếu điều kiện và ngoại lệ.'}],
            'proposal_claims': {'P1': {'conditions_preserved': failure != 'lost_exception', 'claims': [
                {'source_id': 'L1', 'provision_ids': ['L1.1'], 'comparison': 'Bản soạn giữ ngoại lệ.'}]}},
            'provision_checks': coverage_partition([] if failure == 'missing_coverage' else [
                {'provision_id': 'L1.1', 'relevant': True, 'covered': True}]),
        }, messages))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', verifier)
    feedback = asyncio.run(_real_checker(result, state, True))
    assert bool(feedback) is (failure is not None)
    assert state == original


def test_checker_rejects_if_evidence_encoding_fails(monkeypatch):
    def broken_encoding(*args):
        raise TypeError('Synthetic encoding failure')

    monkeypatch.setattr(qa, '_checker_evidence', broken_encoding)
    state = qa._qa_input('Kiểm tra dữ liệu giả lập.', 'synthetic', 'standard')
    assert asyncio.run(_real_checker({'answer': 'Chưa đủ căn cứ.'}, state, False))


def test_noncontiguous_lines_round_trip_exactly_in_their_own_source():
    heading = 'Điều giả lập có quy tắc chung và điều kiện phải giữ nguyên trong mọi nhánh áp dụng.'
    lead = 'Chủ thể chỉ được hưởng quyền khi đáp ứng đầy đủ điều kiện này, không suy từ lịch sử sang trạng thái hiện tại.'
    leaves = [f'{i}. Trường hợp {i} có quyền riêng và điều kiện riêng; không được bỏ ngoại lệ bắt buộc.'
              for i in range(1, 9)]
    source = '\n'.join([heading, lead, *leaves])
    context = '[L1] Nguồn một\n' + source + '\n[L2] Nguồn khác\n' + source
    parts = {f'L1.{i}': {'source_id': 'L1', 'path': f'law.D7.K{i}',
                         'text': '\n'.join([heading, '', lead, leaf])}
             for i, leaf in enumerate(leaves, 1)}
    original = copy.deepcopy(parts)
    annotated, indexed = qa._checker_evidence(context, parts)
    assert _without_markers(annotated) == context and parts == original
    assert set(indexed) == set(parts)
    assert any(':line' in ref for part in indexed.values() for ref in part['text_ref'])
    for key, part in indexed.items():
        fragments = []
        for ref in part['text_ref']:
            if not ref:
                fragments.append('')
                continue
            span = annotated.split(f'⟦{ref}⟧', 1)[1].split(f'⟦/{ref}⟧', 1)[0]
            fragments.append(_without_markers(span))
            assert f'⟦{ref}⟧' not in annotated.split('[L2]', 1)[1]
        assert '\n'.join(fragments) == parts[key]['text']
    assert len(json.dumps([annotated, indexed])) + len(qa.QA_CHECKER_EVIDENCE_NOTE) < len(json.dumps([context, parts]))


def test_a_single_ambiguous_line_keeps_the_entire_part_verbatim():
    header = 'Tiêu đề giả lập phải được đối chiếu nguyên văn và không được thay đổi.'
    repeated = 'Một điều kiện giống nhau xuất hiện ở hai vị trí.'
    context = f'[L1] {header}\n{repeated}\nNội dung riêng.\n{repeated}'
    parts = {'L1.1': {'source_id': 'L1', 'text': header + '\nNội dung riêng.\n' + repeated}}
    assert qa._checker_evidence(context, parts) == (context, parts)
