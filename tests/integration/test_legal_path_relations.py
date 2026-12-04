"""Opt-in SQL checks; temporary tables shadow corpus tables and are rolled back."""

import os
import json
from contextlib import contextmanager

import pytest

from app.infrastructure.db.connection import get_db
from app.infrastructure.db.legal_repository import _amendment_paths, _cited_paths

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LEGAL_REF_DB_TESTS") != "1", reason="requires local Postgres"
)


@pytest.fixture
def cursor():
    with get_db() as conn, conn.cursor() as cur:
        cur.execute("""
            CREATE TEMP TABLE legal_embeddings(path ltree PRIMARY KEY) ON COMMIT DROP;
            CREATE TEMP TABLE legal_path_relations(source_path ltree,target_path ltree,ref_type text) ON COMMIT DROP;
            CREATE INDEX ON legal_embeddings USING gist(path);
            CREATE INDEX ON legal_path_relations USING gist(source_path);
            CREATE INDEX ON legal_path_relations USING gist(target_path);
            INSERT INTO legal_embeddings VALUES ('SRC.D1.K1'),('OTHER.D3.K2.a'),('OTHER.D3.K2.b'),('NEW.D1.a'),('OLD.D4.K1'),('UNKNOWN.D2');
            INSERT INTO legal_path_relations VALUES
                ('SRC.D1.K1','OTHER.D3.K2','dan_chieu'),
                ('NEW.D1','OLD.D4','sua_doi'),
                ('SRC.D1.K1','UNKNOWN.D2','loai_12');
        """)
        try:
            yield cur
        finally:
            conn.rollback()


def test_cross_citations_are_forward_only_and_hydrate_children(cursor):
    assert _cited_paths(cursor, ["SRC.D1.K1"], 80) == ["OTHER.D3.K2.a", "OTHER.D3.K2.b"]
    assert _cited_paths(cursor, ["OTHER.D3.K2.a"], 80) == []
    assert _cited_paths(cursor, ["SRC.D1.K1"], 1) == ["OTHER.D3.K2.a"]


def test_amendments_walk_both_directions_and_preserve_original_edge(cursor):
    paths, relations = _amendment_paths(cursor, ["OLD.D4.K1"], 80)
    assert paths == ["NEW.D1.a"]
    assert relations == [
        dict(
            path="NEW.D1.a",
            source_path="NEW.D1",
            target_path="OLD.D4",
            ref_type="sua_doi",
        )
    ]
    assert _amendment_paths(cursor, ["NEW.D1.a"], 80)[0] == ["OLD.D4.K1"]
    assert _amendment_paths(cursor, ["SRC.D1.K1"], 80) == ([], [])


def test_expansion_is_bounded_and_uses_index_probes(cursor):
    cursor.execute(
        "INSERT INTO legal_embeddings SELECT ('MANY.D1.K'||n)::ltree FROM generate_series(1,50) n"
    )
    cursor.execute(
        "INSERT INTO legal_path_relations VALUES ('SRC.D1.K1','MANY.D1','bai_bo')"
    )
    assert len(_amendment_paths(cursor, ["SRC.D1.K1"], 80)[0]) == 6
    assert _amendment_paths(cursor, ["SRC.D1.K1"], 0) == ([], [])
    cursor.execute("SET LOCAL enable_seqscan=off")
    cursor.execute(
        "EXPLAIN SELECT path FROM legal_embeddings WHERE path <@ 'MANY.D1'::ltree ORDER BY nlevel(path),path LIMIT 6"
    )
    assert "Index" in "\n".join(r[0] for r in cursor.fetchall())


