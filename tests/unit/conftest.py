import pytest


@pytest.fixture(autouse=True)
def stub_qa_grounding_check(monkeypatch):
    """Graph tests fake generation; the evidence verifier has dedicated tests."""
    from app.agents import qa_agent

    async def supported(*args):
        return ''

    monkeypatch.setattr(qa_agent, '_grounding_feedback', supported)


@pytest.fixture(autouse=True)
def stub_qa_insurance_evidence(monkeypatch):
    """Existing graph fixtures provide their own evidence; contribution lookup is tested separately."""
    from app.agents import qa_agent
    monkeypatch.setattr(qa_agent, 'augment_insurance_evidence', lambda docs, *args: docs)


@pytest.fixture(autouse=True)
def stub_general_qa_planner(monkeypatch):
    """Existing graph tests fake retrieval; do not add a real provider call to them."""
    from app.agents import qa_agent
    monkeypatch.setattr(qa_agent, '_general_legal_query', lambda *args: {})
    monkeypatch.setattr(qa_agent, 'retrieve_general_legal', lambda *args, **kwargs: [])


@pytest.fixture(autouse=True)
def stub_general_qa_ranker(monkeypatch):
    """Retrieval fixtures must never introduce a paid source-selection request."""
    from app.agents import qa_agent
    monkeypatch.setattr(qa_agent, '_rank_general_legal_sources', lambda docs, *args: docs)


@pytest.fixture
def stub_deterministic_checks(monkeypatch):
    """Isolate workflow tests from the deterministic pre-pass.

    `_deterministic_node` imports these checkers lazily; they query Postgres via
    labor_code_resolver and add their own risks. They have dedicated tests, so
    graph-flow tests stub them out.
    """
    import app.agents.labor_completeness as completeness
    import app.agents.labor_red_flags as red_flags
    import app.agents.preamble_citations as preamble

    monkeypatch.setattr(red_flags, "check_labor_red_flags", lambda *a, **k: [])
    monkeypatch.setattr(completeness, "check_labor_completeness", lambda *a, **k: [])
    monkeypatch.setattr(preamble, "check_preamble_citations", lambda *a, **k: [])


@pytest.fixture
def coverage_partition():
    """Build canonical checker test data from semantic relevance/coverage cases."""
    def build(rows):
        if not isinstance(rows, list) or any(
            not isinstance(row, dict) or not isinstance(row.get('relevant'), bool)
            or not isinstance(row.get('covered'), bool) for row in rows
        ):
            return rows
        groups = {'covered': [], 'uncovered': [], 'irrelevant': []}
        for row in rows:
            group = 'irrelevant' if not row['relevant'] else 'covered' if row['covered'] else 'uncovered'
            groups[group].append([row.get('provision_id'), row.get('provision_id')])
        return groups
    return build


@pytest.fixture
def checker_review():
    """Complete per-sentence reviews for fixtures that independently test other checks."""
    import json

    def build(verdict, messages):
        if not isinstance(verdict, dict) or 'supported' not in verdict:
            return verdict
        if not messages[0].content.startswith('Kiểm tra căn cứ của bản nháp'):
            return verdict
        payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0])
        if 'statement_checks' in (payload.get('output_schema') or {}).get('properties', {}):
            verdict.setdefault('statement_checks', {key: 'supported' for key in payload['statements']
                                                     if key.startswith('A')})
        coverage = verdict.get('provision_checks')
        if isinstance(coverage, dict) and set(coverage) == {'covered', 'uncovered', 'irrelevant'}:
            from app.agents.qa_agent import _source_provision_ids
            parts = payload['provisions']
            sources = _source_provision_ids(parts)
            classified = {}
            for status, spans in coverage.items():
                if not isinstance(spans, list):
                    return verdict
                for span in spans:
                    pair = [span, span] if isinstance(span, str) else span
                    if (not isinstance(pair, list) or len(pair) != 2
                            or any(not isinstance(key, str) or key not in parts for key in pair)):
                        return verdict
                    start, end = pair
                    keys = sources[parts[start]['source_id']]
                    if end not in keys or keys.index(start) > keys.index(end):
                        return verdict
                    for key in keys[keys.index(start):keys.index(end) + 1]:
                        if key in classified:
                            return verdict
                        classified[key] = status
            # Invalid semantic fixtures stay invalid; never infer a missing classification.
            if set(classified) != set(parts):
                return verdict
            verdict['provision_checks'] = classified
        return verdict
    return build


@pytest.fixture(autouse=True)
def stub_qa_fact_scope_check(monkeypatch):
    """Legal-checker fixtures isolate the independent fact/scope check; it has dedicated tests."""
    from app.agents import qa_agent

    async def supported(*args):
        return ''

    monkeypatch.setattr(qa_agent, '_fact_scope_feedback', supported)
