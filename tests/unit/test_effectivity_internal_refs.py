"""Effectivity titles + same-doc internal citation extraction."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.infrastructure.legal_corpus.effectivity import is_effectivity_title
from app.infrastructure.legal_corpus.internal_refs import (
    StructuralRef,
    extract_path_relations,
    parse_internal_refs,
    resolve_structural_ref,
)
from app.infrastructure.legal_corpus.muc_luc_paths import MucLucIndex, build_muc_luc_index

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "legal_sample"
BLHS = Path(__file__).resolve().parents[2] / "Bộ luật Hình sự số 100-2015-QH13--96122"


def test_is_effectivity_title_positive():
    assert is_effectivity_title("Điều 53. Hiệu lực thi hành")
    assert is_effectivity_title("Điều 426. Hiệu lực thi hành")
    assert is_effectivity_title("Điều 10. Tổ chức thực hiện")


def test_is_effectivity_title_rejects_near_misses():
    assert not is_effectivity_title(
        "Điều 5. Hiệu lực của Bộ luật hình sự đối với những hành vi phạm tội trên lãnh thổ"
    )
    assert not is_effectivity_title("Điều 7. Hiệu lực của Bộ luật hình sự về thời gian")
    assert not is_effectivity_title("Điều 60. Thời hiệu thi hành bản án")
    assert not is_effectivity_title("Điều 127. Tội làm chết người trong khi thi hành công vụ")
    assert not is_effectivity_title("ĐIỀU KHOẢN THI HÀNH")
    # Body phrase alone is not a title
    assert not is_effectivity_title("có hiệu lực thi hành từ ngày 01 tháng 7 năm 2016")


def test_parse_point_clause_article():
    text = (
        "trừ trường hợp quy định tại Điều 109, điểm a khoản 2 Điều 113 "
        "hoặc điểm a khoản 2 Điều 299 của Bộ luật này."
    )
    refs = parse_internal_refs(text)
    arts = {(r.article, r.clause, r.point) for r in refs if r.article}
    assert (109, None, None) in arts
    assert (113, 2, "a") in arts
    assert (299, 2, "a") in arts


def test_parse_chapter_and_range():
    text = (
        "Không áp dụng thời hiệu thi hành bản án đối với các tội quy định tại "
        "Chương XIII và Chương XXVI của Bộ luật này."
    )
    refs = parse_internal_refs(text)
    chapters = {r.chapter for r in refs if r.chapter}
    assert 13 in chapters
    assert 26 in chapters

    text2 = "được xóa án tích theo quy định tại các điều từ Điều 70 đến Điều 73 của Bộ luật này."
    refs2 = parse_internal_refs(text2)
    arts = sorted(r.article for r in refs2 if r.article is not None)
    assert arts == [70, 71, 72, 73]


def test_parse_dieu_nay():
    text = "theo quy định tại khoản 1 Điều này, trừ trường hợp che giấu."
    refs = parse_internal_refs(text)
    assert any(r.use_source_article and r.clause == 1 for r in refs)


def _acp(text: str) -> set[tuple]:
    return {(r.article, r.clause, r.point) for r in parse_internal_refs(text)}


def test_parse_point_and_clause_lists_share_tail():
    assert _acp("tại điểm a và điểm b khoản 1 Điều 3 Thông tư này.") == {
        (3, 1, "a"),
        (3, 1, "b"),
    }
    assert _acp("điểm a, b và c khoản 1 Điều 3") == {(3, 1, "a"), (3, 1, "b"), (3, 1, "c")}
    assert _acp("khoản 1 và khoản 2 Điều 3") == {(3, 1, None), (3, 2, None)}
    assert _acp("điểm a khoản 1, khoản 2 Điều 3") == {(3, 1, "a"), (3, 2, None)}
    refs = parse_internal_refs("khoản 1, 2 và 3 Điều này")
    assert {r.clause for r in refs} == {1, 2, 3}
    assert all(r.use_source_article for r in refs)


def _full(text: str) -> set[tuple]:
    return {
        (r.article, r.clause, r.point, r.use_source_article, r.use_source_clause)
        for r in parse_internal_refs(text)
    }


def test_parse_points_of_this_clause_and_bare_point_clause():
    assert _full("tại điểm b khoản này trên cơ sở") == {(None, None, "b", True, True)}
    assert {r.point for r in parse_internal_refs("điểm a, b và đ khoản này")} == {"a", "b", "dd"}
    assert _full("theo điểm a khoản 1 (bản vẽ)") == {(None, 1, "a", True, False)}
    assert {r.point for r in parse_internal_refs("điểm c và điểm d của Khoản này")} == {"c", "d"}


def test_parse_comma_cua_semicolon_and_ranges():
    assert _acp("điểm e, khoản 2, Điều 14 của Điều lệ này") == {(14, 2, "e")}
    assert {r.clause for r in parse_internal_refs("khoản 3 và khoản 4 của điều này")} == {3, 4}
    assert _acp("khoản 2; điểm đ, điểm e khoản 3 Điều 9.") == {
        (9, 2, None),
        (9, 3, "dd"),
        (9, 3, "e"),
    }
    assert _acp("từ khoản 1 đến khoản 3 Điều 5") == {(5, 1, None), (5, 2, None), (5, 3, None)}
    assert {r.point for r in parse_internal_refs("các điểm c đến điểm e khoản 2 Điều 7")} == {
        "c",
        "d",
        "dd",
        "e",
    }


@pytest.mark.parametrize(
    "text",
    [
        "khoản 637 - Chi phí trực tiếp chung",  # account code, no Điều/điểm
        "Khoản 1 đến Khoản 20 là đơn vị giúp Thống đốc",
        "điểm a khoản 1 Mục II Thông tư số 02/2007",
        "điểm a khoản 1 của Thông tư 01/2020/TT-BTC",
        "khoản 2a vào sau khoản 2 của Điều 17",
        "Tài khoản này chỉ mở ở Trụ sở chính",
        "Sửa đổi, bổ sung một số điểm, khoản của Điều 31",
    ],
)
def test_parse_bare_lists_not_internal(text):
    assert parse_internal_refs(text) == []


def test_parse_list_does_not_cross_lines():
    assert _acp("a) theo khoản 2;\nb) điểm c khoản 3 Điều 5") == {(5, 3, "c")}


def test_parse_ignores_article_heading_lines():
    text = (
        "Điều 4. Cơ sở vật chất, trang thiết bị thi đấu\n1. Cơ sở vật chất:\n"
        "b) Tuân thủ khoản 1 Điều 3 Thông tư này.\n## **Điều 5. Mật độ tập luyện**"
    )
    assert _acp(text) == {(3, 1, None)}
    # Citations inside the heading title are kept.
    titled = "Điều 7. Hồ sơ theo quy định tại điểm c khoản 1 Điều 1 Thông tư này\n2. Báo cáo."
    assert _acp(titled) == {(1, 1, "c")}


def test_parse_skips_external_doc_number():
    # Citation of another instrument by số hiệu — skip
    text_skip = "theo Điều 5 của Luật Doanh nghiệp số 59/2020/QH14."
    assert parse_internal_refs(text_skip) == []

    # Same sentence mentions another law but cites Bộ luật này — keep
    text_keep = (
        "theo quy định của Luật thi hành án hình sự số 41/2019/QH14 "
        "và Điều 56 của Bộ luật này."
    )
    refs = parse_internal_refs(text_keep)
    arts = [r.article for r in refs if r.article]
    assert 56 in arts


@pytest.mark.parametrize(
    "text",
    [
        "Khoản 1 Điều 10 được sửa đổi, bổ sung như sau:",
        "Bổ sung khoản 6, khoản 7 vào sau khoản 5 Điều 8 như sau:",
        "Sửa đổi, bổ sung các khoản 1, 2, 3 và 4 Điều 178 như sau:",
        "Bãi bỏ điểm c khoản 2 Điều 5.",
        "thuộc điểm b khoản 1 Điều 13 Luật Hòa giải, đối thoại tại Tòa án",
        "quy định tại Điều 22 Quyết định số 39/2008/QĐ-TTg",
        "quy định tại Điều 9, Điều 13 của Luật Đất đai năm 2003",
    ],
)
def test_parse_skips_amending_and_named_external(text):
    assert parse_internal_refs(text) == []


def test_parse_keeps_this_instrument_and_lowercase_words():
    assert _acp("tại điểm b khoản 2 Điều 10 Thông tư này.") == {(10, 2, "b")}
    assert _acp("theo khoản 3 Điều 12 Nghị định.") == {(12, 3, None)}
    assert _acp("khoản 1 Điều 3 quyết định việc thu hồi") == {(3, 1, None)}


def test_resolve_requires_exact_existing_provision():
    index = _mini_index()

    def res(**kw):
        return resolve_structural_ref(StructuralRef(**kw), source_path="doc.C3.D14.K1", index=index)

    assert res(article=999) is None  # not in this document
    assert res(article=113, clause=9) is None
    assert res(article=113, clause=2, point="z") is None
    assert res(chapter=999) is None
    assert res(article=113, clause=2, point="a").endswith("D113.K2.a")


def test_internal_parser_rejects_linked_external_instrument():
    assert parse_internal_refs("Theo Điều 3 của [Luật lao động](https://vbpl.vn/TW/Pages/vbpq-toanvan.aspx?ItemID=123).") == []
    assert parse_internal_refs("Theo Điều 3 luật số 45/2019/QH14.") == []
    assert parse_internal_refs("Theo Điều 3 quyết định số 1/2020/QĐ-TTg.") == []
    assert parse_internal_refs("Theo Điều 3 và Điều 4 luật số 45/2019/QH14.") == []


def _mini_index() -> MucLucIndex:
    raw = [
        {
            "id": "c3",
            "title": "Chương III",
            "level": "Chapter",
            "isLeaf": False,
            "children": [
                {
                    "id": "d14",
                    "title": "Điều 14",
                    "level": "Article",
                    "isLeaf": False,
                    "children": [
                        {
                            "id": "k1",
                            "title": "Khoản 1",
                            "level": "Clause",
                            "isLeaf": True,
                        }
                    ],
                },
                {
                    "id": "d109",
                    "title": "Điều 109",
                    "level": "Article",
                    "isLeaf": True,
                },
                {
                    "id": "d113",
                    "title": "Điều 113",
                    "level": "Article",
                    "isLeaf": False,
                    "children": [
                        {
                            "id": "k2",
                            "title": "Khoản 2",
                            "level": "Clause",
                            "isLeaf": False,
                            "children": [
                                {
                                    "id": "pa",
                                    "title": "Điểm a",
                                    "level": "Point",
                                    "isLeaf": True,
                                }
                            ],
                        }
                    ],
                },
            ],
        },
        {
            "id": "c13",
            "title": "Chương XIII",
            "level": "Chapter",
            "isLeaf": True,
        },
    ]
    return build_muc_luc_index(raw)


def test_resolve_and_extract_path_relations():
    index = _mini_index()
    ref = StructuralRef(article=113, clause=2, point="a")
    structural = resolve_structural_ref(
        ref,
        source_path="doc.C3.D14.K1",
        index=index,
    )
    assert structural is not None
    assert structural.endswith("D113.K2.a")

    chunks = [
        {
            "path": "doc.C3.D14.K1",
            "chunk_type": "body",
            "chunk_text": (
                "trừ trường hợp quy định tại Điều 109, điểm a khoản 2 Điều 113 "
                "của Bộ luật này."
            ),
        }
    ]
    rows = extract_path_relations(chunks, index)
    targets = {r["target_path"] for r in rows}
    assert any(t.endswith(".D109") or t.endswith("D109") for t in targets)
    assert any(t.endswith("D113.K2.a") for t in targets)
    assert all(r["ref_type"] == "dan_chieu" for r in rows)
    assert all(r["source_path"] == "doc.C3.D14.K1" for r in rows)


def test_fixture_effectivity_and_path_relations():
    from app.infrastructure.legal_corpus.assemble import load_document_folder

    art = load_document_folder(FIXTURE)
    by_path = {c["path"]: c for c in art["chunks"]}
    eff = by_path["fixture_168.C1.D53.K1"]
    assert eff["chunk_type"] == "effectivity"
    assert "path_relations" in art
    # Fixture has few internal refs; list must exist
    assert isinstance(art["path_relations"], list)


@pytest.mark.skipif(not BLHS.is_dir(), reason="BLHS 96122 corpus folder not present")
def test_blhs_effectivity_only_dieu_426():
    from app.infrastructure.legal_corpus.assemble import load_document_folder

    art = load_document_folder(BLHS)
    eff = [c for c in art["chunks"] if c.get("chunk_type") == "effectivity"]
    assert eff, "expected Điều 426 effectivity chunks"
    assert all(".D426" in (c["path"] or "") for c in eff), {
        c["path"] for c in eff
    }
    # Near-miss titles must stay body
    false_eff = [
        c
        for c in art["chunks"]
        if c.get("chunk_type") == "effectivity"
        and any(x in (c["path"] or "") for x in (".D5", ".D6.", ".D7.", ".D60", ".D127"))
    ]
    assert not false_eff

    path_rels = art["path_relations"]
    assert len(path_rels) > 50
    # Sample: preparing crime cites Điều 109 / 113
    targets = " ".join(r["target_path"] for r in path_rels)
    assert "D109" in targets
    assert "D113" in targets or "C13" in targets
    assert all(r["source_path"] != r["target_path"] for r in path_rels)
