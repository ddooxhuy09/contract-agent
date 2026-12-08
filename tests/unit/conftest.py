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
