"""Postgres snapshots and short compare-and-swap transactions for collaboration."""

from uuid import uuid4
from psycopg2.extras import Json, RealDictCursor
from app.domain.errors import ConflictError, NotFoundError
from app.domain.revisions import identify_report
from app.infrastructure.db.connection import get_db


class PgCollaborationRepository:
    def _rows(self, sql, args):
        with get_db() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(sql, args)
                return [dict(r) for r in cur.fetchall()]

    def _one(self, sql, args):
        rows = self._rows(sql, args)
        if not rows:
            raise NotFoundError("Không tìm thấy dữ liệu trong hợp đồng này.")
        return rows[0]

    def current(self, contract_id):
        return self._one(
            "SELECT current_version_id AS version_id, COALESCE(analysis->>'report_id',CASE WHEN analysis IS NOT NULL THEN contract_id || ':legacy-report' END) AS report_id FROM uploaded_contracts WHERE contract_id=%s",
            (contract_id,),
        )

    def versions(self, contract_id):
        return self._rows(
            "SELECT r.report_id,r.version_id,r.created_at,v.parent_id,v.reason,v.conversation_id,v.changes FROM contract_reports r JOIN contract_versions v USING(version_id) WHERE r.contract_id=%s ORDER BY r.created_at DESC,r.report_id",
            (contract_id,),
        )

    def version(self, contract_id, version_id):
        return self._one(
            "SELECT * FROM contract_versions WHERE contract_id=%s AND version_id=%s",
            (contract_id, version_id),
        )

    def report(self, contract_id, report_id):
        row = self._one(
            "SELECT r.*,v.full_text,v.parent_id,v.reason,v.conversation_id,v.changes FROM contract_reports r JOIN contract_versions v USING(version_id) WHERE r.contract_id=%s AND r.report_id=%s",
            (contract_id, report_id),
        )
        identify_report(
            row["analysis"], row["risks"], row["version_id"], row["report_id"]
        )
        return row

    def conversations(self, contract_id):
        return self._rows(
            "SELECT * FROM contract_conversations WHERE contract_id=%s AND deleted_at IS NULL ORDER BY updated_at DESC",
            (contract_id,),
        )

    def conversation(self, contract_id, conversation_id):
        return self._one(
            "SELECT * FROM contract_conversations WHERE contract_id=%s AND conversation_id=%s AND deleted_at IS NULL",
            (contract_id, conversation_id),
        )

    def create_conversation(self, contract_id, perspective):
        cid = str(uuid4())
        self._rows(
            "INSERT INTO contract_conversations(conversation_id,contract_id,thread_id,perspective,version_id) SELECT %s,contract_id,%s,%s,current_version_id FROM uploaded_contracts WHERE contract_id=%s RETURNING conversation_id",
            (cid, "chat:" + cid, perspective, contract_id),
        )
        return self.conversation(contract_id, cid)

    def delete_conversation(self, contract_id, conversation_id):
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT busy FROM contract_conversations WHERE contract_id=%s AND conversation_id=%s AND deleted_at IS NULL FOR UPDATE", (contract_id, conversation_id))
                row = cur.fetchone()
                if row is None:
                    raise NotFoundError("Không tìm thấy cuộc hội thoại.")
                if row[0]:
                    raise ConflictError("Cuộc hội thoại đang xử lý. Chờ hoàn tất trước khi xóa.")
                # Keep version/proposal provenance; a tombstone also prevents bootstrap resurrecting the default thread.
                cur.execute("UPDATE contract_conversations SET deleted_at=NOW() WHERE contract_id=%s AND conversation_id=%s", (contract_id, conversation_id))

    def claim_conversation(self, conversation_id, busy, token=None):
        if busy:
            token = str(uuid4())
            rows = self._rows(
                "UPDATE contract_conversations SET busy=TRUE,busy_token=%s,updated_at=NOW() WHERE conversation_id=%s AND deleted_at IS NULL AND (busy=FALSE OR updated_at<NOW()-INTERVAL '30 minutes') RETURNING conversation_id",
                (token, conversation_id),
            )
            if not rows:
                raise ConflictError(
                    "Cuộc trò chuyện đang xử lý một yêu cầu. Vui lòng chờ."
                )
            return token
        self._rows(
            "UPDATE contract_conversations SET busy=FALSE,busy_token=NULL WHERE conversation_id=%s AND (busy_token=%s OR %s IS NULL) RETURNING conversation_id",
            (conversation_id, token, token),
        )

    def touch(self, conversation_id, title, version_id):
        self._rows(
            "UPDATE contract_conversations SET title=CASE WHEN title IN ('Cuộc trò chuyện mới','Hội thoại trước đây') THEN %s ELSE title END,version_id=%s,updated_at=NOW() WHERE conversation_id=%s RETURNING conversation_id",
            (title[:100], version_id, conversation_id),
        )

    def save_proposal(self, proposal):
        self._rows(
            "INSERT INTO contract_proposals(proposal_id,contract_id,conversation_id,version_id,payload) VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING proposal_id",
            (
                proposal["proposal_id"],
                proposal["contract_id"],
                proposal["conversation_id"],
                proposal["version_id"],
                Json(proposal),
            ),
        )
        return proposal

    def proposal(self, contract_id, proposal_id):
        row = self._one(
            "SELECT payload,applied_version_id FROM contract_proposals WHERE contract_id=%s AND proposal_id=%s",
            (contract_id, proposal_id),
        )
        return {**row["payload"], "applied_version_id": row["applied_version_id"]}

    def begin_application(self, contract_id, operation_id, fingerprint):
        attempt_id = str(uuid4())
        with get_db() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    "INSERT INTO contract_applications(operation_id,contract_id,fingerprint,status,attempt_id) VALUES (%s,%s,%s,'running',%s) ON CONFLICT DO NOTHING RETURNING operation_id",
                    (operation_id, contract_id, fingerprint, attempt_id),
                )
                if cur.fetchone():
                    return {"attempt_id": attempt_id}
                cur.execute(
                    "SELECT *,updated_at>NOW()-INTERVAL '30 minutes' AS fresh FROM contract_applications WHERE operation_id=%s FOR UPDATE",
                    (operation_id,),
                )
                row = cur.fetchone()
                if (
                    row["contract_id"] != contract_id
                    or row["fingerprint"] != fingerprint
                ):
                    raise ConflictError("Mã thao tác đã được dùng cho nội dung khác.")
                if row["status"] == "complete":
                    return row["result"]
                if row["status"] == "running" and row["fresh"]:
                    raise ConflictError(
                        "Thao tác đang chạy. Vui lòng chờ trước khi thử lại."
                    )
                cur.execute(
                    "UPDATE contract_applications SET status='running',attempt_id=%s,updated_at=NOW() WHERE operation_id=%s",
                    (attempt_id, operation_id),
                )
                return {"attempt_id": attempt_id}

    def stage(
        self, contract_id, version_id, parent_id, text, conversation_id, changes, chunks
    ):
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO contract_versions(version_id,contract_id,parent_id,full_text,reason,conversation_id,changes) VALUES (%s,%s,%s,%s,'Áp dụng đề xuất đã duyệt',%s,%s)",
                    (
                        version_id,
                        contract_id,
                        parent_id,
                        text,
                        conversation_id,
                        Json(changes),
                    ),
                )
                for ch in chunks:
                    cur.execute(
                        "INSERT INTO contract_version_chunks(version_id,contract_id,chunk_index,clause_number,content,embedding) VALUES (%s,%s,%s,%s,%s,%s)",
                        (
                            version_id,
                            contract_id,
                            ch.chunk_index,
                            ch.clause_number,
                            ch.content,
                            ch.embedding,
                        ),
                    )

    def publish(
        self,
        contract_id,
        version_id,
        parent_id,
        analysis,
        risks,
        conversation_id,
        proposal_ids,
        operation_id,
        attempt_id=None,
    ):
        report_id = str(uuid4())
        identify_report(analysis, risks, version_id, report_id)
        result = dict(
            contract_id=contract_id,
            version_id=version_id,
            report_id=report_id,
            analysis=analysis,
            risks=risks,
            applied_proposal_ids=proposal_ids,
        )
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT status,attempt_id,result FROM contract_applications WHERE operation_id=%s AND contract_id=%s FOR UPDATE",
                    (operation_id, contract_id),
                )
                operation = cur.fetchone()
                if operation is None:
                    raise ConflictError("Không tìm thấy thao tác áp dụng.")
                if operation[0] == "complete":
                    return operation[2]
                if operation[1] != attempt_id:
                    raise ConflictError(
                        "Thao tác đã được thử lại ở phiên khác. Tải lại kết quả."
                    )
                cur.execute(
                    "SELECT current_version_id FROM uploaded_contracts WHERE contract_id=%s FOR UPDATE",
                    (contract_id,),
                )
                if cur.fetchone()[0] != parent_id:
                    raise ConflictError(
                        "Hợp đồng đã có phiên bản mới. Kiểm tra lại đề xuất trên bản hiện hành."
                    )
                cur.execute(
                    "INSERT INTO contract_reports(report_id,contract_id,version_id,analysis,risks) VALUES (%s,%s,%s,%s,%s)",
                    (report_id, contract_id, version_id, Json(analysis), Json(risks)),
                )
                cur.execute(
                    "UPDATE uploaded_contracts SET current_version_id=%s,analysis=%s,risks=%s,status='analyzed',chunk_count=(SELECT COUNT(*) FROM contract_version_chunks WHERE version_id=%s),updated_at=NOW() WHERE contract_id=%s",
                    (version_id, Json(analysis), Json(risks), version_id, contract_id),
                )
                cur.execute(
                    "UPDATE contract_conversations SET version_id=%s,updated_at=NOW() WHERE conversation_id=%s",
                    (version_id, conversation_id),
                )
                cur.execute(
                    "UPDATE contract_proposals SET applied_version_id=%s WHERE contract_id=%s AND proposal_id=ANY(%s)",
                    (version_id, contract_id, proposal_ids),
                )
                cur.execute(
                    "UPDATE contract_applications SET status='complete',result=%s,updated_at=NOW() WHERE operation_id=%s",
                    (Json(result), operation_id),
                )
        return result

    def fail_application(self, operation_id, attempt_id=None):
        self._rows(
            "UPDATE contract_applications SET status='failed',updated_at=NOW() WHERE operation_id=%s AND status='running' AND attempt_id=%s RETURNING operation_id",
            (operation_id, attempt_id),
        )
