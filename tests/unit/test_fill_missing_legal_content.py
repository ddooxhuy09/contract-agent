from contextlib import contextmanager
import json

import pytest

from scripts.fill_missing_legal_content import (
    read_requests,
    make_plan,
    source_slug,
    validate_download,
    main,
)


def test_requests_merge_case_duplicates_and_sort(tmp_path):
    source = tmp_path / "input.csv"
    source.write_text(
        "reason,identifier,occurrences\nmissing_content,56/2024/QH15,3\nmissing_content,56/2024/qh15,4\nmissing_document,other,9\nmissing_content,1/2020/TT-BNV,2\n",
        encoding="utf-8",
    )
    assert read_requests(source) == [
        dict(identifier="56/2024/QH15", occurrences=7),
        dict(identifier="1/2020/TT-BNV", occurrences=2),
    ]


def test_plan_never_picks_duplicate_number_based_on_available_content():
    docs = [
        dict(
            doc_id=d, doc_num="1/2020/QH14", title="Luật số 1/2020/QH14", source_url=""
        )
        for d in ["a", "b"]
    ]
    assert (
        make_plan([dict(identifier="1/2020/QH14", occurrences=2)], docs, {"b"})[0][
            "status"
        ]
        == "ambiguous_metadata"
    )
    assert (
        make_plan([dict(identifier="1/2020/QH14", occurrences=2)], docs[:1], {"a"})[0][
            "status"
        ]
        == "already_populated"
    )


def test_source_rejects_wrong_host_and_id():
    doc = dict(
        doc_id="123",
        title="Luật",
        source_url="https://evil.test/van-ban/chi-tiet/luat--123",
    )
    with pytest.raises(ValueError):
        source_slug(doc)
    doc["source_url"] = "https://vbpl.vn/van-ban/chi-tiet/luat--456"
    with pytest.raises(ValueError):
        source_slug(doc)
    doc["source_url"] = "https://vbpl.vn/van-ban/chi-tiet/luat--123?tabs=toan-van"
    assert source_slug(doc) == "luat--123"


@pytest.mark.parametrize(
    "meta,text",
    [
        (dict(doc_id="wrong", doc_num="1/2020/QH14"), "body"),
        (dict(doc_id="123", doc_num="2/2020/QH14"), "body"),
        (dict(doc_id="123", doc_num="1/2020/QH14"), "   "),
    ],
)
def test_download_requires_both_identity_and_nonempty_body(meta, text):
    with pytest.raises(ValueError):
        validate_download(meta, text, dict(doc_id="123", doc_num="1/2020/QH14"))


def test_dry_run_never_downloads_or_initializes_embedder(monkeypatch, tmp_path):
    from scripts import fill_missing_legal_content as module
    from app.infrastructure.db import connection

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql):
            self.sql = sql

        def fetchall(self):
            return (
                [("123", "1/2020/QH14", "Luật số 1/2020/QH14", "")]
                if "legal_documents" in self.sql
                else []
            )

    class Conn:
        def cursor(self):
            return Cursor()

    @contextmanager
    def db():
        yield Conn()

    monkeypatch.setattr(connection, "get_db", db)
    monkeypatch.setattr(
        module, "prepare_folder", lambda *args: pytest.fail("dry-run downloaded")
    )
    source = tmp_path / "input.csv"
    source.write_text(
        "reason,identifier,occurrences\nmissing_content,1/2020/QH14,2\n",
        encoding="utf-8",
    )
    output = tmp_path / "output"
    assert main([str(source), "--output", str(output)]) == 0
    assert json.loads((output / "summary.json").read_text()) == dict(
        mode="dry-run", requests=1, attempted=0, counts=dict(ready=1), llm_calls=0
    )


def test_download_only_uses_cache_without_network(monkeypatch, tmp_path):
    import sys
    from scripts import fill_missing_legal_content as module
    from scripts.crawl_vbpl import common
    from app.infrastructure.legal_corpus import assemble
    # A valid cache must work in the API image without optional crawler dependencies.
    monkeypatch.setitem(sys.modules, "scripts.crawl_vbpl.convert", None)

    folder = tmp_path / "documents" / "123"
    folder.mkdir(parents=True)
    (folder / "thuoc_tinh.json").write_text(
        json.dumps(dict(doc_id="123", doc_num="1/2020/QH14"))
    )
    (folder / "van_ban.md").write_text("Điều 1. Nội dung", encoding="utf-8")
    (folder / "luoc_do.json").write_text("{}")
    monkeypatch.setattr(
        common,
        "fetch_document_detail",
        lambda *args: pytest.fail("cached download fetched"),
    )
    expected = dict(chunks=[dict(chunk_type="body", chunk_text="Nội dung")])
    monkeypatch.setattr(assemble, "load_document_folder", lambda folder: expected)
    assert (
        module.prepare_folder(dict(doc_id="123", doc_num="1/2020/QH14"), tmp_path, 2)
        == expected
    )


def test_missing_session_stops_batch_before_repeated_attempts(monkeypatch, tmp_path):
    from scripts import fill_missing_legal_content as module
    from app.infrastructure.db import connection

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql):
            self.sql = sql

        def fetchall(self):
            return (
                [
                    ("1", "1/2020/QH14", "Luật số 1/2020/QH14", ""),
                    ("2", "2/2020/QH14", "Luật số 2/2020/QH14", ""),
                ]
                if "legal_documents" in self.sql
                else []
            )

    class Conn:
        def cursor(self):
            return Cursor()

    @contextmanager
    def db():
        yield Conn()

    attempts = []

    def unavailable(*args):
        attempts.append(1)
        raise RuntimeError("VBPL_COOKIE env var is required. Set it locally.")

    monkeypatch.setattr(connection, "get_db", db)
    monkeypatch.setattr(module, "prepare_folder", unavailable)
    source = tmp_path / "input.csv"
    source.write_text(
        "reason,identifier,occurrences\nmissing_content,1/2020/QH14,2\nmissing_content,2/2020/QH14,1\n",
        encoding="utf-8",
    )
    output = tmp_path / "output"
    assert main([str(source), "--output", str(output), "--apply"]) == 2
    assert attempts == [1]
    rows = json.loads((output / "results.json").read_text())
    assert [r["status"] for r in rows] == ["failed", "blocked_setup"]
    assert all(r["error_code"] == "missing_VBPL_COOKIE" for r in rows)
