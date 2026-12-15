"""Fill missing_content findings without LLM calls; dry-run unless --apply is given."""

from __future__ import annotations

import argparse
import csv
import json
import re
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse, unquote

from app.infrastructure.legal_corpus.external_refs import (
    normalize_doc_number,
    document_name_index,
    _name_key,
)


def read_requests(path: Path) -> list[dict]:
    """Merge case/spacing duplicates and prioritize by unresolved occurrences."""
    merged = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"reason", "identifier", "occurrences"} <= set(reader.fieldnames or []):
            raise ValueError("Expected reason, identifier, occurrences columns")
        for row in reader:
            if row["reason"] != "missing_content":
                continue
            identifier = row["identifier"].strip()
            count = int(row["occurrences"])
            if not identifier or count < 1:
                raise ValueError("Invalid missing_content identifier/occurrences")
            key = normalize_doc_number(identifier)
            item = merged.setdefault(key, dict(identifier=identifier, occurrences=0))
            item["occurrences"] += count
    return sorted(merged.values(), key=lambda r: (-r["occurrences"], r["identifier"]))


def make_plan(
    requests: list[dict], documents: list[dict], populated: set[str]
) -> list[dict]:
    numbers = {}
    metadata = {}
    for doc in documents:
        numbers.setdefault(normalize_doc_number(doc["doc_num"] or ""), []).append(doc)
        metadata[doc["doc_id"]] = doc
    names = document_name_index(metadata)
    result = []
    seen = set()
    for request in requests:
        candidates = numbers.get(normalize_doc_number(request["identifier"]), [])
        if not candidates:
            candidates = [
                metadata[d] for d in names.get(_name_key(request["identifier"]), [])
            ]
        row = dict(request, doc_id="", doc_num="", title="", source_url="")
        if not candidates:
            row["status"] = "metadata_not_found"
        elif len(candidates) != 1:
            row["status"] = "ambiguous_metadata"
        else:
            row.update(candidates[0])
            doc_id = row["doc_id"]
            if doc_id in seen:
                row["status"] = "duplicate_document"
            else:
                seen.add(doc_id)
                row["status"] = "already_populated" if doc_id in populated else "ready"
        result.append(row)
    return result


def source_slug(doc: dict) -> str:
    from scripts.crawl_vbpl.fetch_list import slugify_title

    source = urlparse(doc.get("source_url") or "")
    if source.hostname:
        if source.scheme != "https" or source.hostname.lower() != "vbpl.vn":
            raise ValueError("Unsupported source host/scheme")
        prefix = "/van-ban/chi-tiet/"
        if source.path.startswith(prefix):
            slug = unquote(source.path[len(prefix) :])
            if "/" in slug or not slug.endswith("--" + doc["doc_id"]):
                raise ValueError("Source URL does not match document ID")
            return slug
    # Legacy portal URLs and blank URLs use the project's existing slug convention.
    return slugify_title(doc["title"], doc["doc_id"])


def validate_download(meta: dict, text: str, expected: dict) -> None:
    if str(meta.get("doc_id") or "") != expected["doc_id"]:
        raise ValueError("Downloaded document ID mismatch")
    if normalize_doc_number(meta.get("doc_num") or "") != normalize_doc_number(
        expected["doc_num"] or ""
    ):
        raise ValueError("Downloaded document number mismatch")
    if not text.strip():
        raise ValueError("Downloaded full text is empty")