def test_rebuild_dry_run_backup_idempotency_and_rollback(monkeypatch, tmp_path):
    from scripts import rebuild_internal_refs as rebuild

    with get_db() as conn, conn.cursor() as cur:
        cur.execute("""
            CREATE TEMP TABLE legal_documents(doc_id text,doc_num text,path ltree,title text,doc_type text);
            CREATE TEMP TABLE legal_embeddings(doc_id text,path ltree,chunk_type text,chunk_text text);
            CREATE TEMP TABLE legal_path_relations(id bigserial,source_path ltree,target_path ltree,ref_type text,
                UNIQUE(source_path,target_path,ref_type));
            INSERT INTO legal_documents VALUES ('SRC','1/2020/QH14','SRC','Luật số 1/2020/QH14','Luật'),('TARGET','2/2020/QH14','TARGET','Luật số 2/2020/QH14','Luật');
            INSERT INTO legal_embeddings VALUES ('SRC','SRC.D1','body','Theo Điều 3 Luật số 2/2020/QH14.'),('TARGET','TARGET.D3.K1','body','Nội dung');
            INSERT INTO legal_path_relations(source_path,target_path,ref_type) VALUES ('SRC.D1','2_2020_QH14_TARGET.D3','sua_doi');
        """)
        conn.commit()

        @contextmanager
        def shared():
            yield conn

        monkeypatch.setattr(rebuild, "get_db", shared)
        dry = tmp_path / "dry"
        assert (
            rebuild.main(["--scope", "all", "--dry-run", "--report-dir", str(dry)]) == 0
        )
        cur.execute(
            "SELECT source_path::text,target_path::text,ref_type FROM legal_path_relations"
        )
        original = cur.fetchall()
        assert original == [("SRC.D1", "2_2020_QH14_TARGET.D3", "sua_doi")]
        cur.execute("SET default_transaction_read_only=off")
        conn.commit()
        write = tmp_path / "write"
        assert rebuild.main(["--scope", "all", "--report-dir", str(write)]) == 0
        assert (write / "relations_before.csv").read_text().count("sua_doi") == 1
        cur.execute(
            "SELECT source_path::text,target_path::text,ref_type FROM legal_path_relations ORDER BY ref_type"
        )
        assert cur.fetchall() == [
            ("SRC.D1", "TARGET.D3", "dan_chieu"),
            ("SRC.D1", "TARGET.D3", "sua_doi"),
        ]
        repeat = tmp_path / "repeat"
        assert (
            rebuild.main(["--scope", "all", "--dry-run", "--report-dir", str(repeat)])
            == 0
        )
        stats = json.loads((repeat / "summary.json").read_text())["stats"]
        assert stats["citations_added"] == stats["citations_removed"] == 0
        assert stats.get("legacy_edges_repaired", 0) == 0
        cur.execute("SET default_transaction_read_only=off")
        conn.commit()
        assert (
            rebuild.main(
                ["--scope", "internal", "--report-dir", str(tmp_path / "internal")]
            )
            == 0
        )
        cur.execute(
            "SELECT count(*) FROM legal_path_relations WHERE ref_type='dan_chieu'"
        )
        assert (
            cur.fetchone()[0] == 1
        )  # internal-only rebuild preserves cross-document citations
        conn.commit()
        resumed = tmp_path / "resumed"
        assert (
            rebuild.main(
                [
                    "--scope",
                    "all",
                    "--audit-only",
                    "--after-root",
                    "SRC",
                    "--report-dir",
                    str(resumed),
                ]
            )
            == 0
        )
        assert (
            json.loads((resumed / "summary.json").read_text())["stats"][
                "documents_processed"
            ]
            == 1
        )
        cur.execute("SET default_transaction_read_only=off")
        conn.commit()
        selected_file = tmp_path / "selected.csv"
        selected_file.write_text(
            "source_path,reason\nTARGET.D3,missing_provision\n", encoding="utf-8"
        )
        selected_report = tmp_path / "selected-report"
        assert (
            rebuild.main(
                [
                    "--scope",
                    "all",
                    "--audit-only",
                    "--findings-file",
                    str(selected_file),
                    "--report-dir",
                    str(selected_report),
                ]
            )
            == 0
        )
        assert (
            json.loads((selected_report / "summary.json").read_text())["stats"][
                "documents_processed"
            ]
            == 1
        )
        cur.execute("SET default_transaction_read_only=off")
        conn.commit()
        with pytest.raises(FileExistsError):
            rebuild.main(["--report-dir", str(write)])

        class FailingCursor:
            def __enter__(self):
                self.inner = conn.cursor()
                return self

            def __exit__(self, *args):
                self.inner.close()

            def execute(self, sql, params=None):
                if sql.startswith("DELETE FROM legal_path_relations") and params == (
                    "SRC",
                ):
                    self.inner.execute("SELECT 1/0")
                return self.inner.execute(sql, params)

            def __getattr__(self, name):
                return getattr(self.inner, name)

        class FailingConnection:
            def cursor(self):
                return FailingCursor()

            def __getattr__(self, name):
                return getattr(conn, name)

        @contextmanager
        def failing():
            yield FailingConnection()

        # Force an actual replacement, then fail after it starts: the original survives.
        cur.execute(
            "UPDATE legal_embeddings SET chunk_text='Không dẫn chiếu' WHERE path='SRC.D1'"
        )
        conn.commit()
        monkeypatch.setattr(rebuild, "get_db", failing)
        failed = tmp_path / "failed"
        assert rebuild.main(["--scope", "all", "--report-dir", str(failed)]) == 2
        assert json.loads((failed / "summary.json").read_text())["failed_roots"] == [
            "SRC"
        ]
        cur.execute(
            "SELECT count(*) FROM legal_path_relations WHERE ref_type='dan_chieu'"
        )
        assert cur.fetchone()[0] == 1
