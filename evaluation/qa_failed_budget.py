"""Prepare a priced failed-case plan offline; paid execution requires separate approval."""
from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import math
import os
import shutil
import threading
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = "chib/deepseek-v4.1-flash"
DEFAULT_OUT = ROOT / "outputs/qa_failed_budget_20261222"
BASE = ROOT / "outputs/qa200_20261222_r8"
SCORED = ROOT / "outputs/qa200_20261222_r7"
PRICE = {
    "model": MODEL, "currency": "VND", "input_per_million": "304",
    "output_per_million": "1215", "cached_input_per_million": "122", "minimum_per_request": "3",
    "source": "https://vilao.ai/vi/model/chib/deepseek-v4.1-flash",
    "verified_date": "2026-12-22", "uncapped_output_reservation_tokens": 1048576,
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def append(path, value):
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(value, ensure_ascii=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def token_cost(price, inputs, outputs, cached=0):
    if any(not isinstance(n, int) or isinstance(n, bool) or n < 0 for n in (inputs, outputs, cached)) or cached > inputs:
        raise ValueError("Invalid token counts")
    amount = (Decimal(inputs - cached) * Decimal(price["input_per_million"])
              + Decimal(cached) * Decimal(price["cached_input_per_million"])
              + Decimal(outputs) * Decimal(price["output_per_million"])) / 1000000
    return max(Decimal(price["minimum_per_request"]), amount)


class BudgetStop(RuntimeError):
    pass


class UsageLedger:
    """Match concurrent diagnostic contexts and reserve every in-flight dispatch."""

    def __init__(self, output, price, budget, max_requests):
        self.output, self.price = output, price
        self.budget = Decimal(str(budget))
        if not self.budget.is_finite() or self.budget <= 0:
            raise ValueError("Budget must be positive and finite")
        self.max_requests = max_requests
        self.case_id = ""
        self.count = 0
        self.spent = Decimal(0)
        self.pending = {}
        self.stopped = ""
        self.steps = defaultdict(lambda: {"requests": 0, "input_tokens": 0, "output_tokens": 0,
                                          "cached_input_tokens": 0, "cost_vnd": "0", "unknown_cost_requests": 0})
        self._lock = threading.Lock()

    def reservation(self, payload):
        inputs = len(json.dumps(payload.get("messages", []), ensure_ascii=False).encode("utf-8")) + 1024
        outputs = payload.get("max_tokens") or self.price["uncapped_output_reservation_tokens"]
        # The gateway can report reasoning beyond max_tokens; this was observed in a real receipt.
        if payload.get("reasoning_effort") != "none":
            outputs = max(outputs, self.price["uncapped_output_reservation_tokens"])
        return inputs, outputs, token_cost(self.price, inputs, outputs)

    def before_request(self, payload, stage, context=None, *, case_id=None):
        with self._lock:
            key = tuple((context or {}).get(field) for field in ("trace_id", "parent_stage", "stage"))
            reason = self.stopped
            if not reason and key in self.pending:
                reason = "Previous request in this diagnostic context has no usage receipt"
            if not reason and payload.get("model") != self.price["model"]:
                reason = "Model differs from approved model"
            if not reason and self.count >= self.max_requests:
                reason = "Approved request count reached"
            if reason:
                self.stopped = reason
                raise BudgetStop(reason)
            # Byte count is a conservative planning proxy, not the provider's tokenizer.
            inputs, outputs, reserve = self.reservation(payload)
            held = sum((Decimal(item["reserved_vnd"]) for item in self.pending.values()), Decimal(0))
            if self.spent + held + reserve > self.budget:
                self.stopped = "Remaining budget cannot reserve the next request"
                raise BudgetStop(self.stopped)
            self.count += 1
            pending = {"id": self.case_id if case_id is None else case_id, "request": self.count, "stage": stage or "unknown",
                       "requested_model": self.price["model"], "reserved_vnd": str(reserve),
                       "input_byte_proxy": inputs, "output_reservation_tokens": outputs,
                       **{field: (context or {}).get(field) for field in ("trace_id", "parent_stage")}}
            self.pending[key] = pending
            append(self.output / "usage.jsonl", {"kind": "reservation", **pending})

    def record(self, event):
        with self._lock:
            # BudgetStop originates before HTTP dispatch, even when its context matches an in-flight call.
            if event.get("failed") and event.get("error_type") == "BudgetStop":
                return
            key = tuple(event.get(field) for field in ("trace_id", "parent_stage", "stage"))
            if (None, None, None) in self.pending:
                key = (None, None, None)
            if key not in self.pending:
                self.stopped = "Usage receipt has no matching reserved diagnostic context"
                append(self.output / "usage.jsonl", {"kind": "unmatched_usage", **event})
                return
            pending = self.pending.pop(key)
            cost = None
            try:
                if not event.get("failed") and event.get("usage_reported"):
                    cost = token_cost(self.price, event["input_tokens"], event["output_tokens"],
                                      event.get("cached_input_tokens") or 0)
                else:
                    self.stopped = "Provider failed or omitted usage; manual review required"
                if cost is not None and cost > Decimal(pending["reserved_vnd"]):
                    self.stopped = "Observed token price exceeded the reservation"
                append(self.output / "usage.jsonl", {
                    "kind": "usage", **event, **pending, "currency": self.price["currency"],
                    "token_priced_cost_vnd": str(cost) if cost is not None else None,
                    "cost_kind": "published_rate_estimate" if cost is not None else "unknown",
                    "provider_billed_cost_vnd": None,
                    "price_source": self.price["source"], "price_verified_date": self.price["verified_date"],
                    "cache_policy": "reported_cache_read" if event.get("cached_input_tokens") is not None else "uncached_rate_when_unknown",
                })
            except Exception:
                self.stopped = "Usage logging or token validation failed"
                raise
            self.spent += cost if cost is not None else Decimal(pending["reserved_vnd"])
            entry = self.steps[pending["stage"]]
            entry["requests"] += 1
            for key in ("input_tokens", "output_tokens", "cached_input_tokens"):
                entry[key] += event.get(key) or 0
            entry["cost_vnd"] = str(Decimal(entry["cost_vnd"]) + (cost or Decimal(0)))
            entry["unknown_cost_requests"] += cost is None
            try:
                write(self.output / "usage_summary.json", self.summary())
            except Exception:
                self.stopped = "Usage summary could not be persisted"
                raise

    def summary(self):
        return {"requests": self.count, "budget_vnd": str(self.budget),
                "spent_or_reserved_unknown_vnd": str(self.spent), "stopped": self.stopped,
                "by_step": dict(self.steps), "price": self.price}


class RequestGate:
    """Wait for concurrent reservations to settle instead of weakening the budget cap."""

    def __init__(self, ledger):
        self.ledger = ledger
        self._condition = threading.Condition()

    def acquire(self, payload, context, case_id):
        _, _, reserve = self.ledger.reservation(payload)
        with self._condition:
            while True:
                with self.ledger._lock:
                    pending = list(self.ledger.pending.values())
                    held = sum((Decimal(item["reserved_vnd"]) for item in pending), Decimal(0))
                    ready = self.ledger.spent + held + reserve <= self.ledger.budget
                    stopped = bool(self.ledger.stopped)
                if ready or not pending or stopped:
                    self.ledger.before_request(payload, context.get("stage"), context, case_id=case_id)
                    return
                self._condition.wait(.2)

    def record(self, event):
        try:
            self.ledger.record(event)
        finally:
            with self._condition:
                self._condition.notify_all()


def prepare(output=DEFAULT_OUT):
    output.mkdir(parents=True, exist_ok=True)
    if (output / "usage.jsonl").exists() or (output / "APPROVAL.json").exists():
        raise ValueError("Do not overwrite an approved or executed plan")
    meta = read(BASE / "SNAPSHOT.json")
    assert all(sha(BASE / "source" / path) == digest for path, digest in meta["hashes"].items())
    assert all(sha(ROOT / path) == digest for path, digest in meta["grading_files"].items())
    failed = set()
    for name in ("alqac", "labor"):
        with (SCORED / (name + ".csv")).open(encoding="utf-8-sig") as stream:
            failed.update(row["id"] for row in csv.DictReader(stream) if row["correct"] != "True")
    inputs = [row for path in ("evaluation/external/alqac2024/inputs.jsonl", "evaluation/labor_qa_alqac_20261215/inputs.jsonl")
              for row in rows(BASE / "source" / path) if row["id"] in failed]
    assert len(inputs) == len(failed) == 19
    shutil.copytree(BASE / "source", output / "source", dirs_exist_ok=True)
    for path in ("app/core/usage.py", "app/core/logging.py", "evaluation/qa_failed_budget.py"):
        shutil.copyfile(ROOT / path, output / "source" / path)
        meta["hashes"][path] = sha(output / "source" / path)
    write(output / "SNAPSHOT.json", meta)
    selected = output / "selected_inputs.jsonl"
    selected.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in inputs), encoding="utf-8")
    grading = output / "grading"
    grading.mkdir(exist_ok=True)
    grading_copies = {}
    for path, digest in meta["grading_files"].items():
        name = Path(path).parent.name + "_" + Path(path).name
        shutil.copyfile(ROOT / path, grading / name)
        grading_copies["grading/" + name] = digest
    history = {row["id"]: row for row in rows(SCORED / "general_qa.jsonl")}
    estimates = []
    by_step = defaultdict(lambda: {"normal_vnd": Decimal(0), "repair_vnd": Decimal(0)})
    for question in inputs:
        old = history[question["id"]]
        context_bytes = len(old["legal_context"].encode("utf-8"))
        draft_bytes = len(old["answer"].encode("utf-8"))
        steps = {"qa.plan": (len(question["question"].encode("utf-8")) + 12000, 1024),
                 "qa.generate": (context_bytes + 20000, 8192),
                 "qa.checker": (context_bytes * 2 + draft_bytes + 20000, 4096)}
        normal = sum(token_cost(PRICE, math.ceil(b / 3), n) for b, n in steps.values())
        repaired = token_cost(PRICE, steps["qa.plan"][0], 1024) + sum(
            2 * token_cost(PRICE, b, n * 2) for stage, (b, n) in steps.items() if stage != "qa.plan")
        for stage, (size, outputs) in steps.items():
            by_step[stage]["normal_vnd"] += token_cost(PRICE, math.ceil(size / 3), outputs)
            by_step[stage]["repair_vnd"] += (1 if stage == "qa.plan" else 2) * token_cost(
                PRICE, size, outputs if stage == "qa.plan" else outputs * 2)
        estimates.append({"id": question["id"], "normal_forecast_vnd": str(normal),
                          "repair_forecast_vnd": str(repaired), "step_assumptions": steps})
    plan = {"model": MODEL, "selection": "Only incorrect cases from last complete scored r7; 402-only failures are not added",
            "question_ids": [row["id"] for row in inputs], "count": len(inputs), "parallelism": 1,
            "config": read(BASE / "RUN_LOCK.json")["config"], "price": PRICE,
            "budget_limit_vnd": "5000", "max_api_requests": 133,
            "normal_forecast_vnd": str(sum(Decimal(row["normal_forecast_vnd"]) for row in estimates)),
            "repair_forecast_vnd": str(sum(Decimal(row["repair_forecast_vnd"]) for row in estimates)),
            "forecast_by_step": {stage: {key: str(value) for key, value in amounts.items()} for stage, amounts in by_step.items()},
            "estimate_limit": "Offline byte/token and output-length assumptions, no provider invoice or paid calibration",
            "snapshot_sha256": sha(output / "SNAPSHOT.json"), "inputs_sha256": sha(selected),
            "grading_files": meta["grading_files"], "grading_copies": grading_copies, "cases": estimates,
            "base_snapshot_sha256": sha(BASE / "SNAPSHOT.json"), "approved": False}
    write(output / "PLAN.json", plan)
    print(json.dumps({key: plan[key] for key in ("count", "model", "normal_forecast_vnd", "repair_forecast_vnd", "budget_limit_vnd")}, ensure_ascii=False))


