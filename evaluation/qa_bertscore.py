"""Optional offline mBERT scoring for the two frozen QA runs."""

import csv
import hashlib
from pathlib import Path
from statistics import mean

import torch
from bert_score import BERTScorer
from bert_score.utils import greedy_cos_idf

from evaluation.qa_metrics import (
    ALQAC,
    ESSAY,
    LABOR,
    OUT,
    RUN05,
    V6,
    answer_parts,
    answer_prose,
    index,
    rescore,
)

MODEL = Path("tmp/qa_mbert")
WEIGHTS = "876f584f15ebf14887dec17539c114bb99a032e96b9e72507a51c41e205337fc"


@torch.no_grad()
def chunked_embedding(scorer, ids, limit):
    # Diagnostic only. Encode non-overlapping windows and match all tokens once.
    parts = []
    for start in range(0, len(ids), limit):
        chunk = scorer._tokenizer.build_inputs_with_special_tokens(
            ids[start : start + limit]
        )
        emb = scorer._model(torch.tensor([chunk]))[0]
        # Retain only the first CLS and last SEP of the entire response.
        parts.append(
            emb[:, 1 if start else 0 : -1 if start + limit < len(ids) else None]
        )
    vectors = torch.cat(parts, dim=1)
    assert vectors.size(1) == len(ids) + 2
    mask = torch.ones(vectors.shape[:2], dtype=torch.long)
    weight = mask.float()
    weight[:, [0, -1]] = 0
    return vectors, mask, weight


def measure(scorer, dataset, run):
    answers = index(run / "general_qa.jsonl")
    gold = index(dataset / "gold.jsonl", "question_id")
    pairs = []
    for r in rescore(dataset, run):
        if r["question_type"] != ESSAY:
            continue
        key = r["id"]
        record = answers[key]
        body, _ = answer_parts(record["answer"], record["legal_evidence"])
        candidate = (
            answer_prose(body)
            if r["generation_valid"] and not r["clarification"]
            else ""
        )
        pairs.append((key, candidate, answer_prose(gold[key]["answer"])))
    ids, candidates, references = zip(*pairs, strict=True)
    metrics = scorer.score(list(candidates), list(references), batch_size=2)
    tokenizer = scorer._tokenizer
    limit = tokenizer.model_max_length - tokenizer.num_special_tokens_to_add()
    checked = False
    for key, text, ref, (p, r, f) in zip(
        ids, candidates, references, zip(*metrics, strict=True), strict=True
    ):
        a, b = [
            tokenizer.convert_tokens_to_ids(tokenizer.tokenize(s)) for s in (text, ref)
        ]
        truncated = max(len(a), len(b)) > limit
        full = f.item()
        if not a:
            assert p.item() == r.item() == full == 0
        elif truncated or not checked:
            scores = greedy_cos_idf(
                *chunked_embedding(scorer, b, limit),
                *chunked_embedding(scorer, a, limit),
            )
            full = scores[2].item()
            if not truncated:
                assert abs(full - f.item()) < 1e-5
                checked = True
                full = f.item()
        yield dict(
            id=key,
            candidate_tokens=len(a),
            reference_tokens=len(b),
            truncated=truncated,
            precision=p.item(),
            recall=r.item(),
            f1=f.item(),
            chunked_f1=full,
        )


if __name__ == "__main__":
    with (MODEL / "model.safetensors").open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != WEIGHTS:
            raise ValueError("Unexpected mBERT weights")
    torch.set_num_threads(4)
    scorer = BERTScorer(
        model_type=MODEL.as_posix(),
        num_layers=9,
        device="cpu",
        lang="vi",
        idf=False,
        rescale_with_baseline=False,
    )
    OUT.mkdir(parents=True, exist_ok=True)
    for name, dataset, run in [("alqac_v6", ALQAC, V6), ("labor_run05", LABOR, RUN05)]:
        rows = list(measure(scorer, dataset, run))
        with (OUT / f"{name}_bertscore.csv").open(
            "w", newline="", encoding="utf-8-sig"
        ) as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        print(
            name,
            {
                k: mean(row[k] for row in rows)
                for k in ("precision", "recall", "f1", "chunked_f1")
            },
        )
