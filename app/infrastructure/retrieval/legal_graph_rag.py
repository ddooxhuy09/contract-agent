"""GraphRAG on Postgres: hybrid seeds → expand (ltree tree + in-doc citations +
legal_document_relations) → hydrate by path."""

import re
from datetime import date

from app.core.dates import parse_as_of
from app.core.logging import logger
from app.core.masking import mask_for_log
from app.core.settings import get_settings
from app.domain.entities.search import RetrievedChunk
from app.domain.ports.repositories import LegalChunkRepository
from app.domain.ports.services import LegalVectorSearch
from app.infrastructure.legal_corpus.muc_luc_paths import chunk_ref_to_ltree
from app.infrastructure.retrieval.query_rewrite import rewrite_legal_query
from app.infrastructure.retrieval.normative_rank import normative_rank
from app.infrastructure.retrieval.scope_match import (
    contract_context,
    filter_sector_mismatches,
)

# 0/? 1 còn 2 hết/ngưng 3 chưa HL 4 hết 1 phần 5 còn 1 phần
_STATUS_RANK = {0: 0.40, 1: 1.00, 2: 0.00, 3: 0.55, 4: 0.50, 5: 0.85}

# Core labor-law instruments searched on their own for labor queries (document numbers, not ids).
LABOR_CORE_DOC_NUMS = ("45/2019/QH14", "145/2020/NĐ-CP")
_LABOR_QUERY = re.compile(r"lao\s*động|hđlđ", re.IGNORECASE)


def _chunk_key(meta: dict) -> str | None:
    return meta.get("path")


def _to_ltree_key(key: str | None) -> str | None:
    if not key:
        return None
    if ":" in key:
        return chunk_ref_to_ltree(key) or key
    return key


