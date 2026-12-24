import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize('coverage, expected', [
    ({'L1.1': 'covered', 'L1.2': 'covered', 'L2.1': 'uncovered',
      'L2.2': 'irrelevant', 'L2.3': 'irrelevant'}, 5),
    ([], None),
])
def test_checker_script_counts_classified_parts_instead_of_group_names(coverage, expected):
    source = Path(__file__).resolve().parents[2] / 'scripts/verify_checker_latency_live.py'
    spec = importlib.util.spec_from_file_location('checker_metric_test', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    callback = module.VerdictMetrics()
    provisions = {key: {'source_id': key.split('.')[0]} for key in ('L1.1', 'L1.2', 'L2.1', 'L2.2', 'L2.3')}
    callback.on_chat_model_start({}, [[SimpleNamespace(content='<data>' + json.dumps({
        'provisions': provisions}) + '</data>')]], run_id='legal')
    message = SimpleNamespace(content=json.dumps({'supported': True, 'in_scope': True,
                                                  'provision_checks': coverage}),
                              response_metadata={}, usage_metadata={})
    callback.on_llm_end(SimpleNamespace(generations=[[SimpleNamespace(message=message)]]), run_id='legal')
    assert callback.metrics['returned_provisions'] == expected


@pytest.mark.parametrize('facts_first', [True, False])
def test_parallel_checker_callbacks_keep_both_results(facts_first):
    source = Path(__file__).resolve().parents[2] / 'scripts/verify_checker_latency_live.py'
    spec = importlib.util.spec_from_file_location('parallel_checker_metrics', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    callback = module.VerdictMetrics()
    verdicts = [{'statement_checks': {'A1': {'status': 'supported', 'basis': 'Nguồn dữ kiện.'}}, 'issues': []},
                {'supported': True, 'in_scope': True, 'provision_checks': {
                    'L1.1': 'covered'}}]
    for verdict in verdicts if facts_first else reversed(verdicts):
        run_id = 'legal' if 'supported' in verdict else 'facts'
        if run_id == 'legal':
            callback.on_chat_model_start({}, [[SimpleNamespace(content='<data>' + json.dumps({
                'provisions': {'L1.1': {'source_id': 'L1'}}}) + '</data>')]], run_id=run_id)
        message = SimpleNamespace(content=json.dumps(verdict),
                                  response_metadata={'finish_reason': 'stop'}, usage_metadata={})
        callback.on_llm_end(SimpleNamespace(generations=[[SimpleNamespace(message=message)]]), run_id=run_id)
    assert callback.metrics['verdict_parsed'] is True
    assert callback.metrics['fact_verdict_parsed'] is True
    assert callback.metrics['returned_provisions'] == 1
