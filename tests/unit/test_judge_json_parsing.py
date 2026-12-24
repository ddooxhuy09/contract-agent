import json

from app.agents.json_parsing import parse_json_object


def test_unique_complete_verdict_after_separate_analysis_with_deep_findings():
    verdict = {"severity": "warning", "findings": [{"reason": 'Giữ nguyên {dữ kiện} và "câu trích".',
                "legal_citations": [{"evidence_path": "law.D1.K2"}]}]}
    raw = '```json\n{"comparison": {"facts": "đang đối chiếu"}}\n```\n' + json.dumps(verdict)
    assert parse_json_object(raw, required_keys=("severity",)) == verdict


def test_ambiguous_or_truncated_verdict_never_uses_an_inner_finding():
    assert parse_json_object('{"severity":"ok"}\n{"severity":"warning"}', required_keys=("severity",)) is None
    assert parse_json_object('{"findings":[{"severity":"warning"}]', required_keys=("severity",)) is None
    assert parse_json_object('{"comparison":{}}', required_keys=("severity",)) is None


def test_existing_default_parser_remains_compatible():
    assert parse_json_object('```json\n{"answer":"Có",}\n```') == {"answer": "Có"}


def test_outer_only_never_extracts_a_child_from_an_incomplete_verdict():
    raw = '{"in_scope":true,"legal_claims":[{"comparison":"đủ dữ kiện"}]'
    assert parse_json_object(raw, outer_only=True) is None
    assert parse_json_object(raw + '}', outer_only=True)['in_scope'] is True


def test_outer_only_preserves_complete_invalid_schema_for_diagnostics():
    assert parse_json_object('{"type":"json_object"}', outer_only=True) == {'type': 'json_object'}
    assert parse_json_object('{"in_scope":true}\n{"in_scope":false}', outer_only=True) is None
