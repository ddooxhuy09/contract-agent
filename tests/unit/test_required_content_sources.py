"""Checklist sources belong to each item, including completed and N/A items."""

import asyncio
from copy import deepcopy
from types import SimpleNamespace

import pytest

from app.agents import labor_completeness as completeness
from app.application.use_cases.collaboration import ContractCollaboration
from app.application.use_cases.contracts import AnalyzeContract, ResumeAnalysisReview
from app.domain.errors import NotFoundError
from app.infrastructure.agents.pipelines import LangGraphAnalyzePipeline


@pytest.fixture
def sources(monkeypatch):
    dates, points = [], []

    def resolve(as_of):
        dates.append(as_of)
        return {"doc_id": "law", "doc_num": "45/2019/QH14", "title": "Bộ luật Lao động", "status_flag": 1,
                "eff_from": "2021-01-01", "source_url": "https://vbpl.vn/law"}

    def provision(doc_id, article, clause, point):
        assert (doc_id, article, clause) == ("law", 21, 1)
        points.append(point)
        return {"quote": f"{point}) Nội dung điểm {point}.", "path": f"law.D21.K1.{point}"}

    monkeypatch.setattr(completeness, "resolve_rules_code_document", resolve)
    monkeypatch.setattr("app.agents.labor_code_resolver.fetch_provision", provision)
    return dates, points


def saved_analysis():
    return {"report_id": "old-report", "version_id": "old-version", "clauses": [{"clause_number": "1"}],
            "coverage": {"chua_kiem": 0}, "legal_as_of": {"ngay_doi_chieu": "2026-07-15"},
            "required_content": [
                {"item_id": "employer", "key": "employer_identity", "trang_thai": "co", "da_co": ["Tên, địa chỉ"]},
                {"item_id": "term", "key": "term", "trang_thai": "co"},
                {"item_id": "ppe", "key": "ppe", "trang_thai": "khong_ap_dung", "ghi_chu": "Công việc văn phòng"},
            ]}


def test_every_status_gets_its_own_source_without_changing_assessment_or_snapshot(sources):
    original = saved_analysis()
    before = deepcopy(original)
    result = completeness.enrich_required_content(original)
    assert original == before
    assert sources == (["2026-07-15"], ["a", "d", "h"])
    assert result["report_id"] == original["report_id"]
    for item, previous, point in zip(result["required_content"], original["required_content"], ["a", "d", "h"]):
        cite = item["legal_citations"][0]
        assert cite["evidence_path"] == f"law.D21.K1.{point}"
        assert ":~:text=" in cite["deep_link"]
        assert {key: value for key, value in item.items() if key != "legal_citations"} == previous


def test_verified_item_sources_are_preserved_without_queries(sources):
    result = completeness.enrich_required_content(saved_analysis())
    sources[0].clear()
    sources[1].clear()
    assert completeness.enrich_required_content(result) is result
    assert sources == ([], [])


def test_shared_points_are_loaded_once_and_missing_corpus_does_not_invent_quotes(sources, monkeypatch):
    original = {"required_content": [{"key": "employee_identity", "trang_thai": "thieu"}, {"key": "employee_residence", "trang_thai": "can_xac_minh"}]}
    result = completeness.enrich_required_content(original)
    assert sources[1] == ["b"]
    assert all(item["legal_citations"][0]["point"] == "Điểm b" for item in result["required_content"])
    monkeypatch.setattr(completeness, "resolve_rules_code_document", lambda date: None)
    assert completeness.enrich_required_content(original) is original


def test_cached_report_is_hydrated_without_analysis_or_database_writes(sources):
    original = saved_analysis()
    contract = SimpleNamespace(analysis=original, risks=[])
    contracts = SimpleNamespace(get_owned=lambda *_: contract)
    result = asyncio.run(AnalyzeContract(contracts, None, LangGraphAnalyzePipeline()).execute("contract", "owner"))
    assert len(result["analysis"]["required_content"][0]["legal_citations"]) == 1
    assert "legal_citations" not in original["required_content"][0]


def test_archived_report_gets_sources_without_rewriting_its_snapshot(sources):
    snapshot = {"report_id": "old-report", "version_id": "old-version", "analysis": saved_analysis(), "risks": []}
    service = ContractCollaboration(SimpleNamespace(get_owned=lambda *_: object()),
                                    SimpleNamespace(report=lambda *_: snapshot), None, LangGraphAnalyzePipeline(), None)
    result = service.report("contract", "owner", "old-report")
    assert result["analysis"]["required_content"][2]["legal_citations"][0]["point"] == "Điểm h"
    assert "legal_citations" not in snapshot["analysis"]["required_content"][2]
    assert result["report_id"] == "old-report"


def test_ownership_is_checked_before_loading_legal_sources(sources):
    contracts = SimpleNamespace(get_owned=lambda *_: None)
    with pytest.raises(NotFoundError):
        asyncio.run(AnalyzeContract(contracts, None, LangGraphAnalyzePipeline()).execute("contract", "stranger"))
    with pytest.raises(NotFoundError):
        ContractCollaboration(contracts, None, None, LangGraphAnalyzePipeline(), None).report("contract", "stranger", "r")
    assert sources == ([], [])


def test_new_analysis_and_approved_review_persist_item_sources(sources):
    original = saved_analysis()
    written = []

    async def run(*args):
        return deepcopy(original), []

    async def resume(*args):
        return {"analysis": deepcopy(original), "risks": []}

    pipeline = SimpleNamespace(run=run, resume_review=resume, enrich_required_content=LangGraphAnalyzePipeline().enrich_required_content)
    contracts = SimpleNamespace(get_owned=lambda *_: SimpleNamespace(analysis=None, full_text="Hợp đồng"),
                                save_analysis=lambda cid, analysis, risks: written.append(analysis))
    asyncio.run(AnalyzeContract(contracts, None, pipeline).execute("contract", "owner", force=True))
    asyncio.run(ResumeAnalysisReview(contracts, pipeline).execute("contract", "review", "owner", True))
    assert len(written) == 2
    assert all(analysis["required_content"][0]["legal_citations"] for analysis in written)
