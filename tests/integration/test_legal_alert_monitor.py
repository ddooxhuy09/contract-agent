"""Opt-in real SQL tests; temporary tables shadow production names and are rolled back."""
import os
from contextlib import contextmanager

import pytest

from app.infrastructure.db.connection import get_connection
from app.infrastructure.db.legal_repository import PgLegalChunkRepository

pytestmark = pytest.mark.skipif(os.getenv("RUN_LEGAL_ALERT_DB_TESTS") != "1", reason="opt-in temporary DB test")


@pytest.fixture
def database(monkeypatch):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""CREATE TEMP TABLE uploaded_contracts (
                contract_id text PRIMARY KEY, user_id uuid, filename text, file_type text, storage_key text,
                full_text text, status text, message text, chunk_count integer, analysis jsonb, risks jsonb,
                created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now());
                INSERT INTO uploaded_contracts(contract_id,user_id,filename,analysis,risks)
                VALUES ('owned','00000000-0000-0000-0000-000000000001','test.docx','{"clauses":[1]}','[]');
            """)
            for table in ("legal_parts", "legal_chapters", "legal_sections", "legal_sub_sections", "legal_articles", "legal_clauses", "legal_points"):
                cur.execute(f"CREATE TEMP TABLE {table}(path ltree, eff_to date)")
            cur.execute("INSERT INTO legal_articles VALUES ('LAW.D7','2027-01-01'); INSERT INTO legal_clauses VALUES ('LAW.D8.K2','2027-02-01')")
        @contextmanager
        def same_connection():
            yield conn
        monkeypatch.setattr("app.infrastructure.db.contract_repository.get_db", same_connection)
        monkeypatch.setattr("app.infrastructure.db.legal_repository.get_db", same_connection)
        yield conn
    finally:
        conn.rollback()
        conn.close()




def test_citation_child_inherits_ancestor_expiry_without_other_article_bleed(database):
    found = PgLegalChunkRepository().find_expiring_provisions(["LAW.D7.K1", "LAW.D8.K1", "LAW.D8.K2.a"])
    assert {(row["evidence_path"], row["provision_path"]) for row in found} == {
        ("LAW.D7.K1", "LAW.D7"), ("LAW.D8.K2.a", "LAW.D8.K2"),
    }
