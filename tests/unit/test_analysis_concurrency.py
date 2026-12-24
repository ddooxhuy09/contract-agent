import asyncio
import threading
from collections import Counter

import pytest

from app.agents import workflow as wf
from app.agents.risk_flagger import JudgeUnparsable
from app.domain.revisions import revision_scope, selected_revision
from app.schemas.contract import Clause, ContractAnalysis, RiskItem


@pytest.mark.parametrize('failed_clause', [None, '3'])
def test_parallel_judges_keep_every_clause_result_and_request_context(monkeypatch, failed_clause):
    contract_id = 'parallel-analysis-fixture'
    version_id = 'fixture-version'
    provider = 'configured-provider'
    clauses = [Clause(clause_number=str(i), title=f'Mục {i}', summary=f'Nguyên văn riêng {i}.')
               for i in range(1, 7)]
    analysis = ContractAnalysis(contract_id=contract_id, clauses=clauses)
    monkeypatch.setattr(wf, 'parse_contract', lambda text, cid, model: analysis)
    gate = threading.Barrier(4, timeout=5)
    lock = threading.Lock()
    active = peak = 0
    calls = Counter()

    def evaluate(clause, model, **kwargs):
        nonlocal active, peak
        assert model == provider
        assert kwargs['contract_id'] == contract_id
        assert selected_revision(contract_id) == version_id
        assert clause.summary == f'Nguyên văn riêng {clause.clause_number}.'
        with lock:
            active += 1
            peak = max(peak, active)
            calls[clause.clause_number] += 1
            first_wave = sum(calls.values()) <= 4
        try:
            if first_wave:
                gate.wait()
            if clause.clause_number == failed_clause:
                raise JudgeUnparsable('Synthetic unusable verdict after its own review.')
            return RiskItem(clause_ref=f'Điều {clause.clause_number}', issue=clause.summary, severity='warning')
        finally:
            with lock:
                active -= 1

    monkeypatch.setattr(wf, 'evaluate_clause', evaluate)
    with revision_scope(contract_id, version_id):
        result, risks = asyncio.run(wf.run_analysis_workflow('Hợp đồng kiểm thử song song.', contract_id, provider))

    assert peak == 4
    assert active == 0
    assert calls == Counter({str(i): 1 for i in range(1, 7)})
    expected = {f'Điều {i}' for i in range(1, 7) if str(i) != failed_clause}
    assert len(risks) == len(expected)
    assert {risk.clause_ref for risk in risks} == expected
    assert all(risk.issue == f'Nguyên văn riêng {risk.clause_ref.split()[-1]}.' for risk in risks)
    assert result.coverage['da_kiem'] == len(expected)
    assert result.coverage['chua_kiem_chi_tiet'] == (
        [{'clause_ref': 'Điều 3', 'status': 'unparsable'}] if failed_clause else [])
