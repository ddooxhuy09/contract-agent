import pytest

from app.infrastructure.legal_corpus.external_refs import (
    citation_targets,
    document_number_index,
    extract_external_relations,
)
from app.infrastructure.legal_corpus.internal_refs import index_from_paths
from scripts.rebuild_internal_refs import canonical_path


def extract(text, documents=None, paths=None):
    documents = documents or [("old", "45/2019/QH14"), ("other", "145/2020/NĐ-CP")]
    paths = (
        paths
        if paths is not None
        else {
            "old": ["old.C1.D3.K2.dd", "old.C1.D3.K2.a", "old.C1.D4"],
            "other": ["other.D5"],
        }
    )
    return extract_external_relations(
        [dict(path="new.D1.K1", chunk_text=text, chunk_type="body")],
        document_number_index(documents),
        {"123": "old"},
        lambda root: index_from_paths(paths.get(root, [])),
    )


@pytest.mark.parametrize(
    "text,targets",
    [
        ("Theo điểm đ khoản 2 Điều 3 của Luật số 45/2019/QH14.", ["old.C1.D3.K2.dd"]),
        (
            "Theo các điểm a, đ khoản 2 Điều 3 Luật số 45/2019/QH14.",
            ["old.C1.D3.K2.a", "old.C1.D3.K2.dd"],
        ),
        ("Theo Điều 3, 4 của Luật số 45/2019/QH14.", ["old.C1.D3", "old.C1.D4"]),
        (
            "Theo Điều 3 Luật số 45/2019/QH14 và Điều 5 Nghị định số 145/2020/NĐ-CP.",
            ["old.C1.D3", "other.D5"],
        ),
        (
            "Theo Điều 3 của [Luật lao động](https://vbpl.vn/TW/Pages/vbpq-toanvan.aspx?ItemID=123).",
            ["old.C1.D3"],
        ),
        (
            "Theo [Điều 3 Luật lao động](https://vbpl.vn/TW/Pages/vbpq-toanvan.aspx?ItemID=123).",
            ["old.C1.D3"],
        ),
    ],
)
def test_explicit_external_citations(text, targets):
    rows, pending = extract(text)
    assert sorted(r["target_path"] for r in rows) == sorted(targets)
    assert not pending


@pytest.mark.parametrize(
    "text,reason",
    [
        ("Theo Điều 3 Luật số 99/2025/QH15.", "missing_document"),
        ("Theo khoản 99 Điều 3 Luật số 45/2019/QH14.", "missing_provision"),
        ("Theo điểm z khoản 2 Điều 3 Luật số 45/2019/QH14.", "missing_provision"),
        ("Theo Điều 3 Bộ luật Lao động năm 2019.", "insufficient_identifier"),
    ],
)
def test_uncertain_citations_are_reported(text, reason):
    rows, pending = extract(text)
    assert not rows
    assert pending[0]["reason"] == reason


def test_ambiguous_number_is_not_chosen_by_available_content():
    rows, pending = extract(
        "Theo Điều 3 Luật số 45/2019/QH14.",
        [("old", "45/2019/QH14"), ("duplicate", "45/2019/QH14")],
    )
    assert not rows and pending[0]["reason"] == "ambiguous_document"


def test_metadata_only_target_and_self_reference():
    rows, pending = extract("Theo Điều 3 Luật số 45/2019/QH14.", paths={})
    assert not rows and pending[0]["reason"] == "missing_content"
    rows, pending = extract("Theo Điều này Luật số 45/2019/QH14.")
    assert not rows and pending[0]["reason"] == "missing_provision"


def test_two_named_instruments_do_not_share_citations():
    rows, pending = extract("Theo Điều 9 Luật Đất đai và Điều 3 Luật số 45/2019/QH14.")
    assert [r["target_path"] for r in rows] == ["old.C1.D3"]


def test_number_normalization_does_not_merge_distinct_agencies():
    index = document_number_index([("a", " 145/2020/NĐ-CP "), ("b", "145/2020/ND-CP")])
    assert index["145/2020/NĐ-CP"] == ["a"]
    assert index["145/2020/ND-CP"] == ["b"]


def test_legacy_root_requires_unique_mapping_and_existing_node():
    lookup = lambda root: index_from_paths([root + ".C1.D3.K2.a"])
    assert canonical_path("old.C1.D3", {"old": {"123"}}, lookup) == "123.C1.D3"
    assert canonical_path("old.C1.D999", {"old": {"123"}}, lookup) is None
    assert canonical_path("old.C1.D3", {"old": {"123", "456"}}, lookup) is None


def test_instrument_markers_are_local_to_each_phrase():
    targets = citation_targets(
        "Theo Điều 3 Luật số 45/2019/QH14; Điều 5 Nghị định số 145/2020/NĐ-CP."
    )
    assert [(kind, number) for kind, number, _ in targets] == [
        ("number", "45/2019/QH14"),
        ("number", "145/2020/NĐ-CP"),
    ]


