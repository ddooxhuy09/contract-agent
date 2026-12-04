"""Document-number collisions against SQL, using a temporary table only."""

import os
from contextlib import contextmanager

import pytest

from app.agents.preamble_citations import review_preamble
from app.infrastructure.db.connection import get_db
from app.infrastructure.db.legal_repository import PgLegalDocumentRepository

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LEGAL_REF_DB_TESTS") != "1", reason="requires local Postgres"
)


@pytest.fixture
def documents(monkeypatch):
    import app.infrastructure.db.legal_repository as repository
    import app.infrastructure.retrieval.context as context

    with get_db() as conn, conn.cursor() as cur:
        cur.execute("""
            CREATE TEMP TABLE legal_documents (
                doc_id text, doc_num text, title text, doc_type text, status_flag int,
                eff_flag text, eff_from date, eff_to date, issue_date date, source_url text
            ) ON COMMIT DROP;
            INSERT INTO legal_documents VALUES
                ('RES','12/2020/QH14','Nghị quyết Chương trình giám sát','Nghị quyết',1,
                 'Còn hiệu lực','2020-02-01',NULL,'2020-02-01',NULL),
                ('LAW','12/2020/QH14','Luật Bảo vệ dữ liệu','Luật',4,
                 'Hết hiệu lực một phần','2021-01-01',NULL,'2020-04-20',NULL);
        """)

        @contextmanager
        def shared():
            yield conn

        monkeypatch.setattr(repository, "get_db", shared)
        monkeypatch.setattr(context, "get_legal_docs", PgLegalDocumentRepository)
        try:
            yield cur
        finally:
            conn.rollback()


def test_review_resolves_each_kind_and_does_not_invent_a_date_mismatch(documents):
    text = ("Căn cứ Luật Bảo vệ dữ liệu số 12/2020/QH14 ngày 20/04/2020;\n"
            "Căn cứ Nghị quyết Chương trình giám sát số 12/2020/QH14 ngày 01/02/2020;\n")
    risks, basis = review_preamble(text, as_of_date="2026-07-01")
    assert risks == [] and basis == ["12/2020/QH14"]
    assert PgLegalDocumentRepository().find_row_by_doc_num(["12/2020/QH14"]) is None


def test_review_still_flags_wrong_date_for_the_correct_instrument(documents):
    risks, _ = review_preamble(
        "Căn cứ Luật Bảo vệ dữ liệu số 12/2020/QH14 ngày 01/02/2020;",
        as_of_date="2026-07-01",
    )
    assert any("không khớp ngày ban hành" in r for r in risks[0].reasons)
    assert risks[0].legal_citations[0].title == "Luật Bảo vệ dữ liệu"


def test_wrong_type_and_ambiguous_identity_are_not_silently_resolved(documents):
    documents.execute("""
        INSERT INTO legal_documents VALUES
            ('LAW2','12/2020/QH14','Luật Bảo vệ dữ liệu','Luật',1,
             'Còn hiệu lực','2021-01-01',NULL,'2020-05-20',NULL)
    """)
    for line in [
        "Căn cứ Luật Bảo vệ dữ liệu số 12/2020/QH14;",
        "Căn cứ Thông tư Bảo vệ dữ liệu số 12/2020/QH14 ngày 20/04/2020;",
    ]:
        risks, basis = review_preamble(line, as_of_date="2026-07-01")
        assert risks and not basis
        assert not risks[0].legal_citations
