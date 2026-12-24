from __future__ import annotations

from datetime import date
import re
import unicodedata

from app.domain.entities.legal import (
    LegalChunk,
    LegalChunkRelation,
    LegalDocRelation,
    LegalDocument,
    LegalNode,
)
from app.infrastructure.db.connection import get_db
from app.infrastructure.db.hierarchy_chain import (
    KHONG_CO,
    ensure_chain_for_article,
    ensure_doc_root_path,
    ensure_part,
)
from app.infrastructure.legal_corpus.muc_luc_paths import (
    article_root_ltree,
    chunk_ref_to_ltree,
    sanitize_doc_id_for_ltree,
)

_HIERARCHY_LEVELS = frozenset(
    {"Part", "Chapter", "Section", "SubSection", "Article", "Clause", "Point"}
)


def _path_leaf(path: str) -> str:
    return (path or "").rsplit(".", 1)[-1]


def _node_title(n: LegalNode) -> str:
    """Prefer muc_luc label; else path leaf / sort_order; else Không có."""
    if n.label and str(n.label).strip():
        return str(n.label).strip()
    leaf = _path_leaf(n.path)
    if leaf:
        return leaf
    if n.sort_order is not None:
        return str(n.sort_order)
    return KHONG_CO


def _lookup_id_by_path(cur, table: str, path: str | None) -> int | None:
    if not path:
        return None
    cur.execute(f"SELECT id FROM {table} WHERE path = %s::ltree", (path,))
    row = cur.fetchone()
    return int(row[0]) if row else None


_EFF_COLS = "eff_from, eff_to, eff_flag, status_flag"
_EFF_UPSERT = """
    eff_from = COALESCE(EXCLUDED.eff_from, {t}.eff_from),
    eff_to = COALESCE(EXCLUDED.eff_to, {t}.eff_to),
    eff_flag = COALESCE(EXCLUDED.eff_flag, {t}.eff_flag),
    status_flag = CASE
        WHEN EXCLUDED.status_flag IS DISTINCT FROM 0 THEN EXCLUDED.status_flag
        ELSE {t}.status_flag
    END
"""


def _eff_params(n: LegalNode) -> tuple:
    return (n.eff_from, n.eff_to, n.eff_flag, int(n.status_flag or 0))


def _select_document_row(
    rows: list[tuple], *, name_hint: str | None = None,
    doc_type: str | None = None, issue_date: date | None = None,
) -> tuple | None:
    def normalized(value: str) -> str:
        return " ".join(unicodedata.normalize("NFC", value or "").casefold().split())

    def family(value: str) -> str:
        # Corpus metadata uses both «Luật» and «Bộ luật» for codes.
        return normalized(value).removeprefix("bộ ")

    if doc_type:
        rows = [r for r in rows if family(r[3]) == family(doc_type)]
    if name_hint:
        name = re.compile(r"(?<!\w)" + re.escape(normalized(name_hint)) + r"(?!\w)")
        rows = [r for r in rows if name.search(normalized(r[2]))]
    if len(rows) > 1 and issue_date:
        dated = [r for r in rows if str(r[8])[:10] == issue_date.isoformat()]
        if dated:
            rows = dated
    # Duplicate corpus records of the same instrument are safe; different identities are not.
    identities = {(normalized(r[2]), family(r[3]), str(r[8])) for r in rows}
    return rows[0] if rows and len(identities) == 1 else None


