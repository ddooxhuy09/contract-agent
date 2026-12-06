import pytest

from evaluation.compare_three_runs import compare_groups


def record(uid='x', **changes):
    return {'stage':'workflow','id':uid,'question':'Question','gold':'Đúng',
            'prediction':None,'outcome':'unresolved','correct':False,'answer':'Original',**changes}


def test_comparison_requires_identical_questions_labels_and_ids():
    for changes in [{'question':'Different'}, {'gold':'Sai'}, {'id':'other'}, {'text':'Changed contract facts'}]:
        with pytest.raises(AssertionError):
            compare_groups([record()], [record(**changes)])
    with pytest.raises(AssertionError):
        compare_groups([record(),record()], [record(),record()])


def test_correct_fixes_and_regressions_are_both_retained():
    before=[record('fixed'),record('regressed',prediction='Đúng',outcome='correct',correct=True)]
    after=[record('fixed',prediction='Đúng',outcome='correct',correct=True),record('regressed')]
    result=compare_groups(before,after)
    assert [r['change'] for r in result]==['fixed','regressed']
    assert result[0]['before_answer']=='Original'


def test_windows_baseline_manifest_resolves_in_container(tmp_path, monkeypatch):
    from evaluation import compare_three_runs as report
    monkeypatch.setattr(report, 'ROOT', tmp_path)
    assert report.manifest_path(r'D:\contract-agent\evaluation\frozen.jsonl') == tmp_path / 'evaluation/frozen.jsonl'
    local = tmp_path / 'existing.json'
    local.write_text('{}', encoding='utf-8')
    assert report.manifest_path(str(local)) == local