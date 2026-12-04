"""Build a review packet only. No app imports, inference, scoring, or DB access."""

import csv
import hashlib
import json
import random
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def main():
    source = json.loads((ROOT / "source.json").read_text(encoding="utf-8"))
    records = []
    for topic in source["topics"]:
        assert len(topic["cases"]) == 4
        assert Counter(c["label"] for c in topic["cases"]) == {
            "violation": 2, "compliant": 2,
        }
        for case in topic["cases"]:
            records.append({
                **case, "topic": topic["id"], "topic_title": topic["title"],
                "facts": source["common_facts"] + "\n" + topic["facts"],
                "cohort": "decidable",
            })
    for case in source["uncertainty_cases"]:
        records.append({
            **case, "topic_title": "Thiếu dữ kiện: " + case["topic"],
            "kind": "insufficient_facts", "cohort": "insufficient_facts",
        })
    assert len(records) == 54
    random.Random(20261203).shuffle(records)
    inputs, gold, review, blind_review = [], [], [], []
    preview = [
        "# Bộ test ứng viên để duyệt trước khi đánh giá",
        "",
        "**Trạng thái: bản nháp có nội dung, chưa đóng băng, chưa được người duyệt nhãn.**",
        "",
        "54 tình huống: 48 ca đủ dữ kiện (24 vi phạm / 24 hợp lệ đề xuất) và 6 ca thiếu dữ kiện. "
        "Mỗi tình huống có 2 câu hỏi; 108 câu không phải 108 tình huống độc lập.",
        "",
        "Chỉ đo đánh giá Điều và tìm căn cứ; chưa phải bộ toàn hợp đồng, OCR hoặc hội thoại nhiều lượt. "
        "Người viết đã biết các báo cáo lỗi của dự án; không gọi đây là bộ do người viết độc lập tạo.",
        "",
        "Mốc pháp luật cố định: 15/01/2026. Nhãn dưới đây là đề xuất của AI sau khi đọc nguồn chính thức. "
        "Không dùng sự đồng thuận AI làm bằng chứng thay cho duyệt nhãn.",
        "",
        "## Mục lục",
        "",
        "| Mã | Nhóm | Loại | Nhãn đề xuất |",
        "|---|---|---|---|",
    ]
    sections = []
    for i, record in enumerate(records, 1):
        scenario_id = f"S{i:03}"
        text = (
            "Thời điểm đánh giá pháp luật: 15/01/2026.\n"
            + record["facts"] + "\n\nĐiều 1. Thỏa thuận\n" + record["text"]
        )
        preview.append(
            f"| [{scenario_id}](#{scenario_id.lower()}) | {record['topic_title']} | "
            f"{record['kind']} | {record['label']} |"
        )
        references = []
        for source_id, article, location in record["refs"]:
            assert source_id in source["sources"]
            assert isinstance(article, int) and article > 0
            references.append({
                "source_id": source_id,
                "document": source["sources"][source_id]["document"],
                "article": str(article), "location": location,
                "url": source["sources"][source_id]["url"],
            })
        questions = {
            "T1": "Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật "
                  "lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; "
                  "không suy diễn nội dung phần hợp đồng chưa được cung cấp.",
            "T2": "Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? "
                  "Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, "
                  "hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.",
        }
        for task, question in questions.items():
            question_id = f"{scenario_id}-{task}"
            inputs.append({
                "id": question_id, "scenario_id": scenario_id,
                "as_of_date": source["as_of_date"],
                "text": text, "question": question,
            })
            gold.append({
                "id": question_id, "scenario_id": scenario_id,
                "family_id": record["topic"], "cohort": record["cohort"],
                "task": "clause_verdict" if task == "T1" else "legal_basis",
                "proposed_label": record["label"] if task == "T1" else "n/a",
                "reason": record["reason"], "legal_refs": references,
                "review_status": "pending", "gold_label": None,
            })
        review.append({
            "scenario_id": scenario_id, "family_id": record["topic"],
            "proposed_label": record["label"], "reason": record["reason"],
            "law_refs": "; ".join(
                f"{r['document']} Điều {r['article']} ({r['location'] or 'toàn Điều'})"
                for r in references
            ),
            "reviewer": "", "independent_label": "", "source_checked": "",
            "facts_sufficient": "", "counterargument": "", "adjudication": "",
        })
        blind_review.append({
            "scenario_id": scenario_id, "as_of_date": source["as_of_date"],
            "text": text, "reviewer": "", "independent_label": "",
            "legal_basis_and_url": "", "facts_sufficient": "",
            "counterargument": "", "notes": "",
        })
        source_links = "; ".join(
            f"[{r['document']}, Điều {r['article']}"
            f"{', ' + r['location'] if r['location'] else ''}]({r['url']})"
            for r in references
        )
        sections.extend([
            "", f"## {scenario_id}", "", f"**Nhóm:** {record['topic_title']}",
            "", f"**Dữ kiện:** {record['facts']}",
            "", f"**Điều 1:** {record['text']}",
            "", "**Câu hỏi T1:** " + questions["T1"],
            "", "**Câu hỏi T2:** " + questions["T2"],
            "", f"**Nhãn đề xuất T1:** `{record['label']}` — {record['reason']}",
            "", "**Căn cứ cần người duyệt kiểm lại:** " + source_links,
        ])
    assert len(inputs) == len(gold) == 108
    assert len({row["id"] for row in inputs}) == 108
    assert {row["id"] for row in inputs} == {row["id"] for row in gold}
    assert all(set(row) == {"id", "scenario_id", "as_of_date", "text", "question"}
               for row in inputs)
    assert all(row["gold_label"] is None for row in gold)
    assert not any(token in row["text"] for row in inputs
                   for token in ("violation", "compliant", "insufficient_facts"))
    # Never overwrite a human's review, including notes without a final label.
    review_path = ROOT / "REVIEW.csv"
    for review_file in (review_path, ROOT / "BLIND_REVIEW.csv"):
        if not review_file.exists():
            continue
        with review_file.open(encoding="utf-8-sig", newline="") as handle:
            old = list(csv.DictReader(handle))
        human_columns = ("reviewer", "independent_label", "source_checked",
                         "facts_sufficient", "counterargument", "adjudication",
                         "legal_basis_and_url", "notes")
        if any(row.get(column, "").strip() for row in old for column in human_columns):
            raise SystemExit(f"{review_file.name} contains human work; refusing to overwrite packet")
    for name, rows in (("inputs_no_gold.jsonl", inputs), ("candidate_gold.jsonl", gold)):
        (ROOT / name).write_bytes(
            ("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n")
            .encode("utf-8")
        )
    for name, rows in (("REVIEW.csv", review), ("BLIND_REVIEW.csv", blind_review)):
        with (ROOT / name).open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    (ROOT / "PREVIEW.md").write_bytes(("\n".join(preview + sections) + "\n").encode("utf-8"))
    names = ["source.json", "inputs_no_gold.jsonl", "candidate_gold.jsonl", "PREVIEW.md"]
    manifest = {
        "status": "draft_review_packet_not_a_freeze",
        "scenario_counts": dict(Counter(record["label"] for record in records)),
        "n_questions": len(inputs), "n_topics": len(source["topics"]),
        "source_reading_not_independent_legal_validation": True,
        "system_inference_calls": 0, "ready_for_system_evaluation": False,
        "files": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names},
    }
    (ROOT / "DRAFT_MANIFEST.json").write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    print("Built review packet: 54 scenarios, 108 questions, 12 topics; 0 final gold labels.")
    print("No application code, database, model, or previous benchmark was modified.")


if __name__ == "__main__":
    main()
