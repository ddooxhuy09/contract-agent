from evaluation import defense_budget_report as report
from evaluation.dual_benchmark import append


def test_gate_carries_only_failed_case_progress_but_does_not_merge_final(tmp_path,monkeypatch):
    monkeypatch.setattr(report,'OUT',tmp_path)
    original=report.TARGETS
    monkeypatch.setattr(report,'TARGETS',{'VG071'})
    for number,answer,clarify in [(1,'Chưa đủ căn cứ',True),(2,'Kết luận: Đúng',False)]:
        folder=tmp_path/f'focus{number}/supplementary';folder.mkdir(parents=True)
        append(folder/'general_qa.jsonl',{'id':'VG071','status':'completed','answer':answer,'needs_clarification':clarify})
    gate=report.gate()
    assert gate['passed'] and len(gate['history'])==2
    assert gate['latest']['VG071']['round']=='focus2'
    assert gate['final_answers_must_be_generated_fresh']
    monkeypatch.setattr(report,'TARGETS',original)