class LegalGraphRag:
    def __init__(
        self,
        legal_search: LegalVectorSearch,
        legal_chunks: LegalChunkRepository,
    ):
        self._search = legal_search
        self._chunks = legal_chunks

    def _expand(self, seed_keys: list[str]) -> dict:
        """Siblings/ancestors via ltree, cited provisions via legal_path_relations,
        related/repealing docs via legal_document_relations."""
        path_keys = [k for k in (_to_ltree_key(k) for k in seed_keys) if k]
        try:
            return self._chunks.expand_paths(path_keys or seed_keys) or {}
        except Exception as e:
            logger.warning("Postgres ltree expand failed: %s", e)
            return {}

    def _find_seeds(
        self,
        query: str,
        title: str | None,
        summary: str | None,
        contract_type: str | None,
        k_seed: int,
        settings,
    ) -> list[RetrievedChunk]:
        # Do NOT pass contract_type as SQL doc_type_hint — it filters legal rows by
        # title/doc_type ILIKE and often zeros the corpus (e.g. "HĐLĐ" vs "Nghị định").
        # contract_type is already folded into the query text by rewrite_legal_query.
        seeds = self._search.search(
            query,
            k=k_seed,
            min_score=settings.similarity_threshold,
        )
        if not seeds:
            logger.warning(
                "LegalGraphRag: 0 seeds above threshold=%.2f; retrying without score floor query=%r",
                settings.similarity_threshold,
                mask_for_log(query, 80),
            )
            seeds = self._search.search(query, k=k_seed, min_score=0.0)

        # Self-correct: if the combined query still returns nothing, try narrower
        # single-source formulations (LLM-free) before giving up for this clause.
        if not seeds:
            variants = []
            if contract_type:
                variants.append(contract_type.strip())
            if title:
                variants.append(title.strip())
            if summary:
                variants.append(summary.strip())
            for variant in dict.fromkeys(v for v in variants if v):
                hits = self._search.search(variant, k=k_seed, min_score=0.0)
                if hits:
                    logger.info(
                        "LegalGraphRag: seed recovery via narrow query %r hits=%s",
                        mask_for_log(variant, 60), len(hits),
                    )
                    seeds = hits
                    break
        if not seeds:
            logger.warning("LegalGraphRag: still 0 seeds after narrow query fallbacks query=%r", mask_for_log(query, 80))
        return seeds

    def _filter_seeds_by_sector(
        self,
        seeds: list[RetrievedChunk],
        ctx: str,
        title: str | None,
        summary: str | None,
        k_seed: int,
    ) -> list[RetrievedChunk]:
        """Drop sector-specific instruments (oil & gas offshore, aviation, …) when
        the contract context does not belong to that sector."""
        kept, dropped = filter_sector_mismatches(seeds, ctx)
        if dropped:
            logger.info(
                "LegalGraphRag: dropped %s sector-mismatch seed(s) e.g. %r",
                len(dropped),
                (dropped[0].metadata.get("title") or dropped[0].metadata.get("doc_number") or "")[:80],
            )
        if kept:
            return kept
        # All hits were niche circulars — re-seed on general labor law so
        # clauses (OT, kỷ luật, BHXH…) are not left with empty grounding.
        logger.info(
            "LegalGraphRag: sector filter emptied seeds; recovering via Bộ luật Lao động"
        )
        recovery_q = " ".join(
            p
            for p in (
                "Bộ luật Lao động",
                (title or "").strip(),
                (summary or "").strip()[:200],
            )
            if p
        )
        recovered = self._search.search(recovery_q, k=k_seed, min_score=0.0)
        kept2, _ = filter_sector_mismatches(recovered, ctx) if ctx else (recovered, [])
        return kept2

    @staticmethod
    def _hydrated_chunk(path_key: str, text: str, meta: dict, role: str) -> RetrievedChunk:
        return RetrievedChunk(
            content=text,
            score=None,
            metadata={
                "path": path_key,
                "doc_id": meta.get("doc_id"),
                "chunk_type": meta.get("chunk_type", "body"),
                "doc_number": meta.get("doc_number"),
                "title": meta.get("title"),
                "eff_from": meta.get("eff_from"),
                "eff_to": meta.get("eff_to"),
                "status_flag": meta.get("status_flag"),
                "eff_flag": meta.get("eff_flag"),
                "root_path": meta.get("root_path"),
                "doc_type": meta.get("doc_type"),
                "issue_date": meta.get("issue_date"),
                "source_element_id": meta.get("source_element_id"),
                "source_url": meta.get("source_url"),
                "role": role,
            },
        )

    def _expand_seeds(self, by_path: dict[str, RetrievedChunk], query: str) -> tuple[set[str], int]:
        """Add sibling/ancestor/related/superseding chunks to ``by_path`` (mutated in place).

        Returns ``(repealed_doc_ids, superseding_added)``.
        """
        seed_keys = list(by_path.keys())
        expansion = self._expand(seed_keys)
        sibling_paths = expansion.get("sibling_paths") or []
        ancestor_paths = expansion.get("ancestor_paths") or []
        parent_clause_paths = expansion.get("parent_clause_paths") or []
        cited_paths = expansion.get("cited_paths") or []
        amendment_paths = expansion.get("amendment_paths") or []
        amendment_relations = expansion.get("amendment_relations") or []
        related_docs = expansion.get("related_docs") or []
        repealed = set(expansion.get("repealed_by_docs") or [])

        hydrate_paths = list(
            dict.fromkeys([*cited_paths, *amendment_paths, *sibling_paths, *ancestor_paths, *parent_clause_paths])
        )
        texts = self._chunks.get_texts_by_paths(hydrate_paths)
        meta_rows = self._chunks.get_meta_by_paths(hydrate_paths)

        for path_key, text in texts.items():
            if path_key in by_path:
                continue
            role = "sibling" if path_key in sibling_paths else "ancestor"
            if path_key in parent_clause_paths:
                role = "sibling"
            if path_key in cited_paths:
                role = "cited"
            elif path_key in amendment_paths:
                role = "amendment"
            by_path[path_key] = self._hydrated_chunk(path_key, text, meta_rows.get(path_key, {}), role)

        for relation in amendment_relations:
            if relation["path"] in by_path:
                metadata = by_path[relation["path"]].metadata
                metadata.setdefault("provision_relations", []).append(
                    {k: relation[k] for k in ("source_path", "target_path", "ref_type")}
                )

        if related_docs:
            related_hits = self._search.search_in_docs(query, related_docs, k=2)
            for h in related_hits:
                key = _chunk_key(h.metadata)
                if not key or key in by_path:
                    continue
                h.metadata["role"] = "related"
                if h.metadata.get("doc_id") in repealed:
                    h.metadata["note"] = "source_doc_may_be_repealed"
                by_path[key] = h

        if repealed and len(by_path) > 2:
            for _key, chunk in list(by_path.items()):
                if chunk.metadata.get("doc_id") in repealed and chunk.metadata.get("role") == "seed":
                    chunk.metadata["note"] = "source_doc_may_be_repealed"

        superseding_added = 0
        if repealed:
            for d_id in repealed:
                superseding_hits = self._search.search_in_docs(query, [d_id], k=2)
                for h in superseding_hits:
                    key = _chunk_key(h.metadata)
                    if not key or key in by_path:
                        continue
                    h.metadata["role"] = "superseding"
                    h.metadata["note"] = f"replaces {d_id}"
                    by_path[key] = h
                    superseding_added += 1
        # Full-repeal edges can be newer than the cached document status.
        for chunk in by_path.values():
            boundary = self._as_date((expansion.get("repeal_boundaries") or {}).get(chunk.metadata.get("doc_id")))
            current_end = self._as_date(chunk.metadata.get("eff_to"))
            if boundary and (not current_end or boundary < current_end):
                chunk.metadata["eff_to"] = boundary.isoformat()
        return repealed, superseding_added

    def _add_labor_scope(self, by_path: dict[str, RetrievedChunk], query: str) -> None:
        """Global seeds can be crowded out by unrelated decrees; also search inside the core labor-law
        instruments so the Labor Code can surface for a labor question."""
        for h in self._search.search_in_doc_nums(query, list(LABOR_CORE_DOC_NUMS), k=3):
            key = _chunk_key(h.metadata)
            if key and key not in by_path:
                h.metadata["role"] = "labor_scope"
                by_path[key] = h

    def retrieve_for_clause(
        self,
        title: str | None,
        summary: str | None,
        *,
        contract_type: str | None = None,
        k_seed: int = 4,
        max_total: int = 10,
        as_of_date: str | None = None,
    ) -> list[RetrievedChunk]:
        settings = get_settings()
        query = rewrite_legal_query(title, summary, contract_type)
        ctx = contract_context(contract_type, title, summary)
        seeds = self._find_seeds(query, title, summary, contract_type, k_seed, settings)
        if seeds and ctx:
            seeds = self._filter_seeds_by_sector(seeds, ctx, title, summary, k_seed)
        for s in seeds:
            s.metadata["role"] = "seed"

        by_path: dict[str, RetrievedChunk] = {}
        for s in seeds:
            key = _chunk_key(s.metadata)
            if key:
                by_path[key] = s
        repealed: set[str] = set()
        superseding_added = 0
        if by_path:
            repealed, superseding_added = self._expand_seeds(by_path, query)
        if settings.rag_labor_scope and (_LABOR_QUERY.search(query) or _LABOR_QUERY.search(contract_type or "")):
            self._add_labor_scope(by_path, query)

        ordered = self._order_for_prompt(list(by_path.values()), as_of=as_of_date)
        if ctx:
            ordered, dropped_final = filter_sector_mismatches(ordered, ctx)
            if dropped_final:
                logger.info(
                    "LegalGraphRag: filtered %s sector-mismatch chunk(s) pre-prompt",
                    len(dropped_final),
                )
        # Prefer còn hiệu lực; drop expired chunks when any effective alternative exists.
        effective = [
            c for c in ordered if LegalGraphRag._validity_key(c, as_of_date)[0] == 0
        ]
        ordered = effective
        result = ordered[:max_total]
        logger.info(
            "LegalGraphRag query=%r seeds=%s repealed_seeds=%s superseding=%s total=%s",
            query[:80],
            sum(1 for c in result if c.metadata.get("role") == "seed"),
            len(repealed) if repealed else 0,
            superseding_added,
            len(result),
        )
        return result

    @staticmethod
    def format_context(chunks: list[RetrievedChunk], max_chars: int | None = 7000) -> str:
        _SF_MAP = {
            0: "chưa xác định",
            1: "còn hiệu lực",
            2: "hết hiệu lực",
            3: "chưa có hiệu lực",
            4: "hết hiệu lực một phần",
            5: "có hiệu lực một phần",
        }
        sections = {
            "seed": [],
            "superseding": [],
            "cited": [],
            "amendment": [],
            "sibling": [],
            "ancestor": [],
            "related": [],
        }
        for c in chunks:
            role = c.metadata.get("role") or "seed"
            if role not in sections:
                role = "seed"
            label = c.metadata.get("doc_number") or c.metadata.get("title") or "Nguồn"
            ref = c.metadata.get("path") or ""
            note = c.metadata.get("note")
            status_text = c.metadata.get("eff_flag") or ""
            if not status_text:
                sf = c.metadata.get("status_flag")
                status_text = _SF_MAP.get(sf, "") if sf is not None else ""
            header = f"[{label} | {ref} | {role}]"
            if status_text:
                header += f" [{status_text}]"
            doc_type = c.metadata.get("doc_type")
            if doc_type:
                header += f" [{doc_type}]"
            issue_date = str(c.metadata.get("issue_date") or "")
            if issue_date and len(issue_date) >= 4:
                header += f" [{issue_date[:4]}]"
            if note:
                header += f" ({note})"
            for relation in c.metadata.get("provision_relations") or []:
                header += (
                    f"\nQuan hệ {relation['ref_type']}: {relation['source_path']} → {relation['target_path']}"
                    " (đối chiếu nội dung và ngày hiệu lực; không tự suy ra trạng thái)."
                )
            if c.metadata.get("evidence_paths"):
                paths = c.metadata.get("evidence_paths") or []
                if len(paths) > 1:
                    header += "\nCác path nguồn của từng khoản trong Điều này: " + ", ".join(paths)
            sections[role].append(f"{header}\n{c.content}")

        blocks = []
        if sections["seed"]:
            blocks.append("### Điều luật seed (truy hồi trực tiếp)\n" + "\n\n".join(sections["seed"]))
        if sections["superseding"]:
            blocks.append(
                "### Văn bản thay thế / kế thừa (thay cho seed đã hết hiệu lực)\n"
                + "\n\n".join(sections["superseding"])
            )
        if sections["cited"]:
            blocks.append(
                "### Điều khoản được seed dẫn chiếu (cùng hoặc khác văn bản)\n"
                + "\n\n".join(sections["cited"])
            )
        if sections["amendment"]:
            blocks.append(
                "### Điều khoản liên quan sửa đổi / bãi bỏ (cần đối chiếu hiệu lực)\n"
                + "\n\n".join(sections["amendment"])
            )
        if sections["sibling"] or sections["ancestor"]:
            blocks.append(
                "### Cùng khoản / ngữ cảnh cây (hydrate GraphRAG)\n"
                + "\n\n".join(sections["sibling"] + sections["ancestor"])
            )
        if sections["related"]:
            blocks.append(
                "### Văn bản liên quan (BASED_ON/CITES/AMENDS…)\n"
                + "\n\n".join(sections["related"])
            )
        text = "\n\n".join(blocks)
        return text[:max_chars]

    @staticmethod
    def _doc_type_rank(doc_type: str | None, title: str | None = None) -> float:
        return normative_rank(doc_type, title)

    @staticmethod
    def _as_date(value: object) -> date | None:
        if value is None:
            return None
        text = str(value).strip()
        if not text:
            return None
        try:
            return parse_as_of(text)
        except Exception:
            return None

    @staticmethod
    def _validity_key(chunk: RetrievedChunk, as_of: str | None = None) -> tuple[int, float, int]:
        """Return (priority, -status_rank, -year). priority 0 = usable in prompt.

        ``as_of`` may be ISO or dd/mm/yyyy (contract signing date). Always parse
        to ``date`` — never lex-compare ``15/07/2026`` against ``2025-02-15``.
        """
        sf_raw = chunk.metadata.get("status_flag")
        try:
            sf = int(sf_raw) if sf_raw is not None else 0
        except (TypeError, ValueError):
            sf = 0
        ref = parse_as_of(as_of) if as_of else date.today()
        from_d = LegalGraphRag._as_date(chunk.metadata.get("eff_from"))
        to_d = LegalGraphRag._as_date(chunk.metadata.get("eff_to"))

        # Hard expire: status=2 OR eff_to already passed (even if VBPL cache says còn HL)
        if (to_d and to_d <= ref) or (sf == 2 and not (to_d and ref < to_d)):
            priority = 99
        elif (from_d and from_d > ref) or (sf == 3 and not from_d):
            priority = 50  # chưa có hiệu lực
        else:
            priority = 0  # 0/? 1 còn 4/5 một phần

        rank = 0.0 if priority == 99 else _STATUS_RANK.get(sf, 0.40)

        year_val = 0
        issue_date = chunk.metadata.get("issue_date")
        for src in (issue_date, chunk.metadata.get("eff_from")):
            if isinstance(src, str) and len(src) >= 4:
                try:
                    year_val = int(src[:4])
                    break
                except ValueError:
                    continue

        return (priority, -rank, -year_val)

    @staticmethod
    def _order_for_prompt(chunks: list[RetrievedChunk], as_of: str | None = None) -> list[RetrievedChunk]:
        """Order: effectiveness → seeds (hybrid-search order) → expansion (authority/status/year/score).

        Seeds keep the ranking that produced them. Re-sorting them by instrument
        level moves relevant provisions below rank 5 once expansion chunks are
        merged; the authority hierarchy only orders hydrated context chunks,
        which have no retrieval score of their own.
        """
        role_rank = {"seed": 0, "labor_scope": 0.5, "cited": 0.8, "amendment": 0.9, "sibling": 1, "ancestor": 2, "related": 3, "superseding": 0}
        positions = {id(chunk): index for index, chunk in enumerate(chunks)}

        def key(chunk: RetrievedChunk):
            priority, status_rank, year_rank = LegalGraphRag._validity_key(chunk, as_of)
            rank = role_rank.get(chunk.metadata.get("role") or "seed", 9)
            if rank < 1:  # seeds and labor-scope hits keep the order they were retrieved in
                return (priority, rank, positions[id(chunk)], 0.0, 0, 0, 0.0)
            return (
                priority,
                rank,
                0,
                -LegalGraphRag._doc_type_rank(
                    chunk.metadata.get("doc_type"),
                    chunk.metadata.get("title"),
                ),
                status_rank,
                year_rank,
                -(chunk.score or 0),
            )

        keyed = [(chunk, key(chunk)) for chunk in chunks]
        keyed.sort(key=lambda pair: pair[1])
        return [chunk for chunk, _ in keyed]
