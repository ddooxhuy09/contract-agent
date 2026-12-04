"""Repair, rebuild and audit provision references from Postgres, without embedding."""

from __future__ import annotations

import argparse
import csv
import json
import tempfile
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from psycopg2.extras import execute_values

from app.infrastructure.db.connection import get_db
from app.infrastructure.legal_corpus.external_refs import (
    document_number_index,
    document_name_index,
    extract_external_relations,
)
from app.infrastructure.legal_corpus.internal_refs import (
    extract_path_relations,
    index_from_paths,
)
from app.infrastructure.legal_corpus.muc_luc_paths import sanitize_doc_id_for_ltree


def canonical_path(path: str, aliases: dict[str, set[str]], load_index) -> str | None:
    """Replace only a uniquely mapped root whose exact structural node exists."""
    root, dot, suffix = path.partition(".")
    candidates = aliases.get(root, set())
    if len(candidates) != 1 or not dot:
        return None
    target_root = next(iter(candidates))
    if suffix not in load_index(target_root).id_to_node:
        return None
    return target_root + "." + suffix


def insert_rows(cur, rows: list[dict]) -> None:
    if rows:
        execute_values(
            cur,
            "INSERT INTO legal_path_relations(source_path,target_path,ref_type) VALUES %s ON CONFLICT DO NOTHING",
            [(r["source_path"], r["target_path"], r["ref_type"]) for r in rows],
            template="(%s::ltree,%s::ltree,%s)",
        )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scope", choices=["internal", "cross", "all"], default="internal")
    modes = ap.add_mutually_exclusive_group()
    modes.add_argument("--dry-run", action="store_true")
    modes.add_argument("--audit-only", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--after-root", default="")
    ap.add_argument("--report-dir", type=Path)
    ap.add_argument(
        "--findings-file",
        type=Path,
        help="Process only source roots from an existing findings CSV",
    )
    args = ap.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        ap.error("--limit must be positive")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    report_dir = (
        args.report_dir
        or Path(tempfile.gettempdir()) / "contractlens-legal-refs" / stamp
    )
    report_dir.mkdir(parents=True, exist_ok=True)
    findings_file = (report_dir / "findings.csv").open(
        "x", encoding="utf-8", newline=""
    )
    findings = csv.DictWriter(
        findings_file, fieldnames=["source_path", "identifier", "reference", "reason"]
    )
    findings.writeheader()
    stats = Counter()
    started = time.monotonic()
    last_root = args.after_root
    failed_roots = []
    writing = not args.dry_run and not args.audit_only

    seen_findings = set()

    def record(item):
        key = tuple(item.get(k, "") for k in findings.fieldnames)
        if key in seen_findings:
            return
        seen_findings.add(key)
        findings.writerow(item)
        stats["reason_" + item["reason"]] += 1

    try:
        with get_db() as conn, conn.cursor() as cur:
            if not writing:
                cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("SET statement_timeout='60s'")
            cur.execute("SET jit=off")
            if not writing:
                cur.execute("SET default_transaction_read_only=on")
            cur.execute(
                "SELECT doc_id,doc_num,path::text,title,doc_type FROM legal_documents"
            )
            docs = cur.fetchall()
            # Keep every actual doc_id under each root, including legacy/mixed roots.
            # A doc_id index probe avoids repeatedly scanning broad GiST ranges.
            cur.execute(
                "SELECT DISTINCT subpath(path,0,1)::text,doc_id FROM legal_embeddings"
            )
            root_docs: dict[str, list[str]] = defaultdict(list)
            for root, doc_id in cur.fetchall():
                root_docs[root].append(doc_id)
            by_number = document_number_index(
                [(root, num) for _, num, root, _, _ in docs]
            )
            by_id = {doc: root for doc, _, root, _, _ in docs}
            metadata = {
                root: dict(
                    title=title or "", doc_num=num or "", doc_type=doc_type or ""
                )
                for _, num, root, title, doc_type in docs
            }
            by_name = document_name_index(metadata)
            aliases: dict[str, set[str]] = defaultdict(set)
            for doc, number, root, _, _ in docs:
                aliases[root].add(root)
                if number:
                    old = sanitize_doc_id_for_ltree(number)
                    aliases[old].add(root)
                    aliases[old + "_" + sanitize_doc_id_for_ltree(doc)].add(root)

            @lru_cache(maxsize=128)
            def load_index(root):
                with conn.cursor() as lookup:
                    lookup.execute(
                        "SELECT path::text FROM legal_embeddings WHERE doc_id=ANY(%s) AND path <@ %s::ltree",
                        (root_docs.get(root, []), root),
                    )
                    return index_from_paths([r[0] for r in lookup.fetchall()])

            cur.execute("SELECT ref_type,count(*) FROM legal_path_relations GROUP BY 1")
            before = dict(cur.fetchall())
            if writing:
                with (report_dir / "relations_before.csv").open(
                    "x", encoding="utf-8", newline=""
                ) as backup:
                    cur.copy_expert(
                        "COPY (SELECT * FROM legal_path_relations ORDER BY id) TO STDOUT WITH CSV HEADER",
                        backup,
                    )
                conn.commit()
                print(f"Backup: {report_dir / 'relations_before.csv'}", flush=True)

            if args.scope in ("cross", "all") and not args.audit_only:
                cur.execute(
                    "SELECT id,source_path::text,target_path::text,ref_type FROM legal_path_relations WHERE ref_type<>'dan_chieu' ORDER BY id"
                )
                for row_id, source, target, kind in cur.fetchall():
                    new_source = canonical_path(source, aliases, load_index)
                    new_target = canonical_path(target, aliases, load_index)
                    if not new_source or not new_target:
                        record(
                            dict(
                                source_path=source,
                                identifier=target,
                                reference=kind,
                                reason="unresolved_legacy_path",
                            )
                        )
                        continue
                    if (source, target) != (new_source, new_target):
                        stats["legacy_edges_repaired"] += 1
                        if writing:
                            insert_rows(
                                cur,
                                [
                                    dict(
                                        source_path=new_source,
                                        target_path=new_target,
                                        ref_type=kind,
                                    )
                                ],
                            )
                            cur.execute(
                                "DELETE FROM legal_path_relations WHERE id=%s",
                                (row_id,),
                            )
                if writing:
                    conn.commit()

            cur.execute(
                "SELECT DISTINCT subpath(source_path,0,1)::text FROM legal_path_relations"
            )
            roots = sorted(
                root
                for root in set(root_docs) | {r[0] for r in cur.fetchall()}
                if root > args.after_root
            )
            if args.findings_file:
                with args.findings_file.open(
                    encoding="utf-8-sig", newline=""
                ) as stream:
                    selected_roots = {
                        r["source_path"].split(".")[0] for r in csv.DictReader(stream)
                    }
                roots = [r for r in roots if r in selected_roots]
            if args.limit:
                roots = roots[: args.limit]
            conn.commit()
            for i, root in enumerate(roots, 1):
                seen_findings.clear()
                try:
                    columns = (
                        "path::text,NULL::text,NULL::text"
                        if args.audit_only
                        else "path::text,chunk_type,chunk_text"
                    )
                    cur.execute(
                        f"SELECT {columns} FROM legal_embeddings WHERE doc_id=ANY(%s) AND path <@ %s::ltree",
                        (root_docs.get(root, []), root),
                    )
                    chunks = [
                        dict(path=p, chunk_type=t, chunk_text=x)
                        for p, t, x in cur.fetchall()
                    ]
                    index = index_from_paths([c["path"] for c in chunks])
                    cur.execute(
                        "SELECT source_path::text,target_path::text,ref_type FROM legal_path_relations WHERE source_path <@ %s::ltree",
                        (root,),
                    )
                    old = cur.fetchall()
                    selected = [
                        r
                        for r in old
                        if args.scope == "all"
                        or (
                            (r[0].split(".")[0] == r[1].split(".")[0])
                            == (args.scope == "internal")
                        )
                    ]
                    if not args.audit_only:
                        rows = []
                        if args.scope in ("internal", "all"):
                            pending_internal = []
                            rows += extract_path_relations(
                                chunks, index, unresolved=pending_internal
                            )
                            for item in pending_internal:
                                record(item)
                        if args.scope in ("cross", "all"):
                            external, pending = extract_external_relations(
                                chunks,
                                by_number,
                                by_id,
                                load_index,
                                metadata=metadata,
                                by_name=by_name,
                            )
                            rows += external
                            for item in pending:
                                record(item)
                        stats["old_citations"] += sum(
                            k == "dan_chieu" for _, _, k in selected
                        )
                        stats["new_internal"] += sum(
                            r["source_path"].split(".")[0]
                            == r["target_path"].split(".")[0]
                            for r in rows
                        )
                        stats["new_cross"] += sum(
                            r["source_path"].split(".")[0]
                            != r["target_path"].split(".")[0]
                            for r in rows
                        )
                        old_keys = {(s, t) for s, t, k in selected if k == "dan_chieu"}
                        new_keys = {(r["source_path"], r["target_path"]) for r in rows}
                        stats["citations_added"] += len(new_keys - old_keys)
                        stats["citations_removed"] += len(old_keys - new_keys)
                        if writing and old_keys != new_keys:
                            predicate = (
                                ""
                                if args.scope == "all"
                                else (
                                    " AND subpath(source_path,0,1)=subpath(target_path,0,1)"
                                    if args.scope == "internal"
                                    else " AND subpath(source_path,0,1)<>subpath(target_path,0,1)"
                                )
                            )
                            cur.execute(
                                "DELETE FROM legal_path_relations WHERE ref_type='dan_chieu' AND source_path <@ %s::ltree"
                                + predicate,
                                (root,),
                            )
                            insert_rows(cur, rows)
                        selected = [
                            (s, t, k) for s, t, k in selected if k != "dan_chieu"
                        ] + [
                            (r["source_path"], r["target_path"], r["ref_type"])
                            for r in rows
                        ]
                    for source, target, kind in selected:
                        stats["audited_edges"] += 1
                        source_suffix = source.partition(".")[2]
                        target_root, _, target_suffix = target.partition(".")
                        target_index = (
                            index if target_root == root else load_index(target_root)
                        )
                        if source_suffix not in index.id_to_node:
                            record(
                                dict(
                                    source_path=source,
                                    identifier=target,
                                    reference=kind,
                                    reason="dangling_source",
                                )
                            )
                        if target_suffix not in target_index.id_to_node:
                            record(
                                dict(
                                    source_path=source,
                                    identifier=target,
                                    reference=kind,
                                    reason="dangling_target",
                                )
                            )
                    conn.commit()
                    stats["documents_processed"] += 1
                    last_root = root
                except Exception as exc:
                    conn.rollback()
                    failed_roots.append(root)
                    record(
                        dict(
                            source_path=root,
                            identifier="",
                            reference=type(exc).__name__,
                            reason="processing_error",
                        )
                    )
                    print(f"ERROR root={root} type={type(exc).__name__}", flush=True)
                if i % 1000 == 0 or i == len(roots):
                    findings_file.flush()
                    print(
                        f"{i}/{len(roots)} roots; last={root}; {dict(stats)}; {time.monotonic() - started:.0f}s",
                        flush=True,
                    )
            cur.execute("SELECT ref_type,count(*) FROM legal_path_relations GROUP BY 1")
            after = dict(cur.fetchall())
    finally:
        findings_file.close()
    grouped = {}
    with (report_dir / "findings.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = (row["reason"], row["identifier"])
            item = grouped.setdefault(
                key, dict(occurrences=0, sources=set(), sample=row["source_path"])
            )
            item["occurrences"] += 1
            item["sources"].add(row["source_path"].split(".")[0])
    with (report_dir / "remaining_documents.csv").open(
        "x", encoding="utf-8", newline=""
    ) as stream:
        out = csv.writer(stream)
        out.writerow(
            [
                "reason",
                "identifier",
                "occurrences",
                "source_documents",
                "sample_source_path",
            ]
        )
        for (reason, identifier), item in sorted(grouped.items()):
            out.writerow(
                [
                    reason,
                    identifier,
                    item["occurrences"],
                    len(item["sources"]),
                    item["sample"],
                ]
            )
    summary = dict(
        mode="audit" if args.audit_only else "dry-run" if args.dry_run else "write",
        scope=args.scope,
        before=before,
        after=after,
        stats=dict(stats),
        last_root=last_root,
        failed_roots=failed_roots,
        elapsed_seconds=round(time.monotonic() - started, 2),
    )
    (report_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    print(f"Report: {report_dir}", flush=True)
    return 2 if failed_roots else 0


if __name__ == "__main__":
    raise SystemExit(main())
