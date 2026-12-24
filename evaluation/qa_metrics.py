"""Re-score the two complete QA runs offline. Run from the repository root."""

import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from statistics import mean

ALQAC = Path("evaluation/external/alqac2024")
LABOR = Path("evaluation/labor_qa_alqac_20261215")
V6 = Path("outputs/defense_eval_20261207_v6/full/original")
RUN05 = Path("outputs/labor_qa_alqac_20261215_run05")
OUT = Path("outputs/qa_metrics_20261221")
CLASSES = {"Đúng/Sai": ("Đúng", "Sai"), "Trắc nghiệm": ("A", "B", "C", "D")}
ESSAY = "Tự luận"

# The archived ALQAC gold uses titles, while ContractLens logs document numbers.
DOC = {
    "Luật Viên chức": "58/2010/QH12",
    "Luật Hôn nhân và gia đình": "52/2014/QH13",
    "Bộ luật dân sự": "91/2015/QH13",
    "Luật Du lịch": "09/2017/QH14",
    "Luật Giáo dục": "43/2019/QH14",
    "Luật Phòng, chống ma túy": "73/2021/QH14",
    "Luật Thanh niên": "57/2020/QH14",
    "Luật Trọng tài thương mại": "54/2010/QH12",
    "Luật Bảo vệ môi trường": "72/2020/QH14",
    "Luật Điện ảnh": "05/2022/QH15",
    "Luật Tiếp cận thông tin": "104/2016/QH13",
    "Hiến pháp": "Hiến pháp",
    "Bộ luật Lao động số 45/2019/QH14 (đã sửa đổi)": "45/2019/QH14",
    "Luật Bảo hiểm xã hội số 41/2024/QH15 (đã sửa đổi)": "41/2024/QH15",
    "Luật Bảo hiểm y tế số 25/2008/QH12 (đã sửa đổi)": "25/2008/QH12",
    "Luật Việc làm số 74/2025/QH15": "74/2025/QH15",
}
CONSOLIDATED = {
    "18/VBHN-VPQH": "45/2019/QH14",
    "19/VBHN-VPQH": "41/2024/QH15",
    "40/VBHN-VPQH": "25/2008/QH12",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def index(path, key="id"):
    records = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        row = json.loads(line)
        if row[key] in records:
            raise ValueError(f"Duplicate {row[key]} in {path}")
        records[row[key]] = row
    return records


def scores(hits, predicted, gold):
    return {
        "precision": hits / predicted if predicted else 0,
        "recall": hits / gold if gold else 0,
        "f1": 2 * hits / (predicted + gold) if predicted + gold else 0,
        "f2": 5 * hits / (predicted + 4 * gold) if predicted + gold else 0,
    }


def classification(rows, labels):
    counts = Counter((r["gold"], r["prediction"]) for r in rows)
    per_class = {}
    for label in labels:
        tp = counts[label, label]
        support = sum(r["gold"] == label for r in rows)
        predicted = sum(r["prediction"] == label for r in rows)
        per_class[label] = {
            "support": support,
            "tp": tp,
            "fp": predicted - tp,
            "fn": support - tp,
            **scores(tp, predicted, support),
        }
    return {
        "n": len(rows),
        "correct": sum(counts[x, x] for x in labels),
        "unresolved": sum(not r["prediction"] for r in rows),
        "per_class": per_class,
        "macro": {
            k: mean(v[k] for v in per_class.values())
            for k in ("precision", "recall", "f1")
        },
        "confusion": {
            x: {y or "unresolved": counts[x, y] for y in (*labels, "")} for x in labels
        },
    }


def unigrams(text):
    return Counter(
        re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text).casefold())
    )


def document_key(value):
    """Match document numbers and the title aliases used by both QA sets."""
    text = " ".join(unicodedata.normalize("NFC", value).split())
    if not text or "://" in text:
        raise ValueError("Expected a document number or title")
    for title, code in DOC.items():
        if text.casefold() in (title.casefold(), title.split(" số ")[0].casefold()):
            return code
    number = re.sub(r"^luật số ", "", text, flags=re.I).upper()
    return CONSOLIDATED.get(number, number)


def article_key(item):
    doc = document_key(item.get("doc_number") or item["law_id"])
    number = item["article"]
    if not number:
        match = re.search(r"(?:^|\.)D(\d+\w*)(?:\.|$)", item["path"])
        # Keep unidentifiable evidence in the denominator as a miss.
        number = match[1] if match else "?" + item["path"]
    return f"{doc}#{number}"


