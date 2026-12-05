"""Monitor every stored legal citation without asking an LLM or changing its verdict."""
from datetime import date
import re

from app.agents.effectivity import upcoming_changes, past_changes, _change_sentence, upcoming_change_risk
from app.agents.effectivity import _HORIZONS
from app.agents.preamble_citations import PreambleCite, _lookup_doc, parse_can_cu_citations
from app.core.dates import parse_vn_date
from app.infrastructure.retrieval.context import get_legal_chunks, get_legal_docs


def scan_legal_alerts(analysis: dict, risks: list[dict], text: str, today: date) -> dict:
    citations = []
    for risk in risks:
        if risk.get("clause_ref") == "Văn bản pháp luật áp dụng":
            continue
        citations.extend((risk.get("clause_ref", "Hợp đồng"), cite) for cite in risk.get("legal_citations") or [])
        for finding in risk.get("findings") or []:
            citations.extend((risk.get("clause_ref", "Hợp đồng"), cite) for cite in finding.get("legal_citations") or [])
    paths = list(dict.fromkeys(cite["evidence_path"] for _, cite in citations if cite.get("evidence_path")))
    metadata = get_legal_chunks().get_meta_by_paths(paths) if paths else {}
    documents = {}
    unresolved = set()
    for clause, citation in citations:
        meta = metadata.get(citation.get("evidence_path"))
        row = {**meta, "doc_num": meta.get("doc_number")} if meta else None
        if row is None and citation.get("doc_number"):
            title = citation.get("title") or ""
            # The provision prefix is a location, not part of the document's identity.
            name = re.sub(r"^(?:Điều|Khoản|Điểm)\s+[^—–]+[—–]\s*", "", title)
            name = re.sub(r"^(?:Điều\s+\d+\s*)?(?:khoản\s+\d+\s*)?(?:điểm\s+\w+\s*)?", "", name, flags=re.I)
            number = citation["doc_number"].translate(str.maketrans({"‑": "-", "–": "-", "—": "-"}))
            name = name.replace(citation["doc_number"], "").strip(" —–:-")
            row = _lookup_doc(number, cite=PreambleCite(name, number, name or None, None))
        if not row or not row.get("doc_id"):
            unresolved.add(citation.get("title") or citation.get("doc_number") or "Nguồn chưa xác minh")
            continue
        item = documents.setdefault(row["doc_id"], {"row": row, "clauses": set()})
        item["clauses"].add(clause)
    for citation in parse_can_cu_citations(text):
        if not citation.doc_num:
            continue
        row = _lookup_doc(citation.doc_num, cite=citation)
        if row:
            documents.setdefault(row["doc_id"], {"row": row, "clauses": set()})["clauses"].add("Căn cứ hợp đồng")
        else:
            unresolved.add(citation.raw)
    from app.agents.labor_completeness import is_labor_contract
    from app.agents.labor_code_resolver import resolve_labor_code_document
    if is_labor_contract(None, f"{analysis.get('contract_type', '')} {text}"):
        row = resolve_labor_code_document(today)
        if row:
            documents.setdefault(row["doc_id"], {"row": row, "clauses": set()})["clauses"].add("Pháp luật lao động áp dụng")
    end = parse_vn_date(analysis.get("end_date"))
    since = parse_vn_date(analysis.get("execution_date") or analysis.get("start_date"))
    if end and end <= today:
        return {"alerts": [], "unresolved_sources": []}
    related = get_legal_docs().find_related_effective_after(list(documents), min(since or today, today)) if documents else []
    alerts = []
    for doc_id, item in documents.items():
        changes = upcoming_changes(item["row"], [r for r in related if r["base_doc_id"] == doc_id], today)
        if since:
            changes += past_changes(item["row"], [r for r in related if r["base_doc_id"] == doc_id], since, today)
        for change in changes:
            if end and change["ngay_thay_doi"] and change["ngay_thay_doi"] > end.isoformat():
                continue
            change = {**change, "clause_refs": sorted(item["clauses"])}
            alerts.append({**change, "doc_id": doc_id,
                           "message": _change_sentence(change),
                           "key": f"{doc_id}|{change['loai']}|{change['ngay_thay_doi']}|{change['van_ban_moi']}|{change['trong_vong']}"})
    from app.agents.legal_citations import format_path_location
    for provision in get_legal_chunks().find_expiring_provisions(paths) if paths else []:
        when = parse_vn_date(provision["eff_to"])
        if not when or (end and when > end) or (when - today).days > 365:
            continue
        meta = metadata[provision["evidence_path"]]
        document_end = parse_vn_date(meta.get("eff_to"))
        if document_end and document_end <= when:
            continue
        days = (when - today).days
        clause_refs = sorted({clause for clause, citation in citations if citation.get("evidence_path") == provision["evidence_path"]})
        location = format_path_location(provision["provision_path"]).get("location") or "Phần trích dẫn"
        change = {"doc_id": meta["doc_id"], "doc_num": meta.get("doc_number"), "title": meta.get("title"),
                  "ngay_thay_doi": when.isoformat(), "so_ngay": days,
                  "trong_vong": next(label for limit, label in _HORIZONS if days <= limit),
                  "loai": "phan_trich_da_het_hieu_luc" if days <= 0 else "het_hieu_luc",
                  "van_ban_moi": None, "van_ban_moi_title": None,
                  "source_url": meta.get("source_url"), "clause_refs": clause_refs,
                  "provision_path": provision["provision_path"], "provision_location": location}
        change["message"] = _change_sentence(change)
        change["key"] = f"{meta['doc_id']}|{provision['provision_path']}|{when}|{change['trong_vong']}|{days <= 0}"
        existing = next((item for item in alerts if item["key"] == change["key"]), None)
        if existing:
            existing["clause_refs"] = sorted(set(existing["clause_refs"]) | set(clause_refs))
            existing["message"] = _change_sentence(existing)
        else:
            alerts.append(change)
    alerts.sort(key=lambda item: item["so_ngay"])
    risk = upcoming_change_risk(alerts)
    return {"alerts": alerts, "unresolved_sources": sorted(unresolved), "risk": risk.model_dump(mode="json") if risk else None}
