from pathlib import Path

from evaluation.defense_focus import select_input_rows


def test_focus_filters_only_neutral_input_without_modifying_other_files():
    neutral=Path('inputs.jsonl');output=Path('predictions.jsonl')
    records=[{'id':'a'},{'id':'b'}]
    original=lambda path:records
    assert select_input_rows(neutral,original,neutral,{'b'})==[{'id':'b'}]
    assert select_input_rows(output,original,neutral,{'b'}) is records
    assert records==[{'id':'a'},{'id':'b'}]
