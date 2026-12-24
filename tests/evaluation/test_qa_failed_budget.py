import json
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from evaluation.qa_failed_budget import (
    MODEL, PRICE, BudgetStop, UsageLedger, approved_plan, sha, token_cost, write,
)


def payload(**kwargs):
    return {"model": MODEL, "messages": [{"role": "user", "content": "fixture"}], "max_tokens": 100, "reasoning_effort": "none", **kwargs}


def receipt(**kwargs):
    return {"model": MODEL, "usage_reported": True, "input_tokens": 10000, "output_tokens": 1000,
            "cached_input_tokens": 2000, "reasoning_tokens": 500, **kwargs}


def test_prices_cached_input_once_and_applies_request_floor():
    assert token_cost(PRICE, 1000000, 1000000, 200000) == Decimal("1482.6")
    assert token_cost(PRICE, 1, 1) == Decimal("3")
    with pytest.raises(ValueError):
        token_cost(PRICE, 10, 1, 11)


def test_meter_reserves_before_dispatch_logs_once_and_accounts_each_step(tmp_path):
    ledger = UsageLedger(tmp_path, PRICE, 5000, 4)
    ledger.case_id = "LD-TL-08"
    for stage in ("qa.plan", "qa.generate", "qa.checker"):
        ledger.before_request(payload(max_tokens=32768), stage)
        ledger.record(receipt())
    events = [json.loads(line) for line in (tmp_path / "usage.jsonl").read_text().splitlines()]
    assert [row["kind"] for row in events] == ["reservation", "usage"] * 3
    cost = token_cost(PRICE, 10000, 1000, 2000)
    assert ledger.spent == 3 * cost
    assert set(ledger.summary()["by_step"]) == {"qa.plan", "qa.generate", "qa.checker"}
    assert events[1]["provider_billed_cost_vnd"] is None
    assert events[1]["token_priced_cost_vnd"] == str(cost)


@pytest.mark.parametrize("kind", ["budget", "model", "request_count", "pending"])
def test_guard_stops_before_any_additional_dispatch(tmp_path, kind):
    ledger = UsageLedger(tmp_path, PRICE, 1 if kind == "budget" else 5000, 0 if kind == "request_count" else 4)
    if kind == "pending":
        ledger.before_request(payload(), "qa.plan")
    with pytest.raises(BudgetStop):
        ledger.before_request(payload(model="another-model") if kind == "model" else payload(), "qa.generate")
    assert ledger.stopped
    assert ledger.count == (1 if kind == "pending" else 0)


@pytest.mark.parametrize("failed", [True, False])
def test_unknown_usage_halts_and_does_not_report_zero_cost(tmp_path, failed):
    ledger = UsageLedger(tmp_path, PRICE, 5000, 5)
    ledger.before_request(payload(), "qa.checker")
    ledger.record({"failed": failed, "usage_reported": False, "http_status": 402 if failed else None})
    row = json.loads((tmp_path / "usage.jsonl").read_text().splitlines()[-1])
    assert row["token_priced_cost_vnd"] is None and row["cost_kind"] == "unknown"
    with pytest.raises(BudgetStop):
        ledger.before_request(payload(), "qa.generate")
    assert ledger.count == 1


def test_uncapped_generation_is_reserved_without_altering_its_options(tmp_path):
    ledger = UsageLedger(tmp_path, PRICE, 5000, 5)
    request = {"model": MODEL, "messages": [], "reasoning_effort": "low", "stream": True}
    ledger.before_request(request, "qa.generate")
    assert next(iter(ledger.pending.values()))["output_reservation_tokens"] == 1048576
    assert "max_tokens" not in request and request["reasoning_effort"] == "low"


def test_reasoning_is_reserved_beyond_the_gateway_visible_output_cap(tmp_path):
    ledger = UsageLedger(tmp_path, PRICE, 5000, 5)
    request = payload(max_tokens=8192, reasoning_effort='low')
    _, outputs, reserve = ledger.reservation(request)
    assert outputs == 1048576
    assert reserve >= token_cost(PRICE, 4460, 13259)
    assert request['max_tokens'] == 8192
    request.pop('reasoning_effort')
    assert ledger.reservation(request)[1] == 1048576
    assert ledger.reservation(payload(max_tokens=32768))[1] == 32768


