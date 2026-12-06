import csv
import json

import pytest

from evaluation.dual_report import checked_map, outcome, workflow_label, write_csv
from evaluation.temporal_audit import articles


def workflow(**extra):
    return {'status': 'completed', 'analysis': {'clauses': [{'clause_number': '2'}],
        'coverage': {'chua_kiem': 0}, 'legal_as_of': {'ngay_doi_chieu': '2026-01-15'}},
        'risks': [], **extra}


def test_no_grounding_warning_does_not_mean_a_violation():
    assert workflow_label(workflow()) == 'Đúng'
    risk = {'clause_ref': 'Điều 2', 'severity': 'warning',
            'title': 'Thiếu căn cứ pháp luật để đối chiếu', 'finding_type': None}
    assert workflow_label(workflow(risks=[risk])) is None
    risk['title'] = 'Căn cứ ngoài phạm vi đã đối chiếu'
    assert workflow_label(workflow(risks=[risk])) is None


def test_only_target_flags_count_and_date_must_match():
    risk = {'clause_ref': 'Điều 1', 'severity': 'critical', 'finding_type': 'vi_pham'}
    assert workflow_label(workflow(risks=[risk])) == 'Đúng'
    risk['clause_ref'] = 'Điều 2'
    assert workflow_label(workflow(risks=[risk])) == 'Sai'
    row = workflow()
    row['analysis']['legal_as_of']['ngay_doi_chieu'] = '2026-12-06'
    assert workflow_label(row) is None


def test_duplicate_or_missing_results_cannot_be_a_final_report(tmp_path):
    path = tmp_path / 'results.jsonl'
    path.write_text('\n'.join(json.dumps({'id': uid}) for uid in ['a', 'a']))
    with pytest.raises(AssertionError):
        checked_map(path, ['a', 'b'])
    path.write_text(json.dumps({'id': 'a'}))
    with pytest.raises(AssertionError):
        checked_map(path, ['a', 'b'])


def test_quoted_amendment_does_not_replace_the_actual_article():
    text = 'Điều 118. Báo cáo\nNội dung chính\nĐiều 119. Tiếp\nChú thích\nĐiều 118. Trích luật khác\n'
    assert 'Nội dung chính' in articles(text)['118']
    assert 'luật khác' not in articles(text)['118']
    assert 'Hội đồng' in articles('Điều 89\n1. Hội đồng quốc phòng\nĐiều 90\nNhiệm vụ')['89']


def test_csv_preserves_vietnamese_and_neutralizes_formulas(tmp_path):
    path = tmp_path / 'report.csv'
    write_csv(path, [{'answer': '=HYPERLINK("bad")', 'prediction': 'Đúng'}])
    with path.open(encoding='utf-8-sig', newline='') as handle:
        row = next(csv.DictReader(handle))
    assert row['answer'].startswith("'=") and row['prediction'] == 'Đúng'
    assert outcome(None, False) == 'unresolved'
    assert outcome('Sai', False) == 'wrong'
