"""Read-only document-to-document graph over legal_documents / legal_document_relations."""

import re

from psycopg2.extras import RealDictCursor

from app.infrastructure.db.connection import get_db
from app.infrastructure.legal_corpus.muc_luc_paths import sanitize_doc_id_for_ltree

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


# ---------------------------------------------------------------------------
# Provision graph: where cited Điều/Khoản sit in their document, what refers to them,
# and which documents act on those documents.
# ---------------------------------------------------------------------------

# Hierarchy tables top-down; level 0 is the document itself.
_HIERARCHY = ("legal_parts", "legal_chapters", "legal_sections", "legal_sub_sections",
              "legal_articles", "legal_clauses", "legal_points")
_HIER_UNION = " UNION ALL ".join(
    f"SELECT {level} AS level, path, title, eff_flag, eff_from, eff_to FROM {table}"
    for level, table in enumerate(_HIERARCHY, 1)
)
# Order matters: "TM" before "M".
_LABEL_LEVELS = (("TM", 4, "Tiểu mục"), ("P", 1, "Phần"), ("C", 2, "Chương"),
                 ("M", 3, "Mục"), ("D", 5, "Điều"), ("K", 6, "Khoản"))
# Relations that change or explain a document; "căn cứ"/"dẫn chiếu" number in the thousands.
_SHOWN_DOC_RELATIONS = ["thay_the", "van_ban_bi_bai_bo", "tam_ngung_hieu_luc", "dinh_chi_thi_hanh",
                        "sua_doi_bo_sung", "bo_sung", "quy_dinh_chi_tiet_huong_dan_thi_hanh",
                        "huong_dan_ap_dung", "dinh_chinh", "giai_thich", "hop_nhat"]
_REFS_PER_ARTICLE = 8
_EXTRA_DOCS = 4


def label_level(label: str) -> tuple[int, str]:
    """(level, readable name) of one ltree label: D98 -> (5, "Điều 98"), a -> (7, "Điểm a")."""
    for prefix, level, name in _LABEL_LEVELS:
        if re.fullmatch(prefix + r"\d+\w*", label):
            return level, f"{name} {label[len(prefix):]}"
    return 7, f"Điểm {label}"


def article_of(path: str) -> str:
    """The Điều a provision path belongs to (the path itself when it has no Điều label)."""
    labels = path.split(".")
    cut = next((i for i, label in enumerate(labels) if i and re.fullmatch(r"D\d+\w*", label)), len(labels) - 1)
    return ".".join(labels[: cut + 1])


def _chain(path: str, doc: dict) -> list[dict]:
    """Hierarchy rows from the top of the document down to ``path`` (an embedding/relation
    path rooted at the sanitized doc_id). The hierarchy tables use their own root and may hold
    levels the embedding path skips (C7.D107 vs C7.M1.D107), hence the ``*`` between labels."""
    labels = [label for label in path.split(".")[1:] if not label.startswith("_")]
    if not labels:
        return []
    if doc.get("hier_root"):
        lquery = doc["hier_root"] + "".join(f".*.{label}" for label in labels)
        hit = _query(f"SELECT path::text AS path FROM ({_HIER_UNION}) h WHERE path ~ %s::lquery "
                     "ORDER BY nlevel(path) LIMIT 1", (lquery,))
        if hit:
            rows = _query(f"SELECT level, path::text AS path, title, eff_flag, eff_from, eff_to "
                          f"FROM ({_HIER_UNION}) h WHERE path @> %s::ltree ORDER BY nlevel(path)", (hit[0]["path"],))
            # Scaffold rows ("Không có", labels like _P) stand for a missing level.
            chain = [r for r in rows if r["title"] != "Không có" and not r["path"].rsplit(".", 1)[-1].startswith("_")]
            if chain:
                return chain
    # No hierarchy rows for this document: name the levels from the path itself.
    root = path.split(".", 1)[0]
    return [
        {"level": level, "path": ".".join([root, *labels[: i + 1]]), "title": title,
         "eff_flag": None, "eff_from": None, "eff_to": None}
        for i, (level, title) in enumerate(label_level(label) for label in labels)
    ]


