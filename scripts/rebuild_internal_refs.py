"""Recompute same-document citation edges (legal_path_relations, ref_type='dan_chieu')
from the chunk text already in legal_embeddings — no crawler folders, no re-embedding.

The document's structure (Điều/Khoản/Điểm/Chương) is taken from its chunk paths and
their ancestors, which is what the mục lục produced at ingest. Only dan_chieu rows whose
source lies under the document root are replaced; other ref_types are untouched.

    python -m scripts.rebuild_internal_refs --dry-run --limit 50   # counts only
    python -m scripts.rebuild_internal_refs                        # backup + rewrite

Before writing, the current dan_chieu rows are copied once into
legal_path_relations_dan_chieu_backup (skipped if that table already exists).
"""

from __future__ import annotations

import argparse
import re
import time

from psycopg2.extras import execute_values

from app.infrastructure.db.connection import get_db, transaction
from app.infrastructure.legal_corpus.internal_refs import extract_path_relations
from app.infrastructure.legal_corpus.muc_luc_paths import MucLucIndex, MucLucNode

BACKUP = "legal_path_relations_dan_chieu_backup"


def _level(token: str) -> str:
    if re.fullmatch(r"D\d+[a-z]*", token):
        return "Article"
    if token.startswith("K"):
        return "Clause"
    if re.fullmatch(r"C\d+", token):
        return "Chapter"
    if re.fullmatch(r"[a-z]+", token):
        return "Point"
    return "Other"


def index_from_paths(paths: list[str]) -> MucLucIndex:
    """Structural nodes (no doc root) implied by chunk paths and their ancestors."""
    seen: dict[str, MucLucNode] = {}
    for p in paths:
        parts = p.split(".")[1:]
        for i in range(1, len(parts) + 1):
            sp = ".".join(parts[:i])
            if sp not in seen:
                seen[sp] = MucLucNode(
                    id=sp,
                    title="",
                    level=_level(parts[i - 1]),
                    path=sp,
                    parent_path=".".join(parts[: i - 1]) or None,
                    is_leaf=False,
                )
    nodes = list(seen.values())
    return MucLucIndex(nodes=nodes, id_to_node=dict(seen), id_to_path={}, cut_leaves=[], appendix_roots=[])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="count only, write nothing")
    ap.add_argument("--limit", type=int, default=None, help="max documents")
    args = ap.parse_args(argv)

    with get_db() as conn, conn.cursor() as cur:
        cur.execute("SELECT DISTINCT subpath(path, 0, 1)::text FROM legal_embeddings ORDER BY 1")
        roots = [r[0] for r in cur.fetchall()]
        if args.limit:
            roots = roots[: args.limit]
        if not args.dry_run:
            cur.execute("SELECT to_regclass(%s)", (BACKUP,))
            if cur.fetchone()[0] is None:
                cur.execute(
                    f"CREATE TABLE {BACKUP} AS SELECT * FROM legal_path_relations "
                    "WHERE ref_type = 'dan_chieu'"
                )
                print(f"backup -> {BACKUP}")

    t0 = time.time()
    old_total = new_total = 0
    for i, root in enumerate(roots, 1):
        with transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT path::text, chunk_type, chunk_text FROM legal_embeddings "
                "WHERE path <@ %s::ltree",
                (root,),
            )
            chunks = [{"path": p, "chunk_type": t, "chunk_text": x} for p, t, x in cur.fetchall()]
            rows = extract_path_relations(chunks, index_from_paths([c["path"] for c in chunks]))
            cur.execute(
                "SELECT count(*) FROM legal_path_relations "
                "WHERE ref_type = 'dan_chieu' AND source_path <@ %s::ltree",
                (root,),
            )
            old_total += cur.fetchone()[0]
            new_total += len(rows)
            if not args.dry_run:
                cur.execute(
                    "DELETE FROM legal_path_relations "
                    "WHERE ref_type = 'dan_chieu' AND source_path <@ %s::ltree",
                    (root,),
                )
                execute_values(
                    cur,
                    "INSERT INTO legal_path_relations (source_path, target_path, ref_type) "
                    "VALUES %s ON CONFLICT DO NOTHING",
                    [(r["source_path"], r["target_path"]) for r in rows],
                    template="(%s::ltree, %s::ltree, 'dan_chieu')",
                )
        if i % 2000 == 0 or i == len(roots):
            print(f"{i}/{len(roots)} docs  old={old_total} new={new_total}  {time.time() - t0:.0f}s", flush=True)

    print(f"Done{' (dry-run)' if args.dry_run else ''}: docs={len(roots)} old={old_total} new={new_total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