def answer_parts(text, evidence):
    """Separate the QA prose from ContractLens's rendered source cards."""
    body, heading, appendix = text.partition("## Nguồn pháp luật đối chiếu")
    cards = re.findall(
        r"(?m)^\*\*Nguồn (\d+) — (?:Điểm [^·\n]+ · )?(?:Khoản [^·\n]+ · )?"
        r"(?:Điều (\d+\w*) · )?([^*\n]+)\*\*",
        appendix,
    )
    if heading and (not cards or len(cards) != appendix.count("**Nguồn ")):
        raise ValueError("Unrecognized source card format")
    displayed = set()
    for ordinal, article, doc in cards:
        if not 1 <= int(ordinal) <= len(evidence):
            raise ValueError(f"Invalid source index {ordinal}")
        item = evidence[int(ordinal) - 1]
        key = article_key(item)
        if document_key(doc) != key.split("#", 1)[0] or (
            article and article != key.split("#", 1)[1]
        ):
            raise ValueError(f"Source card disagrees with evidence at {ordinal}")
        displayed.add(key)
    return body, displayed


def answer_prose(body):
    text = re.sub(r"\[Đối chiếu nguồn \d+\]\(https?://[^\s)]+\)", " ", body)
    text = re.sub(r"\[([^\]]+)\]\(https?://[^\s)]+\)", r"\1", text)
    return re.sub(r"https?://\S+", " ", text).strip()


def document_metrics(retrieved, displayed, expected):
    gold = {a.split("#", 1)[0] for a in expected}
    result = {"gold_docs": len(gold)}
    for name, articles in (("retrieved", retrieved), ("displayed", displayed)):
        docs = {a.split("#", 1)[0] for a in articles}
        result[f"{name}_docs"] = len(docs)
        result[f"{name}_doc_hits"] = len(docs & gold)
    return result


def rescore(dataset, run):
    labor = dataset == LABOR
    raw = dataset if labor else dataset / "raw"
    inputs = index(dataset / "inputs.jsonl")
    gold = index(dataset / "gold.jsonl", "question_id")
    answers = index(run / "general_qa.jsonl")
    labels = index(run / "general_qa_extraction.jsonl")
    judge = index(run / "general_qa_judge.jsonl")
    essays = {k for k, v in gold.items() if v["question_type"] == ESSAY}
    lock = read(run / "RUN_LOCK.json")
    if labor:
        audit = read(run / "MANUAL_REVIEW.json")
        rubric = index(dataset / "rubrics.jsonl")
        if (
            sha(dataset / "FROZEN.json") != lock["dataset_frozen_sha256"]
            or sha(run / "general_qa.jsonl") != audit["raw_sha256"]
            or set(rubric) != essays
            or set(audit["essays"]) != essays
        ):
            raise ValueError("Labor audit does not match snapshot")
        for name, digest in read(dataset / "FROZEN.json")["files"].items():
            if sha(dataset / name) != digest:
                raise ValueError(f"Frozen file changed: {name}")
    else:
        if (
            sha(dataset / "inputs.jsonl")
            != lock["inputs"][(dataset / "inputs.jsonl").as_posix()]
        ):
            raise ValueError("ALQAC inputs changed")
        for name, digest in read(dataset / "MANIFEST.json")["files"].items():
            if sha(raw / name) != digest:
                raise ValueError(f"ALQAC file changed: {name}")
    if (
        len(inputs) != 100
        or not (inputs.keys() == gold.keys() == answers.keys() == labels.keys())
        or judge.keys()
        != (gold.keys() if labor and not lock.get("essays_only") else essays)
        or list(gold.values()) != read(raw / "private_test_GOLD.json")
        or Counter(x["question_type"] for x in gold.values())
        != {"Đúng/Sai": 48, "Trắc nghiệm": 43, ESSAY: 9}
    ):
        raise ValueError("Incomplete or inconsistent QA snapshot")

    rows = []
    for key, ref in gold.items():
        result, ext = answers[key], labels[key]
        kind = ref["question_type"]
        question = "\n".join(
            [ref["text"]] + [f"{k}. {v}" for k, v in ref.get("choices", {}).items()]
        )
        if inputs[key]["question"] != question or inputs[key]["question_type"] != kind:
            raise ValueError(f"Question mismatch: {key}")
        valid = (
            result["status"] == "completed"
            and result["generation_valid"]
            and not result["needs_clarification"]
        )
        raw_text = result["answer"] if valid else ""
        text, displayed = answer_parts(raw_text, result["legal_evidence"])
        predicted = {article_key(e) for e in result["legal_evidence"]}
        expected = {
            f"{document_key(e['law_id'])}#{e['article_id']}"
            for e in ref["relevant_articles"]
        }
        row = dict(
            id=key,
            question_type=kind,
            gold="",
            prediction="",
            correct=False,
            generation_valid=result["generation_valid"],
            clarification=result["needs_clarification"],
            method="",
            auto_essay="",
            points_met="",
            points_total="",
            **document_metrics(predicted, displayed, expected),
            retrieved=len(predicted),
            relevant=len(expected),
            hits=len(predicted & expected),
            retrieved_ids="|".join(sorted(predicted)),
            relevant_ids="|".join(sorted(expected)),
            displayed=len(displayed),
            displayed_hits=len(displayed & expected),
            displayed_ids="|".join(sorted(displayed)),
        )
        if kind in CLASSES:
            label = (ext["label"] or "") if valid else ""
            if ref["answer"] not in CLASSES[kind] or (
                label
                and (
                    label not in CLASSES[kind]
                    or not ext["quote"]
                    or ext["quote"] not in text
                )
            ):
                raise ValueError(f"Invalid label or unsupported quote: {key}")
            row.update(
                gold=ref["answer"],
                prediction=label,
                correct=label == ref["answer"],
                method=ext["method"],
            )
        else:
            passed = bool(valid and judge[key]["answer_matches_reference"] is True)
            row.update(
                auto_essay=passed,
                correct=passed,
                method="semantic_judge",
            )
            if labor:
                review = audit["essays"][key]
                points = review["required_points"]
                if [p["point"] for p in points] != rubric[key][
                    "required_points"
                ] or any(
                    p["met"] and (not p["quote"] or p["quote"] not in text)
                    for p in points
                ):
                    raise ValueError(f"Rubric or quote mismatch: {key}")
                met = sum(p["met"] for p in points)
                row.update(
                    points_met=met,
                    points_total=len(points),
                    method="rubric_audit",
                    correct=bool(
                        valid
                        and met == len(points)
                        and not review["material_contradiction"]
                    ),
                )
        rows.append(row)
    return rows


