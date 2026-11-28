"""contract_eval_v2: gộp 3 vòng rà soát chất lượng bộ test, tính lại chỉ số trên ca đạt, trích lỗi hệ thống để kiểm.

    python -m evaluation.contract_eval_v2.review merge     # R1/R2/R3.jsonl -> review_result.json (quy tắc trong DECISIONS.md)
    python -m evaluation.contract_eval_v2.review metrics   # chỉ số toàn bộ vs ca đạt (đọc per_case.csv của run v2)
    python -m evaluation.contract_eval_v2.review errors    # lỗi hệ thống trên ca đạt -> errors.jsonl (để kiểm lại)
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from evaluation.contract_eval_v1.build import ROOT, jl_read, jl_write

HERE = Path(__file__).resolve().parent
OUT = ROOT / "evaluation_results" / "review_contract_eval_v2"
RUN = ROOT / "evaluation_results" / "runs" / "contract_eval_v2_20261124"
ACTIONABLE = ("critical", "warning")


def units() -> list[str]:
    return [v["variant_id"] for v in jl_read(HERE / "source" / "variants.jsonl")] + ["BASE-A", "BASE-B", "BASE-C"]


def cmd_merge() -> None:
    ids = units()
    r = {k: {x["id"]: x for x in jl_read(OUT / f"{k}.jsonl")} for k in ("R1", "R2", "R3")}
    for k, rows in r.items():
        missing = set(ids) - set(rows)
        if missing:
            raise SystemExit(f"{k} thiếu {sorted(missing)}")
    result, reasons = {}, Counter()
    for i in ids:
        r1, r2, r3 = r["R1"][i], r["R2"][i], r["R3"][i]
        why = []
        if not r1.get("label_ok"):
            why.append("R1: nhãn sai")
        if r2.get("verdict") == "drop":
            why.append("R2: loại")
        if (r3.get("counter_strength") or 0) >= 2:
            why.append(f"R3: phản biện {r3.get('counter_strength')}")
        for w in why:
            reasons[w.split(":")[0]] += 1
        result[i] = {"keep": not why, "why": why, "basis_ok": bool(r1.get("basis_ok")), "r2_verdict": r2.get("verdict"),
                     "counter_strength": r3.get("counter_strength"), "r1_issues": r1.get("issues"), "r2_issues": r2.get("issues"),
                     "r3_counter": r3.get("counter_argument"), "r3_rebuttal": r3.get("rebuttal"), "correct_basis": r1.get("correct_basis")}
    summary = {"n": len(ids), "kept": sum(x["keep"] for x in result.values()),
               "contested": sorted(i for i, x in result.items() if not x["keep"]), "by_round": dict(reasons),
               "basis_wrong": sorted(i for i, x in result.items() if not x["basis_ok"]),
               "r2_verdicts": dict(Counter(x["r2_verdict"] for x in result.values())),
               "r3_strength": dict(Counter(str(x["counter_strength"]) for x in result.values()))}
    (OUT / "review_result.json").write_text(json.dumps({"summary": summary, "cases": result}, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


def per_case() -> list[dict]:
    with (RUN / "per_case.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    base_of = {c["id"]: c["base_case_id"] for c in jl_read(HERE / "cases.jsonl")}
    for x in rows:
        x["base"] = base_of.get(x["case_id"] or x["id"]) or (x["case_id"] or x["id"]).split("#")[0]
    return rows


def summary(sub: list[dict]) -> dict:
    det = [r for r in sub if r["kind"] == "detect"]
    tp = sum(r["y"] == "True" and r["p"] == "True" for r in det)
    fp = sum(r["y"] == "False" and r["p"] == "True" for r in det)
    pos, neg = sum(r["y"] == "True" for r in det), sum(r["y"] == "False" for r in det)
    p, rc = (tp / (tp + fp) if tp + fp else 0), (tp / pos if pos else 0)
    qa = [r for r in sub if r["kind"] == "qa" and r["judged"] == "True"]

    def avg(rows, key, div=1):
        vals = [float(r[key]) / div for r in rows if r[key] not in ("", None)]
        return round(sum(vals) / len(vals), 4) if vals else None

    out = {"detect_n": len(det), "tp": tp, "fp": fp, "fn": pos - tp, "precision": round(p, 4), "recall": round(rc, 4),
           "f1": round(2 * p * rc / (p + rc), 4) if p + rc else 0, "fp_rate_compliant": round(fp / neg, 4) if neg else None,
           "qa_n": len(qa), "qa_correctness_norm": avg(qa, "correctness", 2), "qa_conclusion_match": avg(qa, "conclusion_match")}
    for t in ("T1", "T2", "T3"):
        q = [r for r in qa if r["template"] == t]
        out[f"qa_{t}_correctness_norm"], out[f"qa_{t}_conclusion_match"] = avg(q, "correctness", 2), avg(q, "conclusion_match")
    return out


def cmd_metrics() -> None:
    res = json.loads((OUT / "review_result.json").read_text(encoding="utf-8"))["cases"]
    rows = per_case()
    kept = {i for i, x in res.items() if x["keep"]}
    out = {"run_dir": RUN.relative_to(ROOT).as_posix(), "all": summary(rows),
           "kept": summary([r for r in rows if r["base"] in kept]), "n_kept_base_cases": len(kept)}
    (OUT / "metrics_after_review.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


def cmd_errors() -> None:
    res = json.loads((OUT / "review_result.json").read_text(encoding="utf-8"))["cases"]
    kept = {i for i, x in res.items() if x["keep"]}
    gen = {g["id"]: g for g in jl_read(RUN / "generation.jsonl")}
    judge = {j["id"]: j for j in jl_read(RUN / "judge.jsonl")} if (RUN / "judge.jsonl").exists() else {}
    cases = {c["id"]: c for c in jl_read(HERE / "cases.jsonl")}
    var = {v["variant_id"]: v for v in jl_read(HERE / "source" / "variants.jsonl")}
    errs = []
    for r in per_case():
        if r["base"] not in kept or r["split"] != "test":
            continue
        if r["kind"] == "detect" and r["y"] != r["p"]:
            g = gen[r["id"]]
            errs.append({"err_id": r["id"], "kind": "detect", "type": "FN" if r["y"] == "True" else "FP", "base": r["base"],
                         "rule_id": r["rule_id"], "gold_label": r["gold"], "severity": g.get("severity"),
                         "finding_type": g.get("finding_type"), "system_title": g.get("title"), "system_issue": g.get("issue"),
                         "system_citations": g.get("citations"), "context_paths": g.get("context_paths"),
                         "error_layer": r["error_layer"], "variant": var.get(r["base"])})
        elif r["kind"] == "qa" and r["judged"] == "True" and r["template"] in ("T1", "T3") and r["conclusion_match"] not in ("", None) and float(r["conclusion_match"]) == 0:
            c, g = cases[r["id"]], gen[r["id"]]
            errs.append({"err_id": r["id"], "kind": "qa", "type": f"{r['template']}_wrong_conclusion", "base": r["base"],
                         "rule_id": c["rule_id"], "gold_label": c["gold_label"], "question": c["question"],
                         "parsed_conclusion": r["conclusion"], "answer": g.get("answer"),
                         "judge": {k: v for k, v in (judge.get(r["id"]) or {}).items() if k not in ("id",)},
                         "context_legal_paths": g.get("context_legal_paths"), "variant": var.get(r["base"])})
    jl_write(OUT / "errors.jsonl", errs)
    print(f"{len(errs)} errors:", dict(Counter(e["type"] for e in errs)))
    print("by rule:", dict(Counter(e["rule_id"] for e in errs).most_common()))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["merge", "metrics", "errors"])
    {"merge": cmd_merge, "metrics": cmd_metrics, "errors": cmd_errors}[ap.parse_args().cmd]()
