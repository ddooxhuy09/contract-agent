"""Real Postgres collaboration transactions in an isolated, disposable schema."""

from pathlib import Path
import re
from uuid import uuid4

import psycopg2
from psycopg2 import sql
from psycopg2.extras import Json
import pytest

from app.domain.entities.contract import Contract, ContractChunk
from app.domain.errors import ConflictError, NotFoundError
from app.domain.revisions import revision_scope
from app.infrastructure.db import connection
from app.infrastructure.db.collaboration_repository import PgCollaborationRepository
from app.infrastructure.db.contract_repository import PgContractRepository
from app.infrastructure.db.contract_chunk_repository import PgContractChunkRepository
from app.infrastructure.vector.pg_search import PgContractVectorSearch
from app.application.use_cases.report import BuildWorkingContract
from app.application.use_cases.collaboration import ContractCollaboration, prepare_change
from types import SimpleNamespace
import asyncio


@pytest.fixture
def isolated(monkeypatch):
    original = connection.get_connection
    try:
        admin = original()
    except psycopg2.OperationalError:
        pytest.skip("Postgres is unavailable")
    schema = "test_collaboration_" + uuid4().hex
    admin.autocommit = True
    with admin.cursor() as cur:
        cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))

    def connect():
        conn = original()
        with conn.cursor() as cur:
            cur.execute(
                sql.SQL("SET search_path TO {}, public").format(sql.Identifier(schema))
            )
        conn.commit()
        return conn

    monkeypatch.setattr(connection, "get_connection", connect)
    script = Path("schema.sql").read_text(encoding="utf-8")
    migration = script[script.index("-- Contract collaboration:") :]
    base = "\n".join(
        re.findall(
            r"CREATE TABLE IF NOT EXISTS (?:users|uploaded_contracts|contract_chunks) \(.*?;",
            script,
            re.S,
        )
    )
    try:
        with connection.get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(base)
        owner = uuid4()
        with connection.get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO users(id,email,password_hash) VALUES (%s,'test@example.invalid','unused')",
                    (str(owner),),
                )
                cur.execute(
                    "INSERT INTO uploaded_contracts(contract_id,user_id,filename,file_type,storage_key,full_text,analysis,risks) VALUES ('c',%s,'test.docx','.docx','unused','Điều 1. Cũ',%s,%s)",
                    (
                        str(owner),
                        Json({"clauses": [{"clause_number": "1"}]}),
                        Json(
                            [
                                {
                                    "clause_ref": "Điều 1",
                                    "issue": "Old risk",
                                    "severity": "warning",
                                }
                            ]
                        ),
                    ),
                )
                cur.execute(
                    "INSERT INTO contract_chunks(contract_id,chunk_index,clause_number,content,embedding) VALUES ('c',0,'1','Điều 1. Cũ',%s)",
                    ([0.1] * 1024,),
                )
        with connection.get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(migration)
                cur.execute(migration)
        yield owner
    finally:
        # Only the exact generated test schema is eligible for cleanup.
        assert schema.startswith("test_collaboration_") and len(schema) == 51
        with admin.cursor() as cur:
            cur.execute(
                sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema))
            )
        admin.close()


def test_legacy_migration_is_idempotent_and_preserves_history_thread(isolated):
    store = PgCollaborationRepository()
    assert len(store.versions("c")) == 1
    assert store.current("c")["version_id"] == "c:original"
    assert store.conversation("c", "c:default")["thread_id"] == "c"
    assert store.report("c", "c:legacy-report")["risks"][0]["item_id"]
    assert PgContractRepository().get_owned("c", uuid4()) is None
    with pytest.raises(NotFoundError):
        store.report("other", "c:legacy-report")


def test_delete_conversation_preserves_reports_and_cannot_be_resurrected(isolated):
    store = PgCollaborationRepository()
    another = store.create_conversation("c", "neutral")
    token = store.claim_conversation("c:default", True)
    with pytest.raises(ConflictError):
        store.delete_conversation("c", "c:default")
    store.claim_conversation("c:default", False, token)
    with pytest.raises(NotFoundError):
        store.delete_conversation("other", "c:default")
    store.delete_conversation("c", "c:default")
    with pytest.raises(NotFoundError):
        store.conversation("c", "c:default")
    with pytest.raises(ConflictError):
        store.claim_conversation("c:default", True)
    assert [c["conversation_id"] for c in store.conversations("c")] == [another["conversation_id"]]
    assert len(store.versions("c")) == 1
    # Run the same startup migration again: the tombstone must survive.
    script = Path("schema.sql").read_text(encoding="utf-8")
    with connection.get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(script[script.index("-- Contract collaboration:"):])
    with pytest.raises(NotFoundError):
        store.conversation("c", "c:default")


