"""Freeze the current backend and both complete datasets, then propose a budget offline."""
import argparse
import json
import shutil
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from evaluation.qa_failed_budget import MODEL, PRICE, ROOT, read, rows, sha, write

OUTPUT = ROOT / "outputs/qa200_latest_20261222"
BASE = ROOT / "outputs/qa_failed11_20261222"
PREVIOUS = ROOT / "outputs/qa_failed_budget_20261222"


def prepare(output):
    output.mkdir(parents=True, exist_ok=True)
    if (output / "APPROVAL.json").exists() or (output / "usage.jsonl").exists():
        raise ValueError("Do not replace an approved or executed plan")
    metadata = read(BASE / "SNAPSHOT.json")
    assert all(sha(ROOT / path) == digest for path, digest in metadata["grading_files"].items())
    shutil.copytree(BASE / "source", output / "source", dirs_exist_ok=True)
    # Snapshot every current backend module, including uncommitted changes, without secrets/data.
    for path in (ROOT / "app").rglob("*.py"):
        relative = path.relative_to(ROOT)
        target = output / "source" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        metadata["hashes"][relative.as_posix()] = sha(target)
    for path in ("evaluation/qa_failed_budget.py", "evaluation/qa_full_budget.py"):
        shutil.copyfile(ROOT / path, output / "source" / path)
        metadata["hashes"][path] = sha(output / "source" / path)
    for relative in list(metadata["hashes"]):
        if not relative.startswith("app/") and (ROOT / relative).is_file():
            shutil.copyfile(ROOT / relative, output / "source" / relative)
    metadata["hashes"] = {path: sha(output / "source" / path) for path in metadata["hashes"]}
    write(output / "SNAPSHOT.json", metadata)
    shutil.copytree(BASE / "grading", output / "grading", dirs_exist_ok=True)
    datasets = [rows(output / "source" / path) for path in (
        "evaluation/external/alqac2024/inputs.jsonl", "evaluation/labor_qa_alqac_20261215/inputs.jsonl")]
    assert all(len(items) == 100 for items in datasets)
    inputs = [item for pair in zip(*datasets, strict=True) for item in pair]
    assert len({item["id"] for item in inputs}) == 200
    (output / "selected_inputs.jsonl").write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in inputs), encoding="utf-8")
    measured = []
    for folder in (BASE, PREVIOUS):
        events = [row for row in rows(folder / "usage.jsonl") if row["kind"] == "usage"]
        cases = rows(folder / "general_qa.jsonl")
        assert all(row["token_priced_cost_vnd"] is not None for row in events)
        measured.append(sum(Decimal(row["token_priced_cost_vnd"]) for row in events) / len(cases) * 200)
    normal = max(measured)
    config = read(BASE / "PLAN.json")["config"]
    # Current code exposes these settings; match the efforts used by the previous frozen runs.
    config.update(vilao_qa_planner_reasoning_effort="provider_default", vilao_qa_generation_reasoning_effort="low")
    plan = dict(scope="full_200", count=200, question_ids=[item["id"] for item in inputs], model=MODEL,
                selection="Both original frozen sets, 100 ALQAC and 100 labor; fresh output for every question",
                config=config, parallelism=1, price=PRICE, budget_limit_vnd="10000", max_api_requests=1400,
                normal_forecast_vnd=str(normal), repair_forecast_vnd=str(normal * 2),
                estimate_limit="Projection from measured 19-case and 11-case costs, upper scenario 2x; not a provider invoice guarantee",
                snapshot_sha256=sha(output / "SNAPSHOT.json"), inputs_sha256=sha(output / "selected_inputs.jsonl"),
                grading_files=metadata["grading_files"], grading_copies=read(BASE / "PLAN.json")["grading_copies"],
                gold_in_prompt=False, fresh_thread=True, long_term_memory=False, approved=False,
                prepared_utc=datetime.now(timezone.utc).isoformat(),
                report_metrics=["accuracy", "precision", "recall", "f1", "document source metrics without URL", "BERTScore"],
                publication="Update public authored labor dataset card and result CSVs, preserve history; no ALQAC originals uploaded")
    write(output / "PLAN.json", plan)
    print(json.dumps({key: plan[key] for key in ("count", "normal_forecast_vnd", "repair_forecast_vnd", "budget_limit_vnd")}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    prepare(parser.parse_args().output)
