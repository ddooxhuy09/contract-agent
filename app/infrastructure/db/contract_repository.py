from uuid import uuid4
from app.domain.errors import ConflictError, NotFoundError
from app.domain.revisions import identify_report

from typing import Any
from uuid import UUID

from psycopg2.extras import Json

from app.domain.entities.contract import Contract
from app.infrastructure.db.connection import get_db


class PgContractRepository:
    def delete_owned(self, contract_id: str, user_id: UUID) -> str:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT storage_key FROM uploaded_contracts WHERE contract_id=%s AND user_id=%s FOR UPDATE", (contract_id, user_id))
                row = cur.fetchone()
                if row is None:
                    raise NotFoundError("Không tìm thấy hợp đồng.")
                cur.execute("SELECT busy FROM contract_conversations WHERE contract_id=%s FOR UPDATE", (contract_id,))
                if any(item[0] for item in cur.fetchall()):
                    raise ConflictError("Hợp đồng đang có cuộc hội thoại xử lý. Chờ hoàn tất trước khi xóa.")
                cur.execute("SELECT 1 FROM contract_applications WHERE contract_id=%s AND status='running'", (contract_id,))
                if cur.fetchone():
                    raise ConflictError("Hợp đồng đang áp dụng thay đổi. Chờ hoàn tất trước khi xóa.")
                # Existing schema cascades only this contract's chunks, snapshots and collaboration rows.
                cur.execute("DELETE FROM uploaded_contracts WHERE contract_id=%s AND user_id=%s", (contract_id, user_id))
                return row[0]
    def upsert(self, contract: Contract) -> None:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO uploaded_contracts (
                        contract_id, user_id, filename, file_type, storage_key,
                        full_text, status, message, chunk_count, analysis, risks
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (contract_id) DO UPDATE SET
                        filename = EXCLUDED.filename,
                        file_type = EXCLUDED.file_type,
                        storage_key = EXCLUDED.storage_key,
                        full_text = COALESCE(EXCLUDED.full_text, uploaded_contracts.full_text),
                        status = EXCLUDED.status,
                        message = EXCLUDED.message,
                        chunk_count = EXCLUDED.chunk_count,
                        updated_at = NOW()
                    """,
                    (
                        contract.contract_id,
                        contract.user_id,
                        contract.filename,
                        contract.file_type,
                        contract.storage_key,
                        contract.full_text,
                        contract.status,
                        contract.message,
                        contract.chunk_count,
                        Json(contract.analysis) if contract.analysis is not None else None,
                        Json(contract.risks) if contract.risks is not None else None,
                    ),
                )
                cur.execute("INSERT INTO contract_versions(version_id,contract_id,full_text,reason) VALUES (%s,%s,%s,'Bản tải lên') ON CONFLICT DO NOTHING", (contract.contract_id + ':original', contract.contract_id, contract.full_text or ''))
                cur.execute("UPDATE uploaded_contracts SET current_version_id=COALESCE(current_version_id,%s) WHERE contract_id=%s", (contract.contract_id + ':original', contract.contract_id))
                cur.execute("INSERT INTO contract_conversations(conversation_id,contract_id,thread_id,version_id) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING", (contract.contract_id + ':default', contract.contract_id, contract.contract_id, contract.contract_id + ':original'))

    def get(self, contract_id: str) -> Contract | None:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT contract_id, user_id, filename, file_type, storage_key, COALESCE((SELECT v.full_text FROM contract_versions v WHERE v.version_id=uploaded_contracts.current_version_id), full_text) AS full_text,
                           status, message, chunk_count, analysis, risks, created_at, updated_at
                    FROM uploaded_contracts WHERE contract_id = %s
                    """,
                    (contract_id,),
                )
                row = cur.fetchone()
        return self._row(row) if row else None

    def get_owned(self, contract_id: str, user_id: UUID) -> Contract | None:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT contract_id, user_id, filename, file_type, storage_key, COALESCE((SELECT v.full_text FROM contract_versions v WHERE v.version_id=uploaded_contracts.current_version_id), full_text) AS full_text,
                           status, message, chunk_count, analysis, risks, created_at, updated_at
                    FROM uploaded_contracts
                    WHERE contract_id = %s AND user_id = %s
                    """,
                    (contract_id, user_id),
                )
                row = cur.fetchone()
        return self._row(row) if row else None

    def list_by_user(self, user_id: UUID) -> list[Contract]:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT contract_id, user_id, filename, file_type, storage_key, COALESCE((SELECT v.full_text FROM contract_versions v WHERE v.version_id=uploaded_contracts.current_version_id), full_text) AS full_text,
                           status, message, chunk_count, analysis, risks, created_at, updated_at
                    FROM uploaded_contracts
                    WHERE user_id = %s
                    ORDER BY created_at DESC
                    """,
                    (user_id,),
                )
                rows = cur.fetchall()
        return [self._row(r) for r in rows]

    def save_analysis(self, contract_id: str, analysis: dict[str, Any], risks: list[Any]) -> None:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT current_version_id FROM uploaded_contracts WHERE contract_id=%s FOR UPDATE", (contract_id,))
                version_id = cur.fetchone()[0]
                if analysis.get("version_id") and analysis["version_id"] != version_id:
                    raise ConflictError("Hợp đồng đã có phiên bản mới. Vui lòng phân tích lại.")
                report_id = str(uuid4())
                identify_report(analysis, risks, version_id, report_id)
                cur.execute("INSERT INTO contract_reports(report_id,contract_id,version_id,analysis,risks) VALUES (%s,%s,%s,%s,%s)", (report_id, contract_id, version_id, Json(analysis), Json(risks)))
                cur.execute("UPDATE uploaded_contracts SET status='analyzed',analysis=%s,risks=%s,updated_at=NOW() WHERE contract_id=%s", (Json(analysis), Json(risks), contract_id))

    @staticmethod
    def _row(row) -> Contract:
        if row[9]:
            identify_report(row[9], row[10] or [], row[9].get("version_id") or row[0] + ":original", row[9].get("report_id") or row[0] + ":legacy-report")
        return Contract(
            contract_id=row[0],
            user_id=row[1],
            filename=row[2],
            file_type=row[3],
            storage_key=row[4],
            full_text=row[5],
            status=row[6],
            message=row[7],
            chunk_count=row[8] or 0,
            analysis=row[9],
            risks=row[10],
            created_at=row[11],
            updated_at=row[12],
        )
