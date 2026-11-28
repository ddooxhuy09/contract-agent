"""contract_eval_v2: sau khi hội đồng 3 phòng gán nhãn, quarantine ca lệch, kiểm parser, đóng băng (SHA-256).

    CONTRACT_EVAL_DATA=evaluation/contract_eval_v2 python -m evaluation.contract_eval_v1.ai_panel merge
    CONTRACT_EVAL_DATA=evaluation/contract_eval_v2 python -m evaluation.contract_eval_v2.freeze
    CONTRACT_EVAL_DATA=evaluation/contract_eval_v2 python -m evaluation.contract_eval_v2.freeze --check

Quy tắc (DECISIONS.md): ca gốc vào bộ chính thức chỉ khi nhãn đa số hội đồng trùng nhãn dựng.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

from evaluation.contract_eval_v1.build import ROOT, jl_read, jl_write
from evaluation.contract_eval_v1.verify import contract_text, coverage, parser_clauses, sha

HERE = Path(__file__).resolve().parent
PANEL = ROOT / "evaluation_results" / "ai_panel_contract_eval_v2"
FILES = ["cases.jsonl", "gold.jsonl", "inputs_no_gold.jsonl", "split.json", "quarantine.jsonl", "verification.jsonl",
         "verification_stats.json"]


def main() -> None:
    cases = jl_read(HERE / "cases.jsonl")
    merged = {r["base_case_id"]: r for r in jl_read(PANEL / "merged.jsonl")}
    pm = json.loads((PANEL / "metrics.json").read_text(encoding="utf-8"))
    bad_units = sorted(b for b, r in merged.items() if not r["agrees_with_gold"])
    quar = [{"id": c["id"], "base_case_id": c["base_case_id"], "layer": "panel",
             "reason": f"hội đồng {merged[c['base_case_id']]['panel_label']} ≠ nhãn dựng {merged[c['base_case_id']]['gold_label']}"}
            for c in cases if c["base_case_id"] in bad_units]
    parser_ok, checked, ver, seen = 0, 0, [], {}
    for c in cases:
        flags = []
        if c["gold_clause_text"] and c["gold_clause_ids"]:
            key = c["base_case_id"]
            if key not in seen:
                cl = parser_clauses(contract_text(c["contract_path"]))
                seg = cl.get(c["gold_clause_ids"][0], "")
                seen[key] = bool(seg) and coverage(c["gold_clause_text"], seg) >= 0.8
                checked += 1
                parser_ok += seen[key]
            if not seen[key]:
                flags.append("parser_mismatch")
        ver.append({"id": c["id"], "checks": {"panel": "fail" if c["base_case_id"] in bad_units else "pass"},
                    "flags": flags, "reasons": []})
    jl_write(HERE / "quarantine.jsonl", quar)
    jl_write(HERE / "verification.jsonl", ver)
    stats = {"method": "ai_panel", "details": "evaluation_results/ai_panel_contract_eval_v2/ (merged.jsonl, metrics.json)",
             "n_cases": len(cases), "n_base_units": len({c["base_case_id"] for c in cases}),
             "n_quarantine": len(quar), "n_quarantine_base_units": len(bad_units),
             "quarantine_by_layer": {"panel": len(quar)}, "quarantine_base_units": bad_units,
             "parser_checked": checked, "parser_ok": parser_ok,
             "panel": {"n_base_cases": pm["n_base_cases"], "fleiss_kappa": pm["inter_room"]["fleiss_kappa"],
                       "unanimous": pm["inter_room"]["unanimous"], "agree": pm["panel_vs_gold"]["agree"],
                       "kappa": pm["panel_vs_gold"]["kappa"]}}
    (HERE / "verification_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    contracts = sorted(p.relative_to(HERE).as_posix() for p in (HERE / "contracts").glob("*.txt"))
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    (HERE / "FROZEN.json").write_text(json.dumps(
        {"files": {f: sha(HERE / f) for f in FILES + contracts}, "commit_at_freeze": commit,
         "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "n_cases": len(cases), "n_quarantine": len(quar)},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"quarantine {len(bad_units)} base units ({len(quar)} cases); parser {parser_ok}/{checked}; frozen {len(FILES) + len(contracts)} files")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    if ap.parse_args().check:
        from evaluation.contract_eval_v1.verify import check_frozen
        print("FROZEN ok", check_frozen()["frozen_at"])
    else:
        main()