def approved_plan(output, *, full_dataset=False):
    plan_path = output / "PLAN.json"
    plan = read(plan_path)
    if not (output / "APPROVAL.json").exists():
        raise ValueError("User approval is required before any API call")
    approval = read(output / "APPROVAL.json")
    if approval != {"approved": True, "plan_sha256": sha(plan_path), "budget_limit_vnd": plan["budget_limit_vnd"]}:
        raise ValueError("Explicit approval for this exact plan and budget is required")
    if datetime.now(timezone.utc).date().isoformat() != plan["price"]["verified_date"]:
        raise ValueError("Refresh the public price quote and seek approval for the updated plan")
    scope_valid = (plan.get("scope") == "full_200" and plan["count"] == 200) if full_dataset else 0 < plan["count"] < 200
    if plan["count"] != len(plan["question_ids"]) or not scope_valid or plan["model"] != MODEL:
        raise ValueError("Invalid approved run scope")
    if sha(output / "SNAPSHOT.json") != plan["snapshot_sha256"] or sha(output / "selected_inputs.jsonl") != plan["inputs_sha256"]:
        raise ValueError("Approved files changed")
    selected = rows(output / "selected_inputs.jsonl")
    if [row.get("id") for row in selected] != plan["question_ids"]:
        raise ValueError("Selected questions differ from approved failed cases")
    if full_dataset:
        frozen = [row for path in ("evaluation/external/alqac2024/inputs.jsonl",
                                  "evaluation/labor_qa_alqac_20261215/inputs.jsonl")
                  for row in rows(output / "source" / path)]
        if len(frozen) != 200 or len({row["id"] for row in frozen}) != 200 or {row["id"]: row for row in selected} != {row["id"]: row for row in frozen}:
            raise ValueError("Full run must contain both complete frozen datasets")
    if any(sha(output / path) != digest for path, digest in plan["grading_copies"].items()):
        raise ValueError("Gold or rubric changed")
    if (output / "usage.jsonl").exists() or (output / "general_qa.jsonl").exists():
        raise ValueError("An executed plan cannot be replayed without a new approval")
    return plan