def provision_graph(paths: list[str]) -> dict:
    cited = list(dict.fromkeys(paths))
    refs = []
    for article in dict.fromkeys(article_of(p) for p in cited):
        # Cross-document and non-"dẫn chiếu" edges first; a Điều's own Khoản pointing at it is noise.
        refs += _query(
            "SELECT source_path::text AS source, target_path::text AS target, ref_type "
            "FROM legal_path_relations WHERE (source_path <@ %s::ltree OR target_path <@ %s::ltree) "
            "AND NOT (source_path <@ %s::ltree AND target_path <@ %s::ltree) "
            "ORDER BY subpath(source_path, 0, 1) = subpath(target_path, 0, 1), ref_type = 'dan_chieu', id LIMIT %s",
            (article,) * 4 + (_REFS_PER_ARTICLE,),
        )
    endpoints = list(dict.fromkeys(cited + [p for r in refs for p in (r["source"], r["target"])]))

    roots = {p.split(".", 1)[0] for p in endpoints}
    candidates = list(roots | {root.replace("_", "-") for root in roots})  # uuid doc_ids lose their dashes
    rows = _query(f"SELECT {_DOC_COLUMNS}, path::text AS hier_root FROM legal_documents WHERE doc_id = ANY(%s)",
                  (candidates,))
    doc_by_root = {sanitize_doc_id_for_ltree(row["doc_id"]): row for row in rows}

    documents: dict[str, dict] = {}
    nodes: dict[str, dict] = {}
    leaf_of: dict[str, str] = {}
    cited_set = set(cited)
    for path in endpoints:
        doc = doc_by_root.get(path.split(".", 1)[0])
        if not doc:
            continue
        doc_node = f"doc:{doc['doc_id']}"
        entry = documents.setdefault(doc["doc_id"], {**_node(doc), "id": doc_node, "cited": False})
        entry["cited"] |= path in cited_set
        parent = doc_node
        for row in _chain(path, doc):
            node = nodes.setdefault(row["path"], {
                "id": row["path"], "document_id": doc["doc_id"], "level": row["level"], "title": row["title"],
                "legal_status": row["eff_flag"], "effective_date": row["eff_from"], "expiry_date": row["eff_to"],
                "parent": parent, "cited": False,
            })
            parent = node["id"]
        leaf_of[path] = parent
        if path in cited_set and parent in nodes:
            nodes[parent]["cited"] = True

    edges = [
        {"source": leaf_of[r["source"]], "target": leaf_of[r["target"]], "kind": "reference",
         "relation_type": r["ref_type"]}
        for r in refs if r["source"] in leaf_of and r["target"] in leaf_of and leaf_of[r["source"]] != leaf_of[r["target"]]
    ]

    shown = list(documents)
    rows = _query(
        f"SELECT r.from_doc_id, r.to_doc_id, r.relation_type, {', '.join('d.' + c.strip() for c in _DOC_COLUMNS.split(','))} "
        "FROM legal_document_relations r JOIN legal_documents d "
        "ON d.doc_id = CASE WHEN r.from_doc_id = ANY(%s) THEN r.to_doc_id ELSE r.from_doc_id END "
        "WHERE (r.from_doc_id = ANY(%s) OR r.to_doc_id = ANY(%s)) AND r.relation_type = ANY(%s) "
        "AND d.doc_type <> 'Unknown' "
        "ORDER BY array_position(%s, r.relation_type), d.issue_date DESC NULLS LAST LIMIT 60",
        (shown, shown, shown, _SHOWN_DOC_RELATIONS, _SHOWN_DOC_RELATIONS),
    ) if shown else []
    extra = 0
    for row in rows:
        other = row["doc_id"]
        if other not in documents:
            if extra >= _EXTRA_DOCS:
                continue
            extra += 1
            documents[other] = {**_node(row), "id": f"doc:{other}", "cited": False}
        edge = {"source": f"doc:{row['from_doc_id']}", "target": f"doc:{row['to_doc_id']}", "kind": "document",
                "relation_type": _RELATION_TYPES.get(row["relation_type"], row["relation_type"])}
        if edge["source"] != edge["target"] and edge not in edges:
            edges.append(edge)
    return {"documents": list(documents.values()), "nodes": list(nodes.values()), "edges": edges}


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
