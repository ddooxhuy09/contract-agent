from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import app.agents.legal_alerts as alerts

TODAY = date(2026, 12, 5)
LAW = {"doc_id": "A", "doc_number": "1/2020/TEST", "title": "Luật A", "status_flag": 1,
       "eff_from": "2020-01-01", "eff_to": "2026-12-20", "source_url": "https://example.org/law"}


@pytest.fixture
def sources(monkeypatch):
    chunks = SimpleNamespace(get_meta_by_paths=Mock(return_value={"A.D7": {**LAW, "path": "A.D7"}}),
                             find_expiring_provisions=Mock(return_value=[]))
    docs = SimpleNamespace(find_related_effective_after=Mock(return_value=[]))
    monkeypatch.setattr(alerts, "get_legal_chunks", lambda: chunks)
    monkeypatch.setattr(alerts, "get_legal_docs", lambda: docs)
    monkeypatch.setattr(alerts, "parse_can_cu_citations", lambda text: [])
    return chunks, docs


def citation(path="A.D7"):
    return {"title": "Điều 7 — Luật A", "doc_number": "1/2020/TEST", "evidence_path": path}


def test_every_top_level_and_finding_citation_is_monitored_without_preamble(sources):
    result = alerts.scan_legal_alerts({"end_date": "31/12/2027"}, [
        {"clause_ref": "Điều 2", "legal_citations": [citation()]},
        {"clause_ref": "Điều 4", "findings": [{"legal_citations": [citation()]}]},
    ], "", TODAY)
    assert len(result["alerts"]) == 1
    notice = result["alerts"][0]
    assert notice["clause_refs"] == ["Điều 2", "Điều 4"]
    assert notice["so_ngay"] == 15 and notice["source_url"] == LAW["source_url"]
    assert "Điều 4" in notice["message"]


def test_document_number_collision_uses_grounded_path_identity(sources, monkeypatch):
    lookup = Mock(side_effect=AssertionError("must use grounded identity"))
    monkeypatch.setattr(alerts, "_lookup_doc", lookup)
    result = alerts.scan_legal_alerts({}, [{"clause_ref": "Điều 2", "legal_citations": [citation()]}], "", TODAY)
    assert result["alerts"][0]["doc_id"] == "A"
    lookup.assert_not_called()


def test_unresolved_document_is_not_silently_treated_as_checked(sources, monkeypatch):
    monkeypatch.setattr(alerts, "_lookup_doc", lambda *args, **kwargs: None)
    result = alerts.scan_legal_alerts({}, [{"legal_citations": [{"title": "Nguồn chưa rõ", "doc_number": "UNKNOWN"}]}], "", TODAY)
    assert not result["alerts"] and result["unresolved_sources"] == ["Nguồn chưa rõ"]


def test_old_citation_without_path_preserves_instrument_type_not_article_prefix(sources, monkeypatch):
    lookup = Mock(return_value={**LAW, "doc_num": LAW["doc_number"]})
    monkeypatch.setattr(alerts, "_lookup_doc", lookup)
    result = alerts.scan_legal_alerts({}, [{"clause_ref": "Điều 2", "legal_citations": [
        {"title": "Điều 3 Thông tư 10/2020/TT‑BLĐTBXH", "doc_number": "10/2020/TT‑BLĐTBXH"}
    ]}], "", TODAY)
    assert result["alerts"]
    assert lookup.call_args.args == ("10/2020/TT-BLĐTBXH",)
    assert lookup.call_args.kwargs["cite"].raw == "Thông tư"


def test_partial_provision_expiry_while_document_remains_effective_merges_affected_clauses(sources):
    chunks, _ = sources
    chunks.get_meta_by_paths.return_value = {path: {**LAW, "eff_to": None} for path in ("A.D7.K1", "A.D7.K2")}
    chunks.find_expiring_provisions.return_value = [
        {"evidence_path": path, "provision_path": "A.D7", "eff_to": "2026-12-20"} for path in ("A.D7.K1", "A.D7.K2")]
    result = alerts.scan_legal_alerts({}, [
        {"clause_ref": "Điều 2", "legal_citations": [citation("A.D7.K1")]},
        {"clause_ref": "Điều 4", "legal_citations": [citation("A.D7.K2")]},
    ], "", TODAY)
    assert len(result["alerts"]) == 1
    notice = result["alerts"][0]
    assert notice["provision_location"] == "Điều 7"
    assert notice["clause_refs"] == ["Điều 2", "Điều 4"]


def test_expired_provision_has_explicit_partial_wording(sources):
    chunks, _ = sources
    chunks.get_meta_by_paths.return_value = {"A.D7": {**LAW, "eff_to": None}}
    chunks.find_expiring_provisions.return_value = [{"evidence_path": "A.D7", "provision_path": "A.D7", "eff_to": "2026-12-01"}]
    result = alerts.scan_legal_alerts({}, [{"legal_citations": [citation()]}], "", TODAY)
    assert "Phần trích dẫn đã hết hiệu lực" in result["alerts"][0]["message"]


def test_no_duplicate_provision_notice_when_whole_document_expires_first(sources):
    chunks, _ = sources
    chunks.find_expiring_provisions.return_value = [{"evidence_path": "A.D7", "provision_path": "A.D7", "eff_to": "2026-12-20"}]
    result = alerts.scan_legal_alerts({}, [{"legal_citations": [citation()]}], "", TODAY)
    assert len(result["alerts"]) == 1 and "provision_path" not in result["alerts"][0]


def test_changes_after_contract_end_or_for_finished_contract_are_excluded(sources):
    risks = [{"legal_citations": [citation()]}]
    assert not alerts.scan_legal_alerts({"end_date": "10/12/2026"}, risks, "", TODAY)["alerts"]
    assert not alerts.scan_legal_alerts({"end_date": "01/12/2026"}, risks, "", TODAY)["alerts"]


def test_read_identity_is_stable_within_bucket_but_changes_at_30_days(sources):
    risks = [{"legal_citations": [citation()]}]
    first = alerts.scan_legal_alerts({}, risks, "", date(2026, 11, 1))["alerts"][0]
    same_bucket = alerts.scan_legal_alerts({}, risks, "", date(2026, 11, 2))["alerts"][0]
    next_bucket = alerts.scan_legal_alerts({}, risks, "", TODAY)["alerts"][0]
    assert first["key"] == same_bucket["key"] and next_bucket["key"] != first["key"]


def test_final_analysis_checks_sources_after_clause_judging(monkeypatch):
    from app.agents.workflow import _finalize
    from app.schemas.contract import ContractAnalysis, RiskItem, LegalCitation
    from app.agents.effectivity import upcoming_changes
    from unittest.mock import Mock
    changes = upcoming_changes({**LAW, "doc_num": LAW["doc_number"]}, [], TODAY)
    changes[0]["clause_refs"] = ["Điều 2"]
    scanner = Mock(return_value={"alerts": changes, "unresolved_sources": []})
    monkeypatch.setattr(alerts, "scan_legal_alerts", scanner)
    risk = RiskItem(clause_ref="Điều 2", issue="x", severity="warning", confidence=0.8,
                    legal_citations=[LegalCitation(title="Luật A", doc_number=LAW["doc_number"], evidence_path="A.D7")])
    analysis, risks = _finalize(ContractAnalysis(contract_id="c", contract_type="Hợp đồng dịch vụ"), [], [risk], "", [])
    assert scanner.call_args.args[1][0]["legal_citations"][0]["evidence_path"] == "A.D7"
    assert analysis.legal_alerts == changes
    assert any(item.clause_ref == "Văn bản pháp luật áp dụng" for item in risks)