def test_delete_owned_contract_removes_only_its_related_rows(isolated):
    repo, store = PgContractRepository(), PgCollaborationRepository()
    repo.upsert(Contract(contract_id="other", user_id=isolated, filename="other.docx", file_type=".docx", storage_key="other", full_text="Điều 1. Khác"))
    with pytest.raises(NotFoundError):
        repo.delete_owned("c", uuid4())
    token = store.claim_conversation("c:default", True)
    with pytest.raises(ConflictError):
        repo.delete_owned("c", isolated)
    store.claim_conversation("c:default", False, token)
    store.save_proposal(dict(proposal_id="p", contract_id="c", conversation_id="c:default", version_id="c:original"))
    store.stage("c", "new", "c:original", "Điều 1. Mới", "c:default", [], [])
    assert repo.delete_owned("c", isolated) == "unused"
    assert repo.get_owned("c", isolated) is None
    assert repo.get_owned("other", isolated) is not None
    assert store.conversations("c") == []
    assert store.versions("c") == []
    with pytest.raises(NotFoundError):
        store.proposal("c", "p")


def test_revision_reads_export_and_compare_and_swap(isolated):
    store = PgCollaborationRepository()
    repo = PgContractRepository()
    chunks = PgContractChunkRepository()
    conv = store.create_conversation("c", "party_b")
    assert conv["thread_id"] != "c"
    attempt = store.begin_application("c", "op", "fingerprint")["attempt_id"]
    ch = ContractChunk(
        contract_id="c",
        chunk_index=0,
        clause_number="1",
        content="Điều 1. Mới",
        embedding=[0.2] * 1024,
    )
    store.stage("c", "new", "c:original", ch.content, conv["conversation_id"], [], [ch])
    assert chunks.get_text_by_clause("c", "1") == "Điều 1. Cũ"
    with revision_scope("c", "new"):
        assert chunks.get_text_by_clause("c", "1") == "Điều 1. Mới"
        assert chunks.list_contents("c") == ["Điều 1. Mới"]
        assert chunks.list_clauses("c") == [("1", "Điều 1. Mới")]
        search = PgContractVectorSearch(
            type("Embedder", (), {"embed_query": lambda self, q: [0.2] * 1024})()
        )
        assert search.search("test", "c", 1)[0].content == "Điều 1. Mới"
    result = store.publish(
        "c",
        "new",
        "c:original",
        {"clauses": [{"clause_number": "1"}]},
        [],
        conv["conversation_id"],
        [],
        "op",
        attempt,
    )
    assert chunks.get_text_by_clause("c", "1") == "Điều 1. Mới"
    assert repo.get("c").full_text == "Điều 1. Mới"
    assert (
        BuildWorkingContract(repo, store).execute("c", isolated)["text"]
        == "Điều 1. Mới"
    )
    assert (
        BuildWorkingContract(repo, store).execute("c", isolated, "c:legacy-report")[
            "text"
        ]
        == "Điều 1. Cũ"
    )
    assert (
        store.begin_application("c", "op", "fingerprint")["report_id"]
        == result["report_id"]
    )
    with pytest.raises(ConflictError):
        store.begin_application("c", "op", "different")
    with pytest.raises(ConflictError):
        store.publish(
            "c", "new", "c:original", {}, [], conv["conversation_id"], [], "op-other"
        )
    assert len(store.versions("c")) == 2
    assert store.report("c", "c:legacy-report")["risks"][0]["issue"] == "Old risk"


def test_reanalysis_creates_report_without_mutating_original_and_conversation_claim(
    isolated,
):
    repo = PgContractRepository()
    store = PgCollaborationRepository()
    report = {"clauses": [{"clause_number": "1"}], "version_id": "c:original"}
    repo.save_analysis("c", report, [])
    assert len(store.versions("c")) == 2
    assert store.version("c", "c:original")["full_text"] == "Điều 1. Cũ"
    store.claim_conversation("c:default", True)
    with pytest.raises(ConflictError):
        store.claim_conversation("c:default", True)
    store.claim_conversation("c:default", False)
    store.claim_conversation("c:default", True)
    store.claim_conversation("c:default", False)
    with pytest.raises(ConflictError):
        repo.save_analysis("c", {"version_id": "foreign"}, [])


