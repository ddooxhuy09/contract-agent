import pytest

from evaluation.qa_metrics import (
    answer_parts,
    answer_prose,
    article_key,
    classification,
    index,
    document_key,
    document_metrics,
    scores,
    summarize,
    unigrams,
)


def test_answer_prose_excludes_machine_links_and_footer_but_keeps_explanations():
    text = (
        "03 ngày [Đối chiếu nguồn 2](https://example.org/doc?ref=3) làm việc."
        "\n## Khuyến nghị\nKiểm tra.\n## Nguồn pháp luật đối chiếu\n"
        "**Nguồn 2 — Điều 13 · 18/VBHN-VPQH**\n> Đoạn trích"
    )
    evidence = [
        {"doc_number": "X", "article": 2},
        {"doc_number": "18/VBHN-VPQH", "article": 13},
    ]
    body, displayed = answer_parts(text, evidence)
    assert unigrams(answer_prose(body)) == unigrams(
        "03 ngày làm việc. Khuyến nghị Kiểm tra."
    )
    assert displayed == {"45/2019/QH14#13"}
    granular = text.replace("Điều 13", "Điểm a · Khoản 1 · Điều 13")
    assert answer_parts(granular, evidence)[1] == displayed
    assert answer_parts("Không có phụ lục", evidence) == ("Không có phụ lục", set())
    with pytest.raises(ValueError, match="disagrees"):
        answer_parts(text.replace("Điều 13", "Điều 14"), evidence)
    with pytest.raises(ValueError, match="source index"):
        answer_parts(text.replace("Nguồn 2", "Nguồn 0"), evidence)


def test_documents_ignore_url_and_article_while_preserving_distinct_statutes():
    title = {
        "law_id": "bộ LUẬT Lao động",
        "deep_link": "https://a.example",
        "article": 14,
    }
    code = {
        "doc_number": "18/VBHN-VPQH",
        "deep_link": "https://b.example",
        "article": 13,
    }
    other = {
        "doc_number": "19/VBHN-VPQH",
        "deep_link": "https://b.example",
        "article": 13,
    }
    displayed = {article_key(title), article_key(code)}
    values = document_metrics(
        displayed | {article_key(other)}, displayed, {"45/2019/QH14#15"}
    )
    assert values == {
        "gold_docs": 1,
        "retrieved_docs": 2,
        "retrieved_doc_hits": 1,
        "displayed_docs": 1,
        "displayed_doc_hits": 1,
    }
    assert document_key("Luật Viên chức") == document_key("58/2010/qh12")
    assert answer_prose("[Đúng](https://a.example) https://b.example") == "Đúng"
    with pytest.raises(ValueError):
        document_key("https://a.example")


def test_missing_prediction_is_a_false_negative_not_a_new_class():
    result = classification(
        [
            {"gold": "A", "prediction": "A"},
            {"gold": "B", "prediction": ""},
            {"gold": "A", "prediction": "B"},
        ],
        ("A", "B"),
    )
    assert result["confusion"]["B"]["unresolved"] == 1
    assert result["per_class"]["B"]["fn"] == 1
    assert result["per_class"]["B"]["fp"] == 1
    assert result["macro"] == pytest.approx(
        {"precision": 0.5, "recall": 0.25, "f1": 1 / 3}
    )


def test_article_deduplication_and_recall_weight():
    source = article_key({"doc_number": "45/2019/QH14", "article": "13"})
    alias = article_key(
        {"doc_number": "18/VBHN-VPQH", "article": None, "path": "x.D13.K1"}
    )
    other = article_key({"doc_number": "19/VBHN-VPQH", "article": "13"})
    assert source == alias != other
    assert (
        article_key({"doc_number": "X", "article": None, "path": "x.K1"}) == "X#?x.K1"
    )
    assert scores(1, 3, 2)["f2"] == pytest.approx(5 / 11)
    assert scores(0, 0, 1)["f2"] == 0


def test_unicode_repeated_unigrams_and_empty_answer():
    answer = unigrams("ĐÚNG, đúng. Sai!")
    gold = unigrams("đúng")
    assert scores((answer & gold).total(), answer.total(), gold.total())["f1"] == 0.5
    assert scores(0, 0, gold.total())["f1"] == 0


def test_duplicate_id_rejected(tmp_path):
    path = tmp_path / "predictions.jsonl"
    path.write_text('{"id":"a"}\n' * 2, encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        index(path)


def test_summary_reports_essay_correctness_without_removed_overlap_metric():
    row = {'question_type': 'Tự luận', 'correct': True, 'auto_essay': True,
           'retrieved_doc_hits': 1, 'retrieved_docs': 2, 'gold_docs': 1,
           'displayed_doc_hits': 1, 'displayed_docs': 1,
           'hits': 1, 'retrieved': 2, 'relevant': 1, 'displayed_hits': 1, 'displayed': 1}
    result = summarize([row])
    assert result['essay'] == {'n': 1, 'correct': 1, 'automatic': 1}
    assert result['correct'] == 1 and result['accuracy'] == 1
    assert result['retrieval_macro']['precision'] == .5
