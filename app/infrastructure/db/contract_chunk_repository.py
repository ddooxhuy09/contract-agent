from app.domain.revisions import selected_revision

from app.document.chunker import join_clause_parts
from app.domain.entities.contract import ContractChunk
from app.infrastructure.db.connection import get_db


class PgContractChunkRepository:
    def replace_for_contract(self, contract_id: str, chunks: list[ContractChunk]) -> None:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM contract_chunks WHERE contract_id = %s", (contract_id,))
                for ch in chunks:
                    cur.execute(
                        """
                        INSERT INTO contract_chunks
                            (contract_id, chunk_index, clause_number, content, embedding)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        (
                            ch.contract_id,
                            ch.chunk_index,
                            ch.clause_number,
                            ch.content,
                            ch.embedding,
                        ),
                    )

    def list_contents(self, contract_id: str) -> list[str]:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT content FROM contract_revision_chunks
                    WHERE contract_id = %s AND version_id = COALESCE(%s, (SELECT current_version_id FROM uploaded_contracts WHERE contract_id = %s), %s)
                    ORDER BY chunk_index
                    """,
                    (contract_id, selected_revision(contract_id), contract_id, contract_id + ":original"),
                )
                return [r[0] for r in cur.fetchall()]

    def list_clauses(self, contract_id: str) -> list[tuple[str | None, str]]:
        """Every Điều in document order as (clause_number, text); split parts of one Điều are joined."""
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT clause_number, content FROM contract_revision_chunks WHERE contract_id = %s AND version_id = COALESCE(%s, (SELECT current_version_id FROM uploaded_contracts WHERE contract_id = %s), %s) ORDER BY chunk_index",
                    (contract_id, selected_revision(contract_id), contract_id, contract_id + ":original"),
                )
                rows = cur.fetchall()
        groups: list[tuple[str | None, list[str]]] = []
        for number, content in rows:
            if groups and number is not None and groups[-1][0] == number:
                groups[-1][1].append(content)
            else:
                groups.append((number, [content]))
        return [(number, join_clause_parts(parts)) for number, parts in groups]

    def get_text_by_clause(self, contract_id: str, clause_number: str) -> str | None:
        """Join parts for a Điều (same clause_number), ordered by chunk_index."""
        if not clause_number:
            return None
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT content FROM contract_revision_chunks
                    WHERE contract_id = %s AND version_id = COALESCE(%s, (SELECT current_version_id FROM uploaded_contracts WHERE contract_id = %s), %s) AND clause_number = %s
                    ORDER BY chunk_index
                    """,
                    (contract_id, selected_revision(contract_id), contract_id, contract_id + ":original", str(clause_number)),
                )
                rows = [r[0] for r in cur.fetchall() if r[0]]
        if not rows:
            return None
        return join_clause_parts(rows)