def test_next_article_heading_is_not_attributed_to_source():
    rows, pending = extract(
        "Theo Điều 3 Luật số 45/2019/QH14.\n## **Điều 2. Theo Điều 5 Nghị định số 145/2020/NĐ-CP**"
    )
    assert [r["target_path"] for r in rows] == ["old.C1.D3"]
    assert not pending


@pytest.mark.parametrize(
    "number", ["45/2019/QH14", "45 / 2019 / QH14", "145/2020/NĐ–CP", "145/2020/NĐ- CP"]
)
def test_number_spacing_and_unicode_hyphens(number):
    article = 3 if "QH14" in number else 5
    rows, pending = extract(f"Theo Điều {article} Luật {number}.")
    assert len(rows) == 1 and not pending


def test_generic_amendment_words_are_not_missing_provisions():
    assert (
        citation_targets("Sửa đổi, bổ sung một số điều của Luật số 45/2019/QH14.") == []
    )
    assert citation_targets("Quy định chi tiết một số điều của Luật Đầu tư.") == []
    assert citation_targets("Theo khoản 1 Điều 3 Thông tư liên tịch này.") == []


def test_explicit_instrument_governs_following_list_and_not_internal():
    from app.infrastructure.legal_corpus.internal_refs import extract_path_relations

    text = "Điều 1. Phạm vi điều chỉnh\n1. Quy định chi tiết Luật số 45/2019/QH14 tại:\nb) Khoản 2 Điều 3 về cơ chế ưu đãi.\n\n2. Nội dung khác."
    rows, pending = extract(text)
    assert [r["target_path"] for r in rows] == ["old.C1.D3.K2"]
    assert not pending
    chunks = [dict(path="new.D1.K1", chunk_text=text, chunk_type="body")]
    assert (
        extract_path_relations(chunks, index_from_paths(["new.D1.K1", "new.D3.K2"]))
        == []
    )


def test_duplicate_number_resolves_by_explicit_document_type_only():
    metadata = {
        "code": dict(title="Bộ luật Hình sự số 100/2015/QH13", doc_num="100/2015/QH13"),
        "resolution": dict(
            title="Nghị quyết số 100/2015/QH13 Phê duyệt", doc_num="100/2015/QH13"
        ),
    }
    rows, pending = extract_external_relations(
        [
            dict(
                path="SRC.D1",
                chunk_text="Theo Điều 3 Bộ luật Hình sự số 100/2015/QH13.",
            )
        ],
        {"100/2015/QH13": ["code", "resolution"]},
        {},
        lambda r: index_from_paths([r + ".D3"]),
        metadata=metadata,
    )
    assert rows[0]["target_path"] == "code.D3" and not pending
    metadata["resolution"]["title"] = "Bộ luật Hình sự số 100/2015/QH13"
    rows, pending = extract_external_relations(
        [
            dict(
                path="SRC.D1",
                chunk_text="Theo Điều 3 Bộ luật Hình sự số 100/2015/QH13.",
            )
        ],
        {"100/2015/QH13": ["code", "resolution"]},
        {},
        lambda r: index_from_paths([r + ".D3"]),
        metadata=metadata,
    )
    assert not rows and pending[0]["reason"] == "ambiguous_document"


def test_named_law_requires_unique_name_and_explicit_year_when_ambiguous():
    metadata = {
        "old": dict(title="Bộ luật Lao động số 10/2012/QH13", doc_num="10/2012/QH13"),
        "new": dict(title="Bộ luật Lao động số 45/2019/QH14", doc_num="45/2019/QH14"),
    }

    def run(text):
        return extract_external_relations(
            [dict(path="SRC.D1", chunk_text=text)],
            {},
            {},
            lambda r: index_from_paths([r + ".D3"]),
            metadata=metadata,
        )

    rows, pending = run("Theo Điều 3 Bộ luật Lao động năm 2019.")
    assert rows[0]["target_path"] == "new.D3" and not pending
    rows, pending = run("Theo Điều 3 Bộ luật Lao động.")
    assert not rows and pending[0]["reason"] == "ambiguous_document"


def test_known_number_with_conflicting_type_is_not_reported_as_absent():
    rows, pending = extract_external_relations(
        [dict(path="SRC.D1", chunk_text="Theo Điều 3 Nghị quyết số 45/2019/QH14.")],
        {"45/2019/QH14": ["law"]},
        {},
        lambda r: index_from_paths([r + ".D3"]),
        metadata={
            "law": dict(
                title="Bộ luật Lao động số 45/2019/QH14", doc_num="45/2019/QH14"
            )
        },
    )
    assert not rows and pending[0]["reason"] == "document_metadata_mismatch"