def test_upload_initializes_default_chat_and_original_version(isolated):
    repo = PgContractRepository()
    store = PgCollaborationRepository()
    repo.upsert(
        Contract(
            contract_id="upload",
            user_id=isolated,
            filename="x.docx",
            file_type=".docx",
            storage_key="unused",
            full_text="Điều 1. Gốc",
        )
    )
    assert store.version("upload", "upload:original")["full_text"] == "Điều 1. Gốc"
    assert store.conversation("upload", "upload:default")["thread_id"] == "upload"


def test_expired_workers_cannot_release_new_lock_or_publish_after_retry(isolated):
    store=PgCollaborationRepository()
    first=store.claim_conversation('c:default',True)
    old=store.begin_application('c','op','same')['attempt_id']
    with connection.get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE contract_conversations SET updated_at=NOW()-INTERVAL '31 minutes' WHERE conversation_id='c:default'")
            cur.execute("UPDATE contract_applications SET updated_at=NOW()-INTERVAL '31 minutes' WHERE operation_id='op'")
    second=store.claim_conversation('c:default',True)
    new=store.begin_application('c','op','same')['attempt_id']
    assert first!=second and old!=new
    store.claim_conversation('c:default',False,first)
    with pytest.raises(ConflictError):store.claim_conversation('c:default',True)
    store.stage('c','new','c:original','Điều 1. Mới','c:default',[],[])
    with pytest.raises(ConflictError):store.publish('c','new','c:original',{},[],'c:default',[],'op',old)
    store.fail_application('op',old)
    assert store.publish('c','new','c:original',{},[],'c:default',[],'op',new)['version_id']=='new'
    store.claim_conversation('c:default',False,second)


def test_edit_review_apply_report_and_retry_end_to_end(isolated):
    store = PgCollaborationRepository()
    repo = PgContractRepository()
    text = 'Điều 1. Mới\nTrả lương ngày 5.'
    store.save_proposal(dict(
        **prepare_change('Điều 1. Cũ', dict(kind='replace', clause_number='1', revised_text=text)),
        proposal_id='draft', contract_id='c', conversation_id='c:default', version_id='c:original',
    ))

    async def answer(*args, **kwargs):
        return dict(answer='Đã đối chiếu.', legal_sources=[dict(path='law.D1')])

    async def run(full_text, contract_id, provider):
        assert full_text.startswith(text)
        assert PgContractChunkRepository().get_text_by_clause('c', '1').startswith(text)
        # The new revision is staged; the public report still points to the old text.
        assert repo.get('c').full_text == 'Điều 1. Cũ'
        assert len(store.versions('c')) == 1
        return dict(clauses=[dict(clause_number='1', summary=text)]), []

    async def history(*args, **kwargs):
        return []

    uc = ContractCollaboration(repo, store, SimpleNamespace(answer=answer, history=history),
        SimpleNamespace(run=run), SimpleNamespace(embed_documents=lambda texts: [[0.2] * 1024 for _ in texts]))
    reviewed = asyncio.run(uc.review('c', isolated, 'c:default', [dict(proposal_id='draft', revised_text=text)], 'fake'))
    assert len(store.versions('c')) == 1
    assert store.current('c')['version_id'] == 'c:original'
    pids = [p['proposal_id'] for p in reviewed['proposals']]
    result = asyncio.run(uc.apply('c', isolated, 'c:default', reviewed['version_id'], pids, 'apply-once', 'fake'))
    assert result['version_id'] != 'c:original'
    assert result['analysis']['version_id'] == result['version_id']
    assert result['analysis']['report_id'] == result['report_id']
    assert store.current('c') == dict(version_id=result['version_id'], report_id=result['report_id'])
    assert store.report('c', result['report_id'])['full_text'].startswith(text)
    assert store.report('c', 'c:legacy-report')['full_text'] == 'Điều 1. Cũ'
    assert store.proposal('c', 'draft')['applied_version_id'] == result['version_id']
    assert store.proposal('c', pids[0])['applied_version_id'] == result['version_id']
    assert asyncio.run(uc.apply('c', isolated, 'c:default', reviewed['version_id'], pids, 'apply-once', 'fake')) == result
    assert len(store.versions('c')) == 2
    repo.save_analysis('c', dict(clauses=[dict(clause_number='1')], version_id=result['version_id']), [])
    transitions = asyncio.run(uc.history('c', isolated, 'c:default'))['transitions']
    assert len(transitions) == 1 and transitions[0]['report_id'] == result['report_id']
