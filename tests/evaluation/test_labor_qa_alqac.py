"""Dataset boundaries and grading regressions, no LLM/network/database."""
import copy
import json
from pathlib import Path
import shutil

import pytest

from evaluation.labor_qa_alqac_20261215 import benchmark as suite


def test_dataset_matches_released_alqac_shape_and_topic_counts():
    assert suite.check(require_frozen=False)['questions'] == 100
    official = json.loads(Path('evaluation/external/alqac2024/raw/private_test.json').read_text(encoding='utf-8'))
    ours = suite.read(suite.DATASET / 'private_test.json')
    for kind in suite.KINDS:
        assert set(next(q for q in ours if q['question_type'] == kind)) == set(
            next(q for q in official if q['question_type'] == kind))


def test_conversion_never_sends_gold_sources_or_rubric():
    q = {'question_id': 'x', 'question_type': 'Trắc nghiệm', 'text': 'Tình huống?',
         'choices': dict(zip('ABCD', ['một', 'hai', 'ba', 'bốn'])),
         'answer': 'A', 'relevant_articles': [{'law_id': 'secret'}], 'required_points': ['secret']}
    inp = suite.to_input(q)
    assert set(inp) == {'id', 'question_type', 'question', 'as_of_date'}
    assert inp['question'] == 'Tình huống?\nA. một\nB. hai\nC. ba\nD. bốn'
    assert 'secret' not in json.dumps(inp)


def test_exact_and_semantic_grading_keep_missing_and_failed_in_denominator():
    refs = suite.rows(suite.DATASET / 'gold.jsonl')
    ds = next(r for r in refs if r['question_type'] == 'Đúng/Sai')
    tn = next(r for r in refs if r['question_type'] == 'Trắc nghiệm')
    tl = next(r for r in refs if r['question_type'] == 'Tự luận')
    pred = [{'id': ds['question_id'], 'status': 'completed', 'answer': f'**{ds["answer"]}**. Vì...'},
            {'id': tn['question_id'], 'status': 'completed', 'answer': f'Đáp án: {tn["answer"]}. Vì...'},
            {'id': tl['question_id'], 'status': 'completed', 'answer': 'Câu trả lời đủ ý theo cách diễn đạt khác.'}]
    result = suite.score(pred, judgements=[{'id': tl['question_id'], 'answer_matches_reference': True,
                                          'citation_correct': False, 'reference_disputed': False}])
    assert result['overall']['correct'] == 3
    assert result['overall']['n'] == 100
    assert result['overall']['not_run'] == 97
    assert result['overall']['citation_incorrect'] == 1
    assert not result['final']
    pred[0].update(status='failed')
    assert suite.score(pred)['overall']['failed'] == 1
    assert suite.score(pred)['overall']['correct'] == 1


def test_no_conclusion_and_empty_essay_never_earn_points():
    refs = suite.rows(suite.DATASET / 'gold.jsonl')
    ds, tl = refs[0], next(r for r in refs if r['question_type'] == 'Tự luận')
    pred = [{'id': ds['question_id'], 'status': 'completed', 'answer': 'Cần xem thêm hồ sơ mới kết luận.'},
            {'id': tl['question_id'], 'status': 'completed', 'answer': ''}]
    result = suite.score(pred, judgements=[{'id': tl['question_id'], 'answer_matches_reference': True}])
    assert result['overall']['correct'] == 0
    assert result['overall']['undecided'] == 100


def test_blind_extraction_must_quote_actual_answer():
    ref = suite.rows(suite.DATASET / 'gold.jsonl')[0]
    uid = ref['question_id']
    raw = [{'id': uid, 'status': 'completed', 'answer': 'Chưa thể trả lời.'}]
    ext = [{'id': uid, 'label': ref['answer'], 'quote': 'Câu trích bịa'}]
    assert suite.score(raw, extractions=ext)['overall']['correct'] == 0


def test_disputed_reference_blocks_essay_pass():
    ref = next(r for r in suite.rows(suite.DATASET / 'gold.jsonl') if r['question_type'] == 'Tự luận')
    raw = [{'id': ref['question_id'], 'status': 'completed', 'answer': 'Có câu trả lời'}]
    judgement = [{'id': ref['question_id'], 'answer_matches_reference': True, 'reference_disputed': True}]
    assert suite.score(raw, judgements=judgement)['overall']['correct'] == 0


def test_duplicate_or_unknown_ids_rejected():
    raw = {'id': 'LD-DS-01', 'status': 'failed'}
    with pytest.raises(AssertionError, match='Duplicate'):
        suite.score([raw, copy.deepcopy(raw)])
    with pytest.raises(AssertionError, match='Unknown'):
        suite.score([{'id': 'not-in-suite', 'status': 'completed'}])


def test_original_dataset_paths_restored_after_new_dataset(monkeypatch):
    from evaluation import defense_round as runner
    monkeypatch.setattr(suite, 'check', lambda: {})
    runner.configure('labor')
    assert runner.benchmark.ALQAC == runner.judge.ALQAC == suite.DATASET
    assert len(runner._rubric_args('labor')['rubrics']) == 9
    runner.configure('original')
    assert runner.benchmark.ALQAC == runner.ORIGINAL_ALQAC
    assert runner.benchmark.CONTRACTS == runner.ORIGINAL_CONTRACTS
    assert runner._rubric_args('original') == {}


def test_semantic_judge_receives_rubric_without_altering_original_payload(tmp_path, monkeypatch):
    from evaluation import dual_judge as judge
    source = tmp_path / 'dataset'
    source.mkdir()
    suite.write_rows(source / 'inputs.jsonl', [{'id': 'q', 'question': 'Hỏi?'}])
    suite.write_rows(source / 'gold.jsonl', [{'question_id': 'q', 'answer': 'Đáp án', 'relevant_articles': []}])
    suite.write_rows(tmp_path / 'general_qa.jsonl', [{'id': 'q', 'status': 'completed', 'answer': 'Trả lời'}])
    suite.write_rows(tmp_path / 'general_qa_extraction.jsonl', [])
    monkeypatch.setattr(judge, 'ALQAC', source)
    monkeypatch.setattr(judge, 'client_and_model', lambda: (object(), 'fake-judge'))
    seen = []

    def complete(client, model, payload, instruction):
        seen.append((payload, instruction))
        return {'answer_matches_reference': False, 'citation_correct': None,
                'supported_by_actual_context': None, 'reference_disputed': False, 'reason': 'Thiếu ý'}, 1

    monkeypatch.setattr(judge, 'complete', complete)
    judge.citations(tmp_path, 'general_qa', rubrics={'q': {'required_points': ['ý bắt buộc']}})
    assert seen[0][0]['frozen_rubric']['required_points'] == ['ý bắt buộc']
    assert 'TẤT CẢ' in seen[0][1]
    (tmp_path / 'general_qa_judge.jsonl').unlink()
    judge.citations(tmp_path, 'general_qa')
    assert 'frozen_rubric' not in seen[1][0]


def test_frozen_dataset_tampering_is_rejected(tmp_path, monkeypatch):
    target = tmp_path / 'copied_dataset'
    shutil.copytree(suite.DATASET, target, ignore=shutil.ignore_patterns('__pycache__'))
    monkeypatch.setattr(suite, 'DATASET', target)
    assert suite.check()['questions'] == 100
    # A source change may leave the question schema and labels intact; the lock must still catch it.
    source = target / 'sources/labor.pdf'
    source.write_bytes(source.read_bytes() + b'changed')
    with pytest.raises(AssertionError, match='Frozen files changed'):
        suite.check()