def test_longer_law_name_never_falls_back_to_shorter_law_name():
    rows, pending = extract_external_relations(
        [dict(path="SRC.D1", chunk_text="Theo Điều 3 Luật Đầu tư công.")],
        {},
        {},
        lambda r: index_from_paths([r + ".D3"]),
        metadata={
            "law": dict(title="Luật Đầu tư số 61/2020/QH14", doc_num="61/2020/QH14")
        },
    )
    assert not rows and pending[0]["reason"] == "insufficient_identifier"


def test_unimplemented_chapter_coordinate_remains_in_findings():
    rows, pending = extract("Theo Chương L Luật số 45/2019/QH14.")
    assert not rows and pending[0]["reason"] == "missing_provision"


@pytest.mark.parametrize(
    "title,reference",
    [
        ("Quy định mức lương cơ sở", "Nghị định số 161/2026/NĐ-CP"),
        ("Thông tư liên tịch số 161/2026/NĐ-CP", "Thông tư số 161/2026/NĐ-CP"),
        ("Bộ luật Lao động số 161/2026/NĐ-CP", "Luật số 161/2026/NĐ-CP"),
    ],
)
def test_unique_number_does_not_require_type_in_title_and_accepts_generic_family(
    title, reference
):
    rows, pending = extract_external_relations(
        [dict(path="SRC.D1", chunk_text=f"Theo Điều 3 {reference}.")],
        {"161/2026/NĐ-CP": ["law"]},
        {},
        lambda r: index_from_paths([r + ".D3"]),
        metadata={"law": dict(title=title, doc_num="161/2026/NĐ-CP")},
    )
    assert len(rows) == 1 and not pending


def test_unknown_type_in_duplicate_metadata_cannot_be_eliminated_to_force_unique_match():
    rows, pending = extract_external_relations(
        [dict(path="SRC.D1", chunk_text="Theo Điều 3 Luật số 45/2019/QH14.")],
        {"45/2019/QH14": ["law", "unknown"]},
        {},
        lambda r: index_from_paths([r + ".D3"]),
        metadata={
            "law": dict(title="Luật số 45/2019/QH14"),
            "unknown": dict(title="Quy định một số vấn đề"),
        },
    )
    assert not rows and pending[0]["reason"] == "ambiguous_document"


def test_official_type_disambiguates_titles_that_only_contain_abstracts():
    rows, pending = extract_external_relations(
        [dict(path="SRC.D1", chunk_text="Theo Điều 3 Luật số 45/2019/QH14.")],
        {"45/2019/QH14": ["law", "resolution"]},
        {},
        lambda r: index_from_paths([r + ".D3"]),
        metadata={
            "law": dict(title="Quy định các nội dung", doc_type="Bộ luật"),
            "resolution": dict(title="Phê duyệt chương trình", doc_type="Nghị quyết"),
        },
    )
    assert rows[0]["target_path"] == "law.D3" and not pending


def test_named_law_date_does_not_become_part_of_its_name():
    rows, pending = extract_external_relations(
        [
            dict(
                path="SRC.D1",
                chunk_text="Theo khoản 1 Điều 3 Luật phòng, chống bệnh truyền nhiễm ngày 21/11/2007.",
            )
        ],
        {},
        {},
        lambda r: index_from_paths([r + ".D3.K1"]),
        metadata={
            "law": dict(
                title="Luật Phòng, chống bệnh truyền nhiễm số 03/2007/QH12",
                doc_num="03/2007/QH12",
            )
        },
    )
    assert rows[0]["target_path"] == "law.D3.K1" and not pending


def test_relative_article_uses_its_exact_ancestor_when_article_numbers_repeat():
    from app.infrastructure.legal_corpus.internal_refs import (
        StructuralRef,
        resolve_structural_ref,
    )

    index = index_from_paths(["doc.C1.D3.K1", "doc.C2.D3.K2"])
    assert (
        resolve_structural_ref(
            StructuralRef(clause=1, use_source_article=True),
            source_path="doc.C1.D3.K2",
            index=index,
        )
        == "C1.D3.K1"
    )
    assert (
        resolve_structural_ref(
            StructuralRef(article=3, clause=1), source_path="doc.D1", index=index
        )
        is None
    )


def test_roman_chapter_requires_canonical_numeral_and_existing_node():
    from app.infrastructure.legal_corpus.internal_refs import _roman_or_int

    assert _roman_or_int("XXXIII") == 33
    assert _roman_or_int("IIV") is None
    rows, pending = extract(
        "Theo Chương XXXIII Luật số 45/2019/QH14.", paths={"old": ["old.P1.C33.D1"]}
    )
    assert rows[0]["target_path"] == "old.P1.C33" and not pending