class PgLegalDocumentRepository:
    def find_rows_by_title(self, name: str, as_of: date, limit: int = 4) -> list[tuple]:
        """Resolve an instrument name against stored identities and the requested date."""
        name = re.sub(r"[,\s]+", " ", name).strip()
        name = re.sub(r"\s+(?:số\s+)?\d.*$", "", name, flags=re.I)
        kind = re.match(r"^(Bộ luật|Luật|Hiến pháp|Nghị định|Thông tư)\b", name, re.I)
        if not kind:
            return []
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    r"""SELECT doc_id, doc_num, title, doc_type, status_flag, eff_flag,
                              eff_from, eff_to, issue_date, source_url
                       FROM legal_documents
                       WHERE regexp_replace(
                           regexp_replace(regexp_replace(title, '^Văn bản hợp nhất .*? hợp nhất ', '', 'i'), '[,[:space:]]+', ' ', 'g'),
                           '^(Bộ luật|Luật|Hiến pháp|Nghị định|Thông tư) (số )?[0-9][^ ]* *',
                           '\1 ', 'i'
                       ) ILIKE %s
                         AND doc_type ILIKE ANY(%s)
                         AND (doc_type NOT ILIKE 'Văn bản hợp nhất%%' OR issue_date <= %s)
                         AND (eff_from IS NULL OR eff_from <= %s)
                         AND (eff_to IS NULL OR eff_to > %s)
                         AND (status_flag IS DISTINCT FROM 2 OR eff_to > %s)
                         AND (status_flag IS DISTINCT FROM 3 OR eff_from <= %s)
                       ORDER BY eff_from DESC NULLS LAST, issue_date DESC NULLS LAST
                       LIMIT %s""",
                    (name.replace('%', r'\%').replace('_', r'\_') + '%', [kind[1] + '%', 'Văn bản hợp nhất%'],
                     as_of, as_of, as_of, as_of, as_of, limit),
                )
                return cur.fetchall()

    def upsert(self, doc: LegalDocument) -> None:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO legal_documents (
                        doc_id, doc_num, title, doc_type, majors, fields,
                        issue_date, eff_from, eff_to, eff_flag,
                        status_flag, agency, signer_name, signer_title,
                        source_url, full_text, path, crawled_at
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s::ltree, COALESCE(%s, NOW())
                    )
                    ON CONFLICT (doc_id) DO UPDATE SET
                        doc_num = EXCLUDED.doc_num,
                        title = EXCLUDED.title,
                        doc_type = EXCLUDED.doc_type,
                        majors = EXCLUDED.majors,
                        fields = EXCLUDED.fields,
                        issue_date = EXCLUDED.issue_date,
                        eff_from = EXCLUDED.eff_from,
                        eff_to = EXCLUDED.eff_to,
                        eff_flag = EXCLUDED.eff_flag,
                        status_flag = EXCLUDED.status_flag,
                        agency = EXCLUDED.agency,
                        signer_name = EXCLUDED.signer_name,
                        signer_title = EXCLUDED.signer_title,
                        source_url = EXCLUDED.source_url,
                        full_text = EXCLUDED.full_text,
                        path = EXCLUDED.path,
                        updated_at = NOW()
                    """,
                    (
                        doc.doc_id,
                        doc.doc_num,
                        doc.title,
                        doc.doc_type,
                        doc.majors or [],
                        doc.fields or [],
                        doc.issue_date,
                        doc.eff_from,
                        doc.eff_to,
                        doc.eff_flag,
                        doc.status_flag,
                        doc.agency,
                        doc.signer_name,
                        doc.signer_title,
                        doc.source_url,
                        doc.full_text,
                        sanitize_doc_id_for_ltree(doc.doc_id),
                        doc.crawled_at,
                    ),
                )

    def get(self, doc_id: str) -> LegalDocument | None:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT doc_id, doc_num, title, doc_type, majors, fields,
                           issue_date, eff_from, eff_to, eff_flag,
                           status_flag, agency, signer_name, signer_title,
                           source_url, full_text, crawled_at
                    FROM legal_documents WHERE doc_id = %s
                    """,
                    (doc_id,),
                )
                row = cur.fetchone()
        if not row:
            return None
        return LegalDocument(
            doc_id=row[0],
            doc_num=row[1],
            title=row[2],
            doc_type=row[3],
            majors=list(row[4] or []),
            fields=list(row[5] or []),
            issue_date=row[6],
            eff_from=row[7],
            eff_to=row[8],
            eff_flag=row[9],
            status_flag=row[10] or 0,
            agency=row[11],
            signer_name=row[12],
            signer_title=row[13],
            source_url=row[14],
            full_text=row[15],
            crawled_at=row[16],
        )

    def upsert_relations(self, relations: list[LegalDocRelation]) -> None:
        if not relations:
            return
        with get_db() as conn:
            with conn.cursor() as cur:
                for rel in relations:
                    cur.execute(
                        """
                        INSERT INTO legal_document_relations (from_doc_id, to_doc_id, relation_type)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (from_doc_id, to_doc_id, relation_type) DO NOTHING
                        """,
                        (rel.from_doc_id, rel.to_doc_id, rel.relation_type),
                    )

    def find_labor_code_row(self, as_of: date, statuses: list[int]) -> tuple | None:
        """Bộ luật Lao động row effective on ``as_of`` (not guiding circulars)."""
        with get_db() as conn:
            with conn.cursor() as cur:
                # Strict: instrument level = Bộ luật; title starts with Bộ luật Lao động
                # (avoids TT 10/2020 whose title contains "… Bộ luật Lao động …").
                cur.execute(
                    """
                    SELECT doc_id, doc_num, title, doc_type, status_flag, eff_flag,
                           eff_from, eff_to, issue_date, source_url
                    FROM legal_documents
                    WHERE doc_type ILIKE %s
                      AND (
                        title ILIKE %s
                        OR title ILIKE %s
                        OR doc_num IN ('45/2019/QH14', '10/2012/QH13')
                      )
                      -- status_flag is today's state: a known eff_to / eff_from decides for as_of
                      AND (
                        status_flag = ANY(%s)
                        OR eff_to > %s
                        OR (status_flag = 3 AND eff_from <= %s)
                      )
                      AND (eff_from IS NULL OR eff_from <= %s)
                      AND (eff_to IS NULL OR eff_to > %s)
                    ORDER BY
                      CASE status_flag
                        WHEN 1 THEN 0 WHEN 5 THEN 1 WHEN 4 THEN 2 WHEN 0 THEN 3 ELSE 9
                      END,
                      COALESCE(issue_date, eff_from) DESC NULLS LAST,
                      doc_num DESC
                    LIMIT 1
                    """,
                    (
                        "Bộ luật%",
                        "Bộ luật Lao động%",
                        "Bộ Luật lao động%",
                        statuses,
                        as_of,
                        as_of,
                        as_of,
                        as_of,
                    ),
                )
                return cur.fetchone()

    def find_row_by_doc_num(
        self, variants: list[str], *, name_hint: str | None = None,
        doc_type: str | None = None, issue_date: date | None = None,
    ) -> tuple | None:
        """Resolve number collisions by identity, never by today's effectivity alone."""
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT doc_id, doc_num, title, doc_type, status_flag, eff_flag,
                           eff_from, eff_to, issue_date, source_url
                    FROM legal_documents
                    WHERE UPPER(REPLACE(doc_num, 'Đ', 'D')) = ANY(%s)
                       OR doc_num = ANY(%s)
                    ORDER BY
                      CASE status_flag
                        WHEN 1 THEN 0 WHEN 5 THEN 1 WHEN 4 THEN 2 WHEN 0 THEN 3 ELSE 9
                      END
                    """,
                    (
                        [v.upper().replace("Đ", "D").replace("đ", "d") for v in variants],
                        variants,
                    ),
                )
                rows = cur.fetchall()
        return _select_document_row(rows, name_hint=name_hint, doc_type=doc_type, issue_date=issue_date)

    def find_row_by_name_and_date(self, name: str, issue_date: date) -> tuple | None:
        """Law cited without số hiệu: title contains ``name`` and issued on ``issue_date``."""
        like = "%" + name.replace("%", r"\%").replace("_", r"\_") + "%"
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT doc_id, doc_num, title, doc_type, status_flag, eff_flag,
                           eff_from, eff_to, issue_date, source_url
                    FROM legal_documents
                    WHERE issue_date = %s AND title ILIKE %s
                    ORDER BY
                      CASE status_flag
                        WHEN 1 THEN 0 WHEN 5 THEN 1 WHEN 4 THEN 2 WHEN 0 THEN 3 ELSE 9
                      END,
                      LENGTH(title)
                    LIMIT 1
                    """,
                    (issue_date, like),
                )
                return cur.fetchone()

    def find_related_effective_after(self, doc_ids: list[str], after: date) -> list[dict]:
        """Documents replacing / repealing / amending ``doc_ids`` that take effect after ``after``.

        The relation is read in both directions (crawler buckets are not consistent about it);
        callers keep only the side that is newer than the base document.
        """
        if not doc_ids:
            return []
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT DISTINCT r.base, d.doc_id, d.doc_num, d.title, d.eff_from,
                           d.source_url, r.relation_type
                    FROM (
                        SELECT from_doc_id AS base, to_doc_id AS other, relation_type
                        FROM legal_document_relations WHERE from_doc_id = ANY(%s)
                        UNION ALL
                        SELECT to_doc_id, from_doc_id, relation_type
                        FROM legal_document_relations WHERE to_doc_id = ANY(%s)
                    ) r
                    JOIN legal_documents d ON d.doc_id = r.other
                    WHERE r.relation_type IN (
                        'thay_the', 'van_ban_bi_bai_bo', 'REPEALS', 'SUPERSEDES',
                        'sua_doi_bo_sung', 'AMENDS'
                    )
                      AND d.eff_from > %s
                    """,
                    (doc_ids, doc_ids, after),
                )
                cols = ("base_doc_id", "doc_id", "doc_num", "title", "eff_from", "source_url", "relation_type")
                return [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]


def _upsert_part(cur, n: LegalNode, title: str, content: str, eff: tuple) -> None:
    cur.execute(
        f"""
        INSERT INTO legal_parts
            (doc_id, title, content, path, parent_path, {_EFF_COLS})
        VALUES (%s, %s, %s, %s::ltree, %s::ltree, %s, %s, %s, %s)
        ON CONFLICT (doc_id, path) DO UPDATE SET
            title = COALESCE(EXCLUDED.title, legal_parts.title),
            content = COALESCE(EXCLUDED.content, legal_parts.content),
            parent_path = EXCLUDED.parent_path,
            {_EFF_UPSERT.format(t="legal_parts")}
        """,
        (n.doc_id, title, content, n.path, n.parent_path, *eff),
    )


def _upsert_chapter(cur, n: LegalNode, title: str, content: str, eff: tuple) -> None:
    part_id = _lookup_id_by_path(cur, "legal_parts", n.parent_path)
    if not part_id:
        root = ensure_doc_root_path(cur, n.doc_id, n.path)
        part_id = ensure_part(cur, n.doc_id, root, None)
    cur.execute(
        f"""
        INSERT INTO legal_chapters
            (part_id, title, content, path, parent_path, {_EFF_COLS})
        VALUES (%s, %s, %s, %s::ltree, %s::ltree, %s, %s, %s, %s)
        ON CONFLICT (path) DO UPDATE SET
            part_id = COALESCE(EXCLUDED.part_id, legal_chapters.part_id),
            title = COALESCE(EXCLUDED.title, legal_chapters.title),
            content = COALESCE(EXCLUDED.content, legal_chapters.content),
            parent_path = EXCLUDED.parent_path,
            {_EFF_UPSERT.format(t="legal_chapters")}
        """,
        (part_id, title, content, n.path, n.parent_path, *eff),
    )


def _upsert_section(cur, n: LegalNode, title: str, content: str, eff: tuple) -> None:
    chapter_id = _lookup_id_by_path(cur, "legal_chapters", n.parent_path)
    if not chapter_id:
        ensure_chain_for_article(cur, n.doc_id, f"{n.path}.D0")
        chapter_id = _lookup_id_by_path(cur, "legal_chapters", n.parent_path)
    if not chapter_id:
        ssid = ensure_chain_for_article(cur, n.doc_id, n.path + ".D0")
        cur.execute(
            """
            SELECT c.id FROM legal_sub_sections ss
            JOIN legal_sections s ON s.id = ss.section_id
            JOIN legal_chapters c ON c.id = s.chapter_id
            WHERE ss.id = %s
            """,
            (ssid,),
        )
        chapter_id = int(cur.fetchone()[0])
    cur.execute(
        f"""
        INSERT INTO legal_sections
            (chapter_id, title, content, path, parent_path, {_EFF_COLS})
        VALUES (%s, %s, %s, %s::ltree, %s::ltree, %s, %s, %s, %s)
        ON CONFLICT (path) DO UPDATE SET
            chapter_id = COALESCE(
                EXCLUDED.chapter_id, legal_sections.chapter_id
            ),
            title = COALESCE(EXCLUDED.title, legal_sections.title),
            content = COALESCE(EXCLUDED.content, legal_sections.content),
            parent_path = EXCLUDED.parent_path,
            {_EFF_UPSERT.format(t="legal_sections")}
        """,
        (chapter_id, title, content, n.path, n.parent_path, *eff),
    )


def _upsert_sub_section(cur, n: LegalNode, title: str, content: str, eff: tuple) -> None:
    section_id = _lookup_id_by_path(cur, "legal_sections", n.parent_path)
    if not section_id:
        ensure_chain_for_article(cur, n.doc_id, f"{n.path}.D0")
        section_id = _lookup_id_by_path(cur, "legal_sections", n.parent_path)
    if not section_id:
        ssid = ensure_chain_for_article(cur, n.doc_id, n.path + ".D0")
        cur.execute(
            "SELECT section_id FROM legal_sub_sections WHERE id = %s",
            (ssid,),
        )
        section_id = int(cur.fetchone()[0])
    cur.execute(
        f"""
        INSERT INTO legal_sub_sections
            (section_id, title, content, path, parent_path, {_EFF_COLS})
        VALUES (%s, %s, %s, %s::ltree, %s::ltree, %s, %s, %s, %s)
        ON CONFLICT (path) DO UPDATE SET
            section_id = COALESCE(
                EXCLUDED.section_id, legal_sub_sections.section_id
            ),
            title = COALESCE(EXCLUDED.title, legal_sub_sections.title),
            content = COALESCE(
                EXCLUDED.content, legal_sub_sections.content
            ),
            parent_path = EXCLUDED.parent_path,
            {_EFF_UPSERT.format(t="legal_sub_sections")}
        """,
        (section_id, title, content, n.path, n.parent_path, *eff),
    )


def _upsert_article(cur, n: LegalNode, title: str, content: str, eff: tuple) -> None:
    sub_section_id = ensure_chain_for_article(cur, n.doc_id, n.path)
    cur.execute(
        f"""
        INSERT INTO legal_articles
            (sub_section_id, title, content, path, parent_path, {_EFF_COLS})
        VALUES (%s, %s, %s, %s::ltree, %s::ltree, %s, %s, %s, %s)
        ON CONFLICT (path) DO UPDATE SET
            sub_section_id = EXCLUDED.sub_section_id,
            title = EXCLUDED.title,
            content = COALESCE(EXCLUDED.content, legal_articles.content),
            parent_path = EXCLUDED.parent_path,
            {_EFF_UPSERT.format(t="legal_articles")}
        """,
        (sub_section_id, title, content, n.path, n.parent_path, *eff),
    )


def _upsert_clause(cur, n: LegalNode, title: str, content: str, eff: tuple) -> None:
    article_id = _lookup_id_by_path(cur, "legal_articles", n.parent_path)
    if not article_id:
        return
    cur.execute(
        f"""
        INSERT INTO legal_clauses
            (article_id, title, content, path, parent_path, {_EFF_COLS})
        VALUES (%s, %s, %s, %s::ltree, %s::ltree, %s, %s, %s, %s)
        ON CONFLICT (path) DO UPDATE SET
            article_id = COALESCE(
                EXCLUDED.article_id, legal_clauses.article_id
            ),
            title = EXCLUDED.title,
            content = COALESCE(EXCLUDED.content, legal_clauses.content),
            parent_path = EXCLUDED.parent_path,
            {_EFF_UPSERT.format(t="legal_clauses")}
        """,
        (article_id, title, content, n.path, n.parent_path, *eff),
    )


def _upsert_point(cur, n: LegalNode, title: str, content: str, eff: tuple) -> None:
    clause_id = _lookup_id_by_path(cur, "legal_clauses", n.parent_path)
    if not clause_id:
        return
    symbol = _path_leaf(n.path)[:10] or "x"
    cur.execute(
        f"""
        INSERT INTO legal_points
            (clause_id, symbol, title, content,
             path, parent_path, {_EFF_COLS})
        VALUES (%s, %s, %s, %s, %s::ltree, %s::ltree, %s, %s, %s, %s)
        ON CONFLICT (path) DO UPDATE SET
            clause_id = COALESCE(
                EXCLUDED.clause_id, legal_points.clause_id
            ),
            symbol = EXCLUDED.symbol,
            title = COALESCE(EXCLUDED.title, legal_points.title),
            content = COALESCE(EXCLUDED.content, legal_points.content),
            parent_path = EXCLUDED.parent_path,
            {_EFF_UPSERT.format(t="legal_points")}
        """,
        (clause_id, symbol, title, content, n.path, n.parent_path, *eff),
    )


# One upsert function per hierarchy level (keys == _HIERARCHY_LEVELS).
_LEVEL_UPSERTS = {
    "Part": _upsert_part,
    "Chapter": _upsert_chapter,
    "Section": _upsert_section,
    "SubSection": _upsert_sub_section,
    "Article": _upsert_article,
    "Clause": _upsert_clause,
    "Point": _upsert_point,
}


def _empty_expansion() -> dict:
    return {
        "sibling_paths": [],
        "ancestor_paths": [],
        "parent_clause_paths": [],
        "cited_paths": [],
        "amendment_paths": [],
        "amendment_relations": [],
        "related_docs": [],
        "repealed_by_docs": [],
        "repeal_boundaries": {},
    }


def _cited_paths(cur, seeds: list[str], limit: int) -> list[str]:
    """Chunks a seed cites, within or across documents (dan_chieu).

    A target may be a Điều/Khoản without its own chunk: take the chunks under it,
    nearest first. Self-references ("Điều này") are left to sibling/ancestor expand.
    """
    # Targets first, then a LATERAL index probe per target: as a plain join the planner
    # misjudges the <@ fan-out and scans whole tables (100 ms – seconds instead of ~ms).
    cur.execute(
        """
        WITH t AS MATERIALIZED (
            SELECT DISTINCT target_path
            FROM legal_path_relations
            WHERE ref_type = 'dan_chieu'
              AND source_path = ANY(%s::ltree[])
              AND NOT target_path @> source_path
        )
        SELECT path FROM (
            SELECT e.path::text AS path, min(nlevel(e.path) - nlevel(t.target_path)) AS depth
            FROM t
            CROSS JOIN LATERAL (
                SELECT path FROM legal_embeddings
                WHERE path <@ t.target_path
                ORDER BY nlevel(path), path
                LIMIT 6
            ) e
            WHERE e.path <> ALL(%s::ltree[])
            GROUP BY 1
        ) x
        ORDER BY depth, path
        LIMIT %s
        """,
        (seeds, seeds, min(limit, 6)),
    )
    return [r[0] for r in cur.fetchall()]


def _amendment_paths(cur, seeds: list[str], limit: int) -> tuple[list[str], list[dict]]:
    """One hop in either direction, preserving the original amendment edge."""
    cur.execute(
        """
        WITH edges AS MATERIALIZED (
            SELECT DISTINCT r.source_path,r.target_path,r.ref_type,
                CASE WHEN r.source_path @> seed THEN r.target_path ELSE r.source_path END AS neighbor
            FROM unnest(%s::ltree[]) seed
            JOIN legal_path_relations r ON (r.source_path @> seed OR r.target_path @> seed)
            WHERE r.ref_type IN ('sua_doi','bai_bo')
        )
        SELECT e.path::text,t.source_path::text,t.target_path::text,t.ref_type
        FROM edges t
        CROSS JOIN LATERAL (
            SELECT path FROM legal_embeddings WHERE path <@ t.neighbor
            ORDER BY nlevel(path),path LIMIT 6
        ) e
        WHERE e.path <> ALL(%s::ltree[])
        ORDER BY nlevel(e.path)-nlevel(t.neighbor),e.path,t.source_path,t.target_path,t.ref_type
        LIMIT %s
        """, (seeds,seeds,max(0,min(limit,6))),
    )
    rows = cur.fetchall()
    return list(dict.fromkeys(r[0] for r in rows)), [
        dict(path=p,source_path=s,target_path=t,ref_type=k) for p,s,t,k in rows
    ]


def _seed_path_candidates(seed_keys: list[str]) -> list[str]:
    """Seeds may be ``doc:ref`` chunk refs or ltree paths; return ltree paths."""
    path_candidates = []
    for k in seed_keys:
        if ":" in k:
            lt = chunk_ref_to_ltree(k)
            if lt:
                path_candidates.append(lt)
        else:
            path_candidates.append(k)
    return path_candidates


def _sibling_paths(cur, seeds: list[str], limit: int) -> list[str]:
    """Siblings under the same parent_path of the seed leaf nodes."""
    cur.execute(
        """
        WITH seeds AS (
            SELECT path, subpath(path, 0, nlevel(path) - 1) AS parent
            FROM unnest(%s::ltree[]) AS path
            WHERE nlevel(path) > 1
        )
        SELECT DISTINCT e.path::text
        FROM legal_embeddings e
        JOIN seeds s ON e.path <@ s.parent AND nlevel(e.path) = nlevel(s.path)
        WHERE e.path <> ALL(%s::ltree[])
        LIMIT %s
        """,
        (seeds, seeds, min(limit, 24)),
    )
    return [r[0] for r in cur.fetchall()]


def _ancestor_paths(cur, seeds: list[str], limit: int) -> list[str]:
    cur.execute(
        """
        SELECT DISTINCT subpath(path, 0, n)::text
        FROM unnest(%s::ltree[]) AS path
        CROSS JOIN generate_series(1, nlevel(path) - 1) AS n
        LIMIT %s
        """,
        (seeds, min(limit, 16)),
    )
    return [r[0] for r in cur.fetchall() if r[0]]


def _parent_clause_paths(seeds: list[str]) -> list[str]:
    """Nearest ancestor of each seed whose path segment looks like ``K<digits>``."""
    parent_clauses = []
    for s in seeds:
        parts = s.split(".")
        for i in range(len(parts) - 1, -1, -1):
            if parts[i].startswith("K") and parts[i][1:].isdigit():
                parent_clauses.append(".".join(parts[: i + 1]))
                break
    return list(dict.fromkeys(parent_clauses))


def _related_docs(cur, doc_ids: list[str]) -> list[str]:
    cur.execute(
        """
        SELECT DISTINCT ldr.to_doc_id
        FROM legal_document_relations ldr
        WHERE ldr.from_doc_id = ANY(%s)
          AND ldr.relation_type IN (
              'can_cu_ban_hanh', 'dan_chieu', 'sua_doi_bo_sung',
              'BASED_ON', 'CITES', 'AMENDS'
          )
        LIMIT 8
        """,
        (doc_ids,),
    )
    return [r[0] for r in cur.fetchall()]


def _repealed_by_docs(cur, doc_ids: list[str]) -> list[str]:
    cur.execute(
        """
        SELECT DISTINCT ldr.from_doc_id
        FROM legal_document_relations ldr
        WHERE ldr.to_doc_id = ANY(%s)
          AND ldr.relation_type IN (
              'van_ban_bi_bai_bo', 'thay_the', 'REPEALS', 'SUPERSEDES'
          )
        LIMIT 8
        """,
        (doc_ids,),
    )
    return [r[0] for r in cur.fetchall()]


def _repeal_boundaries(cur, doc_ids: list[str]) -> dict[str, str]:
    cur.execute(
        """
        SELECT ldr.to_doc_id, MIN(successor.eff_from)
        FROM legal_document_relations ldr
        JOIN legal_documents successor ON successor.doc_id = ldr.from_doc_id
        WHERE ldr.to_doc_id = ANY(%s)
          AND ldr.relation_type IN (
              'van_ban_bi_bai_bo', 'thay_the', 'REPEALS', 'SUPERSEDES'
          )
          AND successor.eff_from IS NOT NULL
        GROUP BY ldr.to_doc_id
        """,
        (doc_ids,),
    )
    return {doc_id: effective.isoformat() for doc_id, effective in cur.fetchall()}


class PgLegalChunkRepository:
    def find_expiring_provisions(self, paths: list[str]) -> list[dict]:
        if not paths:
            return []
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("""WITH nodes AS (
                    SELECT path, eff_to FROM legal_parts UNION ALL
                    SELECT path, eff_to FROM legal_chapters UNION ALL
                    SELECT path, eff_to FROM legal_sections UNION ALL
                    SELECT path, eff_to FROM legal_sub_sections UNION ALL
                    SELECT path, eff_to FROM legal_articles UNION ALL
                    SELECT path, eff_to FROM legal_clauses UNION ALL
                    SELECT path, eff_to FROM legal_points)
                    SELECT requested.path::text, nodes.path::text, nodes.eff_to
                    FROM unnest(%s::ltree[]) AS requested(path)
                    JOIN nodes ON requested.path <@ nodes.path WHERE nodes.eff_to IS NOT NULL""", (paths,))
                return [{"evidence_path": row[0], "provision_path": row[1], "eff_to": row[2]} for row in cur.fetchall()]

    def upsert_many(self, chunks: list[LegalChunk]) -> None:
        if not chunks:
            return
        with get_db() as conn:
            with conn.cursor() as cur:
                for ch in chunks:
                    if not ch.path:
                        continue
                    root = ch.root_path or article_root_ltree(ch.path)
                    cur.execute(
                        """
                        INSERT INTO legal_embeddings
                            (doc_id, chunk_type, chunk_text, embedding,
                             is_effective, path, root_path, source_element_id)
                        VALUES (%s, %s, %s, %s, %s, %s::ltree, %s::ltree, %s)
                        ON CONFLICT (path) DO UPDATE SET
                            doc_id = EXCLUDED.doc_id,
                            chunk_type = EXCLUDED.chunk_type,
                            chunk_text = EXCLUDED.chunk_text,
                            embedding = COALESCE(EXCLUDED.embedding, legal_embeddings.embedding),
                            is_effective = EXCLUDED.is_effective,
                            root_path = COALESCE(EXCLUDED.root_path, legal_embeddings.root_path),
                            source_element_id = COALESCE(
                                EXCLUDED.source_element_id, legal_embeddings.source_element_id
                            )
                        """,
                        (
                            ch.doc_id,
                            ch.chunk_type,
                            ch.chunk_text,
                            ch.embedding,
                            ch.is_effective,
                            ch.path,
                            root,
                            ch.source_element_id,
                        ),
                    )

    def upsert_nodes(self, nodes: list[LegalNode]) -> None:
        """Upsert hierarchy into 7 level tables with full FK chain + Không có scaffolds."""
        if not nodes:
            return
        ranked = sorted(
            (n for n in nodes if n.level in _HIERARCHY_LEVELS and n.path),
            key=lambda n: (n.path.count("."), n.sort_order if n.sort_order is not None else 0),
        )
        with get_db() as conn:
            with conn.cursor() as cur:
                for n in ranked:
                    _LEVEL_UPSERTS[n.level](cur, n, _node_title(n), KHONG_CO, _eff_params(n))

    def upsert_relations(self, relations: list[LegalChunkRelation]) -> None:
        """Store path cross-refs as legal_path_relations (ltree dan_chieu)."""
        if not relations:
            return
        with get_db() as conn:
            with conn.cursor() as cur:
                for rel in relations:
                    src = rel.from_path
                    tgt = rel.to_path
                    if not src or not tgt:
                        continue
                    if ":" in src:
                        src = chunk_ref_to_ltree(src) or src
                    if ":" in tgt:
                        tgt = chunk_ref_to_ltree(tgt) or tgt
                    cur.execute(
                        """
                        INSERT INTO legal_path_relations (source_path, target_path, ref_type)
                        VALUES (%s::ltree, %s::ltree, %s)
                        ON CONFLICT (source_path, target_path, ref_type) DO NOTHING
                        """,
                        (src, tgt, rel.relation_type or "dan_chieu"),
                    )

    def delete_doc_content(self, doc_id: str) -> None:
        """Drop a document's chunks, tree (FK cascade) and own internal refs before re-writing them.

        Keeps legal_documents, doc↔doc relations (also written by other docs' luoc_do) and
        clause_amendments edges (ref_type <> 'dan_chieu', loaded by another script).
        """
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM legal_path_relations WHERE ref_type = 'dan_chieu' "
                    "AND source_path <@ %s::ltree",
                    (sanitize_doc_id_for_ltree(doc_id),),
                )
                cur.execute("DELETE FROM legal_embeddings WHERE doc_id = %s", (doc_id,))
                cur.execute("DELETE FROM legal_parts WHERE doc_id = %s", (doc_id,))

    def count_for_doc(self, doc_id: str) -> int:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM legal_embeddings WHERE doc_id = %s",
                    (doc_id,),
                )
                row = cur.fetchone()
                return int(row[0] or 0)

    def find_article_chunks(self, doc_id: str, path_regex: str, limit: int, *, as_of_date: date | None = None) -> list[tuple]:
        """Effective chunks of ``doc_id`` whose path matches ``path_regex``: (text, path)."""
        if as_of_date is not None:
            # is_effective caches today's status; a dated query must use the document's window.
            with get_db() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT c.chunk_text, c.path::text
                        FROM legal_embeddings c JOIN legal_documents d ON d.doc_id = c.doc_id
                        WHERE c.doc_id = %s AND c.path::text ~ %s
                          AND (d.eff_from IS NULL OR d.eff_from <= %s)
                          AND (d.eff_to IS NULL OR d.eff_to > %s)
                          AND (c.is_effective OR d.status_flag = 4 OR (d.status_flag = 2 AND d.eff_to > %s))
                          AND NOT EXISTS (
                            SELECT 1 FROM (
                              SELECT path, eff_from, eff_to FROM legal_articles WHERE c.path <@ path
                              UNION ALL
                              SELECT path, eff_from, eff_to FROM legal_clauses WHERE c.path <@ path
                              UNION ALL
                              SELECT path, eff_from, eff_to FROM legal_points WHERE c.path <@ path
                            ) node
                            WHERE c.path <@ node.path
                              AND (node.eff_from > %s OR node.eff_to <= %s)
                          )
                        ORDER BY nlevel(c.path) ASC, c.path LIMIT %s
                        """,
                        (doc_id, path_regex, as_of_date, as_of_date, as_of_date, as_of_date, as_of_date, limit),
                    )
                    return cur.fetchall()
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT chunk_text, path::text
                    FROM legal_embeddings
                    WHERE doc_id = %s
                      AND is_effective
                      AND path::text ~ %s
                    ORDER BY nlevel(path) ASC, path
                    LIMIT %s
                    """,
                    (doc_id, path_regex, limit),
                )
                return cur.fetchall()

    def get_texts_by_refs(self, chunk_refs: list[str]) -> dict[str, str]:
        """Compat: accept legacy colon refs or ltree; return keyed by input."""
        if not chunk_refs:
            return {}
        paths = []
        key_by_path: dict[str, str] = {}
        for k in chunk_refs:
            lt = chunk_ref_to_ltree(k) if ":" in k else k
            if lt:
                paths.append(lt)
                key_by_path[lt] = k
        by_path = self.get_texts_by_paths(paths)
        return {key_by_path.get(p, p): t for p, t in by_path.items()}

    def get_meta_by_refs(self, chunk_refs: list[str]) -> dict[str, dict]:
        """Compat: accept legacy colon refs or ltree; return keyed by input."""
        if not chunk_refs:
            return {}
        paths = []
        key_by_path: dict[str, str] = {}
        for k in chunk_refs:
            lt = chunk_ref_to_ltree(k) if ":" in k else k
            if lt:
                paths.append(lt)
                key_by_path[lt] = k
        by_path = self.get_meta_by_paths(paths)
        return {key_by_path.get(p, p): meta for p, meta in by_path.items()}

    def get_texts_by_paths(self, paths: list[str]) -> dict[str, str]:
        if not paths:
            return {}
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT path::text, chunk_text FROM legal_embeddings
                    WHERE path = ANY(%s::ltree[])
                    """,
                    (paths,),
                )
                return {r[0]: r[1] for r in cur.fetchall()}

    def get_meta_by_paths(self, paths: list[str]) -> dict[str, dict]:
        if not paths:
            return {}
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT c.path::text, c.doc_id, c.chunk_type, d.doc_num, d.title,
                           d.eff_from, d.eff_to, d.status_flag, d.eff_flag, c.root_path::text,
                            d.doc_type, d.issue_date, c.source_element_id, d.source_url
                    FROM legal_embeddings c
                    JOIN legal_documents d ON d.doc_id = c.doc_id
                    WHERE c.path = ANY(%s::ltree[])
                    """,
                    (paths,),
                )
                return {
                    r[0]: {
                        "path": r[0],
                        "doc_id": r[1],
                        "chunk_type": r[2],
                        "doc_number": r[3],
                        "title": r[4],
                        "eff_from": str(r[5]) if r[5] else None,
                        "eff_to": str(r[6]) if r[6] else None,
                        "status_flag": r[7],
                        "eff_flag": r[8],
                        "root_path": r[9],
                        "doc_type": r[10],
                        "issue_date": str(r[11]) if r[11] else None,
                        "source_element_id": r[12],
                        "source_url": r[13],
                    }
                    for r in cur.fetchall()
                }

    def expand_paths(self, seed_keys: list[str], limit: int = 80) -> dict:
        """Postgres ltree expand. Seeds are ltree path strings."""
        if not seed_keys:
            return _empty_expansion()

        path_candidates = _seed_path_candidates(seed_keys)

        with get_db() as conn:
            with conn.cursor() as cur:
                if not path_candidates:
                    return _empty_expansion()
                # The gist <@ estimates are huge, so these small lookups cross jit_above_cost:
                # JIT compile cost ~150 ms per query vs a few ms of real work.
                cur.execute("SET LOCAL jit = off")
                cur.execute(
                    """
                    SELECT path::text, doc_id FROM legal_embeddings
                    WHERE path = ANY(%s::ltree[])
                    """,
                    (path_candidates,),
                )
                rows = cur.fetchall()
                if not rows:
                    return _empty_expansion()
                seeds = [r[0] for r in rows]
                doc_ids = list({r[1] for r in rows})
                amendment_paths, amendment_relations = _amendment_paths(cur, seeds, limit)

                return {
                    "sibling_paths": _sibling_paths(cur, seeds, limit),
                    "ancestor_paths": _ancestor_paths(cur, seeds, limit),
                    "parent_clause_paths": _parent_clause_paths(seeds),
                    "cited_paths": _cited_paths(cur, seeds, limit),
                    "amendment_paths": amendment_paths,
                    "amendment_relations": amendment_relations,
                    "related_docs": _related_docs(cur, doc_ids),
                    "repealed_by_docs": _repealed_by_docs(cur, doc_ids),
                    "repeal_boundaries": _repeal_boundaries(cur, doc_ids),
                }