def test_concurrent_checker_receipts_match_context_even_when_completed_out_of_order(tmp_path):
    ledger = UsageLedger(tmp_path, PRICE, 5000, 5)
    facts = {"trace_id": "trace", "parent_stage": "qa.checker.facts", "stage": "llm.invoke"}
    legal = {**facts, "parent_stage": "qa.checker.legal"}
    ledger.before_request(payload(max_tokens=32768), "llm.invoke", facts)
    ledger.before_request(payload(max_tokens=32768), "llm.invoke", legal)
    ledger.record(receipt(input_tokens=20000, **legal))
    assert len(ledger.pending) == 1
    ledger.record(receipt(**facts))
    assert not ledger.pending and not ledger.stopped
    events = [json.loads(line) for line in (tmp_path / "usage.jsonl").read_text().splitlines()]
    assert [row['request'] for row in events if row['kind'] == 'usage'] == [2, 1]
    assert ledger.spent == token_cost(PRICE, 20000, 1000, 2000) + token_cost(PRICE, 10000, 1000, 2000)


def test_concurrent_reservations_cannot_exceed_the_total_budget(tmp_path):
    ledger = UsageLedger(tmp_path, PRICE, 5, 5)
    facts = {"trace_id": "trace", "parent_stage": "qa.checker.facts", "stage": "llm.invoke"}
    legal = {**facts, "parent_stage": "qa.checker.legal"}
    ledger.before_request(payload(), "llm.invoke", facts)
    with pytest.raises(BudgetStop, match="reserve"):
        ledger.before_request(payload(), "llm.invoke", legal)
    ledger.record({"failed": True, "error_type": "BudgetStop", **legal})
    assert len(ledger.pending) == 1
    ledger.record(receipt(input_tokens=1, output_tokens=1, cached_input_tokens=0, **facts))
    assert not ledger.pending and ledger.spent == 3


def test_unmatched_real_usage_stops_without_consuming_another_request(tmp_path):
    ledger = UsageLedger(tmp_path, PRICE, 5000, 5)
    facts = {"trace_id": "trace", "parent_stage": "qa.checker.facts", "stage": "llm.invoke"}
    ledger.before_request(payload(), "llm.invoke", facts)
    ledger.record(receipt(**{**facts, "parent_stage": "qa.checker.legal"}))
    assert len(ledger.pending) == 1 and ledger.stopped


def test_locally_blocked_callback_cannot_consume_a_pending_call_in_the_same_context(tmp_path):
    ledger = UsageLedger(tmp_path, PRICE, 5000, 5)
    ledger.before_request(payload(), 'qa.plan')
    with pytest.raises(BudgetStop):
        ledger.before_request(payload(), 'qa.plan')
    ledger.record({'failed': True, 'error_type': 'BudgetStop'})
    assert len(ledger.pending) == 1
    ledger.record(receipt(input_tokens=1, output_tokens=1, cached_input_tokens=0))
    assert not ledger.pending and ledger.spent == 3


@pytest.mark.asyncio
async def test_real_model_callbacks_keep_parallel_checker_contexts(monkeypatch, tmp_path):
    import asyncio
    import httpx
    from pydantic import SecretStr
    from app.agents.llm_client import VilaoChatModel
    from app.core.logging import diagnostic_context_fields, diagnostic_stage
    from app.core.usage import UsageCallback, track_usage

    ledger = UsageLedger(tmp_path, PRICE, 5000, 5)
    original = VilaoChatModel._payload
    both_started = asyncio.Event()
    started = []

    def guarded(model, messages, stop, **kwargs):
        result = original(model, messages, stop, **kwargs)
        context = diagnostic_context_fields()
        ledger.before_request(result, context.get('stage'), context)
        return result

    async def post(client, url, **kwargs):
        started.append(kwargs['json'])
        if len(started) == 2:
            both_started.set()
        await asyncio.wait_for(both_started.wait(), 2)
        return httpx.Response(200, request=httpx.Request('POST', url), json={
            'model': MODEL, 'choices': [{'message': {'content': 'fixture'}, 'finish_reason': 'stop'}],
            'usage': {'prompt_tokens': 10, 'completion_tokens': 2, 'total_tokens': 12}})

    monkeypatch.setattr(VilaoChatModel, '_payload', guarded)
    monkeypatch.setattr(httpx.AsyncClient, 'post', post)
    model = VilaoChatModel(model=MODEL, api_key=SecretStr('fixture'))

    async def invoke(branch):
        with diagnostic_stage(branch), diagnostic_stage('llm.invoke'):
            await model.ainvoke('fixture', config={'callbacks': [UsageCallback(MODEL)]}, max_tokens=32768)

    with track_usage(on_request=ledger.record):
        await asyncio.gather(invoke('qa.checker.facts'), invoke('qa.checker.legal'))
    assert ledger.count == 2 and not ledger.pending and not ledger.stopped
    assert ledger.spent == 6