def prepare_folder(doc: dict, output: Path, delay: float) -> dict:
    """Cache checked crawler artifacts; never read the unrelated corpus folders."""
    from app.infrastructure.legal_corpus.assemble import load_document_folder
    from scripts.crawl_vbpl.common import detail_url, fetch_document_detail

    doc_id = doc["doc_id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", doc_id):
        raise ValueError("Unsupported document ID for cache folder")
    folder = output / "documents" / doc_id
    if not all(
        (folder / name).is_file()
        for name in ("thuoc_tinh.json", "van_ban.md", "luoc_do.json")
    ):
        from scripts.crawl_vbpl.convert import (
            build_luoc_do,
            build_thuoc_tinh,
            html_to_markdown,
        )

        slug = source_slug(doc)
        try:
            detail = fetch_document_detail(slug, doc_id)
        finally:
            time.sleep(delay)
        if not isinstance(detail.get("attributes"), dict):
            raise ValueError("Source returned no document attributes")
        meta = build_thuoc_tinh(
            detail["attributes"], source_url=detail_url(slug, tabs="toan-van")
        )
        text = html_to_markdown(detail.get("html") or "")
        validate_download(meta, text, doc)
        folder.mkdir(parents=True, exist_ok=True)
        files = {
            "thuoc_tinh.json": json.dumps(meta, ensure_ascii=False),
            "van_ban.md": text,
            "luoc_do.json": json.dumps(
                build_luoc_do(detail["attributes"]), ensure_ascii=False
            ),
        }
        for name, content in files.items():
            temp = folder / (name + ".tmp")
            temp.write_text(content, encoding="utf-8")
            temp.replace(folder / name)
    meta = json.loads((folder / "thuoc_tinh.json").read_text(encoding="utf-8"))
    validate_download(meta, (folder / "van_ban.md").read_text(encoding="utf-8"), doc)
    artifacts = load_document_folder(folder)
    if not artifacts["chunks"] or not any(
        (c.get("chunk_type") or "body") in ("body", "effectivity")
        and (c.get("chunk_text") or "").strip()
        for c in artifacts["chunks"]
    ):
        raise ValueError("No usable body chunks; inspect downloaded document")
    return artifacts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("findings", type=Path)
    ap.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Dedicated cache, checkpoint and reports directory",
    )
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument(
        "--apply", action="store_true", help="Download and ingest with local embeddings"
    )
    mode.add_argument(
        "--download-only",
        action="store_true",
        help="Download/validate/cache without embedding or DB writes",
    )
    ap.add_argument(
        "--limit", type=int, help="Maximum ready documents attempted this run"
    )
    ap.add_argument(
        "--delay",
        type=float,
        default=3.0,
        help="Seconds after each source request (minimum 2)",
    )
    args = ap.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        ap.error("--limit must be positive")
    if not 2 <= args.delay <= 60:
        ap.error("--delay must be between 2 and 60 seconds")
    requests = read_requests(args.findings)
    from app.infrastructure.db.connection import get_db, transaction

    with get_db() as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute("SELECT doc_id,doc_num,title,source_url FROM legal_documents")
        documents = [
            dict(zip(("doc_id", "doc_num", "title", "source_url"), row))
            for row in cur.fetchall()
        ]
        cur.execute("SELECT DISTINCT doc_id FROM legal_embeddings")
        populated = {r[0] for r in cur.fetchall()}
    plan = make_plan(requests, documents, populated)
    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    attempted = 0
    ingest = None
    setup_error = None
    for doc in plan:
        result = dict(doc)
        if doc["status"] == "ready" and (args.apply or args.download_only):
            if setup_error:
                result["status"] = "blocked_setup"
                result["error_code"] = setup_error
            elif args.limit is not None and attempted >= args.limit:
                result["status"] = "deferred"
            else:
                attempted += 1
                try:
                    artifacts = prepare_folder(doc, args.output, args.delay)
                    result["chunk_count"] = len(artifacts["chunks"])
                    result["status"] = "downloaded"
                    if args.apply:
                        from app.application.use_cases.legal_ingest import (
                            IngestLegalDocument,
                        )
                        from app.infrastructure.db.legal_repository import (
                            PgLegalDocumentRepository,
                            PgLegalChunkRepository,
                        )
                        from app.infrastructure.legal_corpus.checkpoint import (
                            mark_completed,
                            checkpoint_path_for,
                        )

                        with transaction() as conn, conn.cursor() as cur:
                            # Concurrent runs must not re-embed or overwrite a now-populated document.
                            cur.execute(
                                "SELECT doc_id FROM legal_documents WHERE doc_id=%s FOR UPDATE",
                                (doc["doc_id"],),
                            )
                            if cur.fetchone() is None:
                                raise ValueError("Document disappeared before ingest")
                            cur.execute(
                                "SELECT 1 FROM legal_embeddings WHERE doc_id=%s LIMIT 1",
                                (doc["doc_id"],),
                            )
                            if cur.fetchone():
                                result["status"] = "already_populated"
                            else:
                                if ingest is None:
                                    from app.infrastructure.embeddings.hf_embedder import (
                                        HuggingFaceEmbedder,
                                    )

                                    ingest = IngestLegalDocument(
                                        PgLegalDocumentRepository(),
                                        PgLegalChunkRepository(),
                                        HuggingFaceEmbedder(),
                                    )
                                ingest.execute(
                                    **{
                                        k: artifacts[k]
                                        for k in (
                                            "thuoc_tinh",
                                            "chunks",
                                            "relations",
                                            "stub_docs",
                                            "legal_nodes",
                                            "path_relations",
                                        )
                                    }
                                )
                                result["status"] = "ingested"
                        if result["status"] == "ingested":
                            mark_completed(
                                checkpoint_path_for(args.output),
                                doc_id=doc["doc_id"],
                                folder=args.output / "documents" / doc["doc_id"],
                                chunk_count=result["chunk_count"],
                            )
                except Exception as exc:
                    # Driver/network errors may include credentials; log only their type.
                    result["status"] = "failed"
                    result["error_type"] = type(exc).__name__
                    if isinstance(exc, ModuleNotFoundError):
                        setup_error = "missing_dependency:" + (exc.name or "unknown")
                    elif isinstance(exc, RuntimeError) and str(exc).startswith(
                        "VBPL_COOKIE env var is required."
                    ):
                        setup_error = "missing_VBPL_COOKIE"
                    result["error_code"] = setup_error or "document_processing_failed"
                print(
                    json.dumps(
                        {
                            k: result.get(k)
                            for k in (
                                "doc_id",
                                "identifier",
                                "status",
                                "chunk_count",
                                "error_type",
                                "error_code",
                            )
                        },
                        ensure_ascii=False,
                    ),
                    flush=True,
                )
        results.append(result)
        temp = args.output / "results.json.tmp"
        temp.write_text(
            json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temp.replace(args.output / "results.json")
    counts = Counter(r["status"] for r in results)
    summary = dict(
        mode="apply"
        if args.apply
        else "download-only"
        if args.download_only
        else "dry-run",
        requests=len(requests),
        attempted=attempted,
        counts=dict(counts),
        llm_calls=0,
    )
    (args.output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary), flush=True)
    return 2 if counts["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
