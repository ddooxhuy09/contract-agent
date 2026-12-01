"""Read-only document-to-document graph over legal_documents / legal_document_relations."""

from psycopg2.extras import RealDictCursor

from app.infrastructure.db.connection import get_db

# luoc_do code -> edge type the frontend colours and labels.
_RELATION_TYPES = {
    "van_ban_bi_bai_bo": "REPEALS",
    "thay_the": "SUPERSEDES",
    "tam_ngung_hieu_luc": "SUSPENDS",
    "dinh_chi_thi_hanh": "SUSPENDS",
    "sua_doi_bo_sung": "AMENDS",
    "bo_sung": "ADDS",
    "can_cu_ban_hanh": "BASED_ON",
    "quy_dinh_chi_tiet_huong_dan_thi_hanh": "DETAILS",
    "huong_dan_ap_dung": "GUIDES",
    "dinh_chinh": "CORRECTS",
    "hop_nhat": "CONSOLIDATES",
    "dan_chieu": "CITES",
    "giai_thich": "EXPLAINS",
    "cong_bo": "ANNOUNCES",
    "ban_dich": "TRANSLATES",
}

_DOC_COLUMNS = "doc_id, doc_num, title, doc_type, agency, issue_date, eff_from, eff_to, eff_flag, source_url"


def _query(sql: str, params: tuple) -> list[dict]:
    with get_db() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def _node(row: dict) -> dict:
    return {
        "id": row["doc_id"],
        "type": "LEGAL_DOCUMENT",
        "document_id": row["doc_id"],
        "title": row["title"],
        # Some corpus rows carry the internal id as doc_num: drop it so labels fall back to the title.
        "document_number": None if row["doc_num"] == row["doc_id"] else row["doc_num"],
        "document_type": row["doc_type"],
        "issuer": row["agency"],
        "issued_date": row["issue_date"],
        "effective_date": row["eff_from"],
        "expiry_date": row["eff_to"],
        "legal_status": row["eff_flag"],
        "source_url": row["source_url"],
    }


def _nodes_by_id(doc_ids: list[str]) -> dict[str, dict]:
    rows = _query(f"SELECT {_DOC_COLUMNS} FROM legal_documents WHERE doc_id = ANY(%s)", (doc_ids,))
    return {row["doc_id"]: _node(row) for row in rows}


def _edge_fields(relation_type: str) -> dict:
    # The corpus stores no quote or score for a relation: report none rather than invent one.
    return {
        "relation_type": _RELATION_TYPES.get(relation_type, relation_type),
        "evidence": None,
        "confidence": None,
        "source_type": "EXPLICIT",
    }


def relation_network(limit: int, offset: int) -> dict:
    """One page of real relations plus the documents at both ends."""
    rows = _query(
        "SELECT from_doc_id, to_doc_id, relation_type FROM legal_document_relations "
        "ORDER BY id LIMIT %s OFFSET %s",
        (limit + 1, offset),
    )
    page = rows[:limit]
    nodes = _nodes_by_id(list({doc_id for r in page for doc_id in (r["from_doc_id"], r["to_doc_id"])}))
    edges = []
    for r in page:
        edge = {"source": r["from_doc_id"], "target": r["to_doc_id"], **_edge_fields(r["relation_type"])}
        edge["id"] = f"{edge['source']}->{edge['target']}:{edge['relation_type']}"
        edges.append(edge)
    return {
        "nodes": list(nodes.values()),
        "edges": edges,
        "limit": limit,
        "offset": offset,
        "has_more": len(rows) > limit,
    }


def neighborhood(doc_id: str, per_group: int) -> list[dict]:
    """Relations of one document grouped by (type, direction), newest documents first.

    A relation row points from the acting document to the affected one, so
    "incoming" means the other document acts on this one.
    """
    rows = _query(
        "SELECT * FROM ("
        " SELECT r.relation_type AS code, r.from_doc_id = %s AS outgoing,"
        " count(*) OVER (PARTITION BY r.relation_type, r.from_doc_id = %s) AS total,"
        " row_number() OVER (PARTITION BY r.relation_type, r.from_doc_id = %s"
        " ORDER BY issue_date DESC NULLS LAST, doc_id) AS rn,"
        f" {_DOC_COLUMNS}"
        " FROM legal_document_relations r"
        " JOIN legal_documents ON doc_id = CASE WHEN r.from_doc_id = %s THEN r.to_doc_id ELSE r.from_doc_id END"
        " WHERE r.from_doc_id = %s OR r.to_doc_id = %s"
        ") t WHERE rn <= %s ORDER BY code, outgoing, rn",
        (doc_id,) * 6 + (per_group,),
    )
    groups: dict[tuple[str, str], dict] = {}
    for row in rows:
        relation_type = _RELATION_TYPES.get(row["code"], row["code"])
        direction = "outgoing" if row["outgoing"] else "incoming"
        group = groups.setdefault(
            (relation_type, direction),
            {"type": relation_type, "direction": direction, "total": 0, "documents": []},
        )
        if row["rn"] == 1:  # two codes can share one type: add each code's total once
            group["total"] += row["total"]
        group["documents"].append(_node(row))
    return list(groups.values())


def search_documents(term: str, limit: int) -> list[dict]:
    # Only doc_num/title (trigram indexed) and the exact id.
    pattern = f"%{term}%"
    rows = _query(
        f"SELECT {_DOC_COLUMNS} FROM legal_documents "
        "WHERE doc_num ILIKE %s OR title ILIKE %s OR doc_id = %s "
        "ORDER BY (lower(doc_num) = lower(%s)) DESC, issue_date DESC NULLS LAST, doc_id LIMIT %s",
        (pattern, pattern, term, term, limit),
    )
    return [_node(row) for row in rows]