def test_exact_plan_approval_is_required_and_cannot_be_replayed(tmp_path):
    write(tmp_path / "PLAN.json", {"count": 1, "question_ids": ["failed-1"], "model": MODEL,
                                   "budget_limit_vnd": "5000", "grading_copies": {},
                                   "price": {"verified_date": datetime.now(timezone.utc).date().isoformat()}})
    with pytest.raises(ValueError, match="approval"):
        approved_plan(tmp_path)
    write(tmp_path / "APPROVAL.json", {"approved": True, "plan_sha256": "wrong", "budget_limit_vnd": "5000"})
    with pytest.raises(ValueError, match="Explicit approval"):
        approved_plan(tmp_path)
    write(tmp_path / "SNAPSHOT.json", {})
    (tmp_path / "selected_inputs.jsonl").write_text('{"id":"failed-1"}\n')
    plan = json.loads((tmp_path / "PLAN.json").read_text())
    plan.update(snapshot_sha256=sha(tmp_path / "SNAPSHOT.json"), inputs_sha256=sha(tmp_path / "selected_inputs.jsonl"))
    write(tmp_path / "PLAN.json", plan)
    write(tmp_path / "APPROVAL.json", {"approved": True, "plan_sha256": sha(tmp_path / "PLAN.json"), "budget_limit_vnd": "5000"})
    assert approved_plan(tmp_path)["count"] == 1
    (tmp_path / "usage.jsonl").touch()
    with pytest.raises(ValueError, match="replayed"):
        approved_plan(tmp_path)


@pytest.mark.parametrize("target", ["append", "write"])
def test_receipt_write_failure_blocks_further_requests(tmp_path, monkeypatch, target):
    from evaluation import qa_failed_budget as module
    ledger = UsageLedger(tmp_path, PRICE, 5000, 4)
    ledger.before_request(payload(), "qa.generate")
    monkeypatch.setattr(module, target, lambda *args: (_ for _ in ()).throw(OSError("fixture full disk")))
    with pytest.raises(OSError):
        ledger.record(receipt())
    with pytest.raises(BudgetStop):
        ledger.before_request(payload(), "qa.checker")
    assert ledger.count == 1


def test_full_run_needs_explicit_mode_and_both_frozen_datasets(tmp_path):
    items = [{"id": f"fixture-{i}", "question": f"Question {i}"} for i in range(200)]
    for folder, subset in (("external/alqac2024", items[:100]), ("labor_qa_alqac_20261215", items[100:])):
        path = tmp_path / "source/evaluation" / folder / "inputs.jsonl"
        path.parent.mkdir(parents=True)
        path.write_text("".join(json.dumps(item) + "\n" for item in subset))
    write(tmp_path / "SNAPSHOT.json", {})
    selected = tmp_path / "selected_inputs.jsonl"
    selected.write_text("".join(json.dumps(item) + "\n" for item in items))
    plan = dict(scope="full_200", count=200, question_ids=[r["id"] for r in items], model=MODEL,
                budget_limit_vnd="10000", grading_copies={}, snapshot_sha256=sha(tmp_path / "SNAPSHOT.json"),
                inputs_sha256=sha(selected), price={"verified_date": datetime.now(timezone.utc).date().isoformat()})
    write(tmp_path / "PLAN.json", plan)
    write(tmp_path / "APPROVAL.json", dict(approved=True, plan_sha256=sha(tmp_path / "PLAN.json"), budget_limit_vnd="10000"))
    with pytest.raises(ValueError, match="scope"):
        approved_plan(tmp_path)
    assert approved_plan(tmp_path, full_dataset=True)["count"] == 200
    items[-1]["question"] = "Tampered"
    frozen = tmp_path / "source/evaluation/labor_qa_alqac_20261215/inputs.jsonl"
    frozen.write_text("".join(json.dumps(item) + "\n" for item in items[100:]))
    with pytest.raises(ValueError, match="complete frozen"):
        approved_plan(tmp_path, full_dataset=True)
