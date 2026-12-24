import copy

import pytest

from app.agents.qa_agent import _decode_provision_checks, _ordered_provisions

PARTS = {'L1.1': {'source_id': 'L1'}, 'L1.2': {'source_id': 'L1'},
         'L2.1': {'source_id': 'L2'}, 'L1.1.lead': {'source_id': 'L1'}}


def test_shared_lead_keeps_its_own_required_classification():
    original = copy.deepcopy(PARTS)
    assert list(_ordered_provisions(PARTS)) == ['L1.1.lead', 'L1.1', 'L1.2', 'L2.1']
    coverage = {'L1.1': 'covered', 'L1.1.lead': 'uncovered',
                'L1.2': 'irrelevant', 'L2.1': 'irrelevant'}
    assert _decode_provision_checks(coverage, PARTS) == {
        'covered': ['L1.1'], 'uncovered': ['L1.1.lead'], 'irrelevant': ['L1.2', 'L2.1']}
    assert PARTS == original


@pytest.mark.parametrize('coverage', [None, [], {'L9.1': 'covered'}, {'L1.1': None},
    {'L1.1': True}, {'L1.1': []}, {'L1.1': 'maybe'},
    {'L1': [{'through': 'L1.2', 'status': 'covered'}]},
    {'covered': [['L1.1', 'L1.2']], 'uncovered': [], 'irrelevant': []}])
def test_unknown_ids_invalid_statuses_and_obsolete_formats_are_rejected(coverage):
    assert _decode_provision_checks(coverage, PARTS) is None


def test_missing_parts_stay_unclassified_and_fail_the_complete_partition_guard():
    result = _decode_provision_checks({'L1.1': 'covered'}, PARTS)
    assert result == {'covered': ['L1.1'], 'uncovered': [], 'irrelevant': []}
    assert set(key for values in result.values() for key in values) != set(PARTS)
