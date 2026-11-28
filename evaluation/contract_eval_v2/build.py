"""contract_eval_v2: dựng bộ test mới từ hợp đồng nền + biến thể do người viết độc lập soạn (source/).

    python -m evaluation.contract_eval_v2.build    # cần Postgres (map căn cứ luật); ghi contracts/, cases.jsonl, gold, split

Cùng schema với contract_eval_v1 để dùng lại run.py/score.py (đặt CONTRACT_EVAL_DATA=evaluation/contract_eval_v2).
Toàn bộ là test. Xem DECISIONS.md.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from evaluation.contract_eval_v1.build import (INPUT_FIELDS, LABOR, ROOT, clause_title, jl_read, jl_write, map_refs,
                                               parse_legal_basis, rel)

HERE = Path(__file__).resolve().parent
SRC = HERE / "source"
CONTRACTS = HERE / "contracts"
TEMPLATES = {
    "T1": "Điều {n} của hợp đồng có trái quy định pháp luật lao động không?",
    "T2": "Điều khoản về {topic} trong hợp đồng cần đối chiếu với điều luật nào?",
    "T3": "Hợp đồng này có điều khoản nào trái quy định pháp luật lao động không?",
}
KEYS = ["id", "source_set", "base_case_id", "template", "rule_id", "contract_path", "contract_type", "question",
        "gold_clause_ids", "gold_clause_text", "gold_label", "gold_red_flags", "gold_legal_refs", "unmapped_refs",
        "gold_key_facts", "as_of_date", "transaction_date", "difficulty", "phrasing_type"]


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s).replace("\r\n", "\n")


def replace_article(contract: str, n: int, new_text: str) -> str:
    """Thay toàn văn `Điều n.` (tới dòng `Điều n+1.` hoặc hết văn bản)."""
    m = re.search(rf"(?m)^Điều {n}\.[^\n]*\n", contract)
    if not m:
        raise SystemExit(f"không thấy Điều {n}")
    nxt = re.search(r"(?m)^Điều \d+\.", contract[m.end():])
    end = m.end() + nxt.start() if nxt else len(contract)
    tail = "\n\n" if nxt else "\n"
    return contract[:m.start()] + new_text.strip() + tail + contract[end:].lstrip("\n")


def main() -> None:
    bases = {b: nfc((SRC / f"base_{b}.txt").read_text(encoding="utf-8")) for b in "ABC"}
    variants = [{k: nfc(v) if isinstance(v, str) else v for k, v in x.items()} for x in jl_read(SRC / "variants.jsonl")]
    CONTRACTS.mkdir(exist_ok=True)
    cases = []
    for b, text in bases.items():
        path = CONTRACTS / f"BASE-{b}.txt"
        path.write_text(text, encoding="utf-8", newline="\n")
        cases.append({"id": f"BASE-{b}-T3", "source_set": "v2_base", "base_case_id": f"BASE-{b}", "template": "T3",
                      "rule_id": None, "contract_path": rel(path), "contract_type": LABOR, "question": TEMPLATES["T3"],
                      "gold_clause_ids": [], "gold_clause_text": "", "gold_label": "compliant", "gold_red_flags": [],
                      "gold_legal_refs": [], "gold_key_facts": ["không có điều khoản trái quy định pháp luật lao động"],
                      "as_of_date": None, "transaction_date": None, "difficulty": "hard", "phrasing_type": "base"})
    for v in variants:
        n, viol, vid = int(v["slot"]), v["label"] == "violation", v["variant_id"]
        if not v["clause_text"].startswith(f"Điều {n}."):
            raise SystemExit(f"{vid}: clause_text không bắt đầu bằng 'Điều {n}.'")
        path = CONTRACTS / f"{vid}.txt"
        path.write_text(replace_article(bases[v["base"]], n, v["clause_text"]), encoding="utf-8", newline="\n")
        refs = parse_legal_basis(v["legal_basis"])
        if not refs:
            raise SystemExit(f"{vid}: legal_basis không đọc được")
        arts = ", ".join(f"Điều {a}" for a in sorted({r["article"] for r in refs}))
        concl = f"Điều {n} {'trái/vi phạm' if viol else 'không trái (hợp lệ với)'} quy định pháp luật lao động"
        base = {"base_case_id": vid, "source_set": f"v2_{v['family']}", "rule_id": v["rule_id"], "contract_path": rel(path),
                "contract_type": LABOR, "gold_clause_text": v["clause_text"], "gold_red_flags": [v["rule_id"]] if viol else [],
                "as_of_date": None, "transaction_date": None,
                "difficulty": {"V1": "easy", "V2": "medium"}.get(v["kind"], "hard"), "phrasing_type": v["kind"]}
        topic = v.get("topic") or clause_title(v["clause_text"]).lower()
        for t, tpl in TEMPLATES.items():
            row = {**base, "id": f"{vid}-{t}", "template": t, "question": tpl.format(n=n, topic=topic), "gold_label": v["label"]}
            if t == "T1":
                row.update(gold_clause_ids=[str(n)], gold_legal_refs=refs, gold_key_facts=[concl, f"căn cứ {arts} BLLĐ 2019"])
            elif t == "T2":
                row.update(gold_clause_ids=[str(n)], gold_legal_refs=refs, gold_key_facts=[f"đối chiếu {arts}"], gold_label="n/a")
            else:
                row.update(gold_clause_ids=[str(n)] if viol else [], gold_legal_refs=refs if viol else [],
                           gold_key_facts=[concl] if viol else ["không có điều khoản trái quy định pháp luật lao động"])
            cases.append(row)
    map_refs(cases)
    cases = [{k: c.get(k) for k in KEYS} for c in cases]
    jl_write(HERE / "cases.jsonl", cases)
    jl_write(HERE / "inputs_no_gold.jsonl", [{k: c[k] for k in INPUT_FIELDS} for c in cases])
    jl_write(HERE / "gold.jsonl", [{k: v for k, v in c.items() if k not in ("question", "contract_type")} for c in cases])
    units = sorted({c["base_case_id"] for c in cases})
    (HERE / "split.json").write_text(json.dumps({"unit": "base_case_id", "dev": [], "test": units}, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    print(f"cases={len(cases)} base_units={len(units)} unmapped={sum(bool(c['unmapped_refs']) for c in cases)} "
          f"-> {HERE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
