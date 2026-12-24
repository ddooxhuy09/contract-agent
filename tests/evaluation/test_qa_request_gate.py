import json
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Event

from evaluation.qa_failed_budget import MODEL, PRICE, RequestGate, UsageLedger


def test_gate_waits_for_receipts_and_keeps_case_ids_separate(tmp_path):
    ledger = UsageLedger(tmp_path, PRICE, 50, 10)
    gate = RequestGate(ledger)
    payload = {'model': MODEL, 'messages': [], 'max_tokens': 32768, 'reasoning_effort': 'none'}
    first = {'trace_id': 'one', 'parent_stage': 'qa.generate', 'stage': 'llm.invoke'}
    second = {**first, 'trace_id': 'two'}
    gate.acquire(payload, first, 'case-one')
    started = Event()

    def acquire():
        started.set()
        gate.acquire(payload, second, 'case-two')

    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(acquire)
        assert started.wait(2)
        assert ledger.count == 1
        gate.record({'usage_reported': True, 'input_tokens': 1, 'output_tokens': 1, **first})
        future.result(timeout=2)
    assert ledger.count == 2 and len(ledger.pending) == 1
    gate.record({'usage_reported': True, 'input_tokens': 1, 'output_tokens': 1, **second})
    assert not ledger.pending and not ledger.stopped and ledger.spent == Decimal(6)
    events = [json.loads(line) for line in (tmp_path / 'usage.jsonl').read_text().splitlines()]
    assert [row['id'] for row in events if row['kind'] == 'reservation'] == ['case-one', 'case-two']
    assert [row['id'] for row in events if row['kind'] == 'usage'] == ['case-one', 'case-two']