def summarize(rows):
    essays = [r for r in rows if r["question_type"] == ESSAY]

    def macro(hits, count, gold="relevant"):
        metrics = [scores(r[hits], r[count], r[gold]) for r in rows]
        return {k: mean(x[k] for x in metrics) for k in metrics[0]}

    return {
        "n": len(rows),
        "correct": sum(r["correct"] for r in rows),
        "accuracy": mean(r["correct"] for r in rows),
        "closed": {
            k: classification([r for r in rows if r["question_type"] == k], labels)
            for k, labels in CLASSES.items()
        },
        "essay": {
            "n": len(essays),
            "correct": sum(r["correct"] for r in essays),
            "automatic": sum(r["auto_essay"] for r in essays),
        },
        "retrieved_documents_macro": macro(
            "retrieved_doc_hits", "retrieved_docs", "gold_docs"
        ),
        "displayed_documents_macro": macro(
            "displayed_doc_hits", "displayed_docs", "gold_docs"
        ),
        "correct_with_all_documents_displayed": sum(
            r["correct"] and r["displayed_doc_hits"] == r["gold_docs"] for r in rows
        ),
        "retrieval_macro": macro("hits", "retrieved"),
        "displayed_macro": macro("displayed_hits", "displayed"),
        "correct_with_all_references_displayed": sum(
            r["correct"] and r["displayed_hits"] == r["relevant"] for r in rows
        ),
    }


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, dataset, run in [("alqac_v6", ALQAC, V6), ("labor_run05", LABOR, RUN05)]:
        rows = rescore(dataset, run)
        summary = summarize(rows)
        files = [
            dataset / "inputs.jsonl",
            dataset / "gold.jsonl",
            run / "RUN_LOCK.json",
            run / "general_qa.jsonl",
            run / "general_qa_extraction.jsonl",
            run / "general_qa_judge.jsonl",
        ]
        if dataset == LABOR:
            files.extend([dataset / "rubrics.jsonl", run / "MANUAL_REVIEW.json"])
        summary["sha256"] = {p.as_posix(): sha(p) for p in files}
        (OUT / f"{name}.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        with (OUT / f"{name}.csv").open(
            "w", newline="", encoding="utf-8-sig"
        ) as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        print(name, summary["correct"], "/", len(rows))
