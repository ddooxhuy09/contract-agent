from evaluation.defense_round_report import paired_interval, stability


def group(correct=True):
    return [{'id':str(i),'pair_id':str(i//2),'correct':correct,
             'prediction':'Đúng' if correct else None} for i in range(48)]


def test_three_runs_are_reported_without_selecting_best():
    result=stability([group(True),group(False),group(True)])
    assert result['accuracies']==[1,0,1]
    assert result['mean_accuracy']==2/3
    assert result['min_accuracy']==0 and result['max_accuracy']==1
    assert result['cases_always_correct']==0 and result['cases_prediction_changed']==48


def test_bootstrap_groups_minimal_pairs_and_retains_regressions():
    before=[group(True) for _ in range(3)]
    after=[group(False) for _ in range(3)]
    result=paired_interval(before,after)
    assert result['mean_difference']==-1
    assert result['bootstrap_95_interval']==[-1,-1]