async def execute(output, *, full_dataset=False):
    # Validate approval before importing clients, building a container, or doing any network work.
    plan = approved_plan(output, full_dataset=full_dataset)
    from app.core.logging import diagnostic_context_fields
    from app.core.settings import get_settings
    from app.core.usage import track_usage
    from app.agents import llm_client, qa_agent as qa
    from evaluation import dual_benchmark as bench
    from langgraph.checkpoint.memory import MemorySaver

    if os.environ.get("CONTRACTLENS_EVAL_ISOLATED") != "1" or ROOT != Path("/snapshot"):
        raise ValueError("Use the isolated snapshot Docker worker")
    for path, digest in read(output / "SNAPSHOT.json")["hashes"].items():
        if sha(ROOT / path) != digest:
            raise ValueError("Source changed: " + path)
    settings = get_settings()
    if any(getattr(settings, key) != value for key, value in plan["config"].items()):
        raise ValueError("Model or benchmark configuration changed")
    ledger = UsageLedger(output, plan["price"], plan["budget_limit_vnd"], plan["max_api_requests"])
    original_payload = llm_client.VilaoChatModel._payload

    def guarded_payload(model, messages, stop, **kwargs):
        payload = original_payload(model, messages, stop, **kwargs)
        context = diagnostic_context_fields()
        ledger.before_request(payload, context.get("stage"), context)
        return payload

    llm_client.VilaoChatModel._payload = guarded_payload
    try:
        bench.bind()
        async def no_load(*args, **kwargs):
            return ""
        async def no_save(*args, **kwargs):
            return None
        qa.load_qa_memory, qa.save_qa_memory = no_load, no_save
        graph = qa._graph_builder.compile(checkpointer=MemorySaver())
        for question in rows(output / "selected_inputs.jsonl"):
            if ledger.stopped:
                break
            ledger.case_id = question["id"]
            started = time.monotonic()
            row = {"id": question["id"], "stage": "general_qa", "started": datetime.now(timezone.utc).isoformat()}
            try:
                with track_usage(on_request=ledger.record):
                    state = await asyncio.wait_for(graph.ainvoke(
                        qa._qa_input(question["question"], "evaluation-no-contract-" + uuid.uuid4().hex,
                                     settings.llm_provider, question["as_of_date"]),
                        config={"recursion_limit": 40, "configurable": {"thread_id": uuid.uuid4().hex}}), timeout=600)
                row.update(status="completed", answer=state["messages"][-1].content,
                           legal_context=state.get("_legal_context", ""), legal_evidence=state.get("_legal_evidence", []),
                           generation_valid=state.get("_parse_ok", False), needs_clarification=state.get("needs_clarification", False),
                           checker_feedback=state.get("_answer_feedback", ""),
                           attempts=state.get("generate_attempts"))
            except Exception as error:
                row.update(status="failed", error_type=type(error).__name__, generation_valid=False)
                ledger.stopped = ledger.stopped or "Question interrupted; review usage before continuing"
            if ledger.pending:
                ledger.stopped = "Missing callback receipt; review reserved cost"
            row["seconds"] = round(time.monotonic() - started, 3)
            row["budget_interrupted"] = bool(ledger.stopped)
            append(output / "general_qa.jsonl", row)
            write(output / "usage_summary.json", ledger.summary())
    finally:
        llm_client.VilaoChatModel._payload = original_payload
    results = rows(output / "general_qa.jsonl") if (output / "general_qa.jsonl").exists() else []
    write(output / "STATUS.json", {"complete": len(results) == plan["count"] and not ledger.stopped,
                                  "count": len(results), "planned": plan["count"], "stopped": ledger.stopped,
                                  "plan_sha256": sha(output / "PLAN.json")})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run"))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--full-dataset", action="store_true", help="Requires an approved full_200 plan, never used by failed-only prepare")
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.output)
    else:
        asyncio.run(execute(args.output, full_dataset=args.full_dataset))


if __name__ == "__main__":
    main()
