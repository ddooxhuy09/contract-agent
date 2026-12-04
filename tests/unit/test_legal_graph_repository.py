"""Relation direction is easy to flip silently: pin the grouping without a database."""

from app.infrastructure.db import legal_graph_repository as graph


def _row(doc_id, code, outgoing, rn, total):
    columns = dict.fromkeys(
        ("title", "doc_type", "agency", "issue_date", "eff_from", "eff_to", "eff_flag", "source_url")
    )
    return {**columns, "doc_id": doc_id, "doc_num": doc_id, "code": code, "outgoing": outgoing, "rn": rn, "total": total}


def test_neighborhood_groups_by_type_and_direction(monkeypatch):
    rows = [
        # two codes that map to the same edge type merge into one group
        _row("a", "dinh_chi_thi_hanh", False, 1, 1),
        _row("b", "tam_ngung_hieu_luc", False, 1, 7),
        _row("c", "tam_ngung_hieu_luc", False, 2, 7),
        _row("d", "thay_the", True, 1, 1),
    ]
    monkeypatch.setattr(graph, "_query", lambda sql, params: rows)

    groups = graph.neighborhood("me", 50)

    assert [(g["type"], g["direction"], g["total"], [d["id"] for d in g["documents"]]) for g in groups] == [
        ("SUSPENDS", "incoming", 8, ["a", "b", "c"]),
        ("SUPERSEDES", "outgoing", 1, ["d"]),
    ]
    # doc_num equal to the internal id is not a real document number
    assert groups[0]["documents"][0]["document_number"] is None


def test_provision_labels_and_article_prefix():
    assert graph.label_level("D98") == (5, "Điều 98")
    assert graph.label_level("TM2") == (4, "Tiểu mục 2")
    assert graph.label_level("M1") == (3, "Mục 1")
    assert graph.label_level("a") == (7, "Điểm a")
    assert graph.article_of("139264.C6.D98.K1.a") == "139264.C6.D98"
    assert graph.article_of("139264.C6") == "139264.C6"


def test_provision_chain_falls_back_to_path_labels_without_hierarchy(monkeypatch):
    monkeypatch.setattr(graph, "_query", lambda sql, params: [])
    chain = graph._chain("139264.C6.D98.K1", {"hier_root": "45_2019_QH14"})
    assert [(r["level"], r["path"], r["title"]) for r in chain] == [
        (2, "139264.C6", "Chương 6"), (5, "139264.C6.D98", "Điều 98"), (6, "139264.C6.D98.K1", "Khoản 1"),
    ]


def test_provisions_rejects_lquery_syntax():
    import pytest
    from app.application.use_cases.legal_graph import BrowseLegalGraph
    from app.domain.errors import ValidationError

    for bad in (["139264.*"], ["a|b"], [], ["x"] * 13):
        with pytest.raises(ValidationError):
            BrowseLegalGraph(graph).provisions(bad)
