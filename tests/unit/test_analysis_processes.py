import asyncio
import threading
from collections import Counter
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI

from app.agents import workflow as wf
from app.api.deps import get_container_dep, get_current_user_id
from app.api.routes import router
from app.application.use_cases.analysis_processes import AnalysisProcesses
from app.application.use_cases.contracts import AnalyzeContract
from app.domain.analysis_control import AnalysisCancelled, analysis_checkpoint
from app.domain.errors import ConflictError, NotFoundError
from app.schemas.contract import Clause, ContractAnalysis, RiskItem


def repository():
    old_analysis = {"clauses": [{"clause_number": "1"}], "coverage": {"chua_kiem": 0}}
    contract = SimpleNamespace(analysis=old_analysis, risks=[], full_text="Hợp đồng kiểm thử")
    saved = []
    return SimpleNamespace(
        get_owned=lambda cid, uid: contract if cid == "c" and uid == "owner" else None,
        save_analysis=lambda *args: saved.append(args),
        saved=saved, contract=contract,
    )


@pytest.mark.usefixtures("stub_deterministic_checks")
@pytest.mark.parametrize("action", ["continue", "cancel"])
@pytest.mark.parametrize("concurrency", [2, 4])
def test_parallel_analysis_pauses_at_boundaries_and_keeps_completed_work(monkeypatch, action, concurrency):
    monkeypatch.setattr(wf, "_MAX_CONCURRENT_CLAUSE_CHECKS", concurrency)

    async def scenario():
        processes, contracts = AnalysisProcesses(), repository()
        process_id = uuid4()
        clauses = [Clause(clause_number=str(i), title=f"Mục {i}", summary=f"Nội dung {i}") for i in range(1, 7)]
        analysis = ContractAnalysis(contract_id="c", clauses=clauses)
        extracted, judged = [], Counter()
        monkeypatch.setattr(wf, "parse_contract", lambda *args: extracted.append(1) or analysis)
        loop = asyncio.get_running_loop()
        started, blocked = asyncio.Queue(), asyncio.Queue()
        release = threading.Event()

        def judge(clause, provider, **kwargs):
            judged[clause.clause_number] += 1
            loop.call_soon_threadsafe(started.put_nowait, clause.clause_number)
            assert release.wait(5)
            return RiskItem(clause_ref=f"Điều {clause.clause_number}", issue="Rủi ro giả lập", severity="warning")

        paused = False

        async def checkpoint():
            if paused:
                blocked.put_nowait(True)
            await analysis_checkpoint()

        monkeypatch.setattr(wf, "evaluate_clause", judge)
        monkeypatch.setattr(wf, "analysis_checkpoint", checkpoint)
        pipeline = SimpleNamespace(run=lambda text, cid, provider: wf.run_analysis_workflow(text, cid, provider))
        use_case = AnalyzeContract(contracts, object(), pipeline)
        task = asyncio.create_task(processes.run(
            contracts, "c", "owner", process_id, lambda: use_case.execute("c", "owner", force=True),
        ))
        try:
            for _ in range(concurrency):
                await asyncio.wait_for(started.get(), 5)
            assert processes.execute(contracts, "c", "owner", process_id, "pause")["status"] == "paused"
            paused = True
            release.set()
            for _ in range(concurrency):
                await asyncio.wait_for(blocked.get(), 5)
            assert sum(judged.values()) == concurrency
            assert not task.done() and not contracts.saved
            processes.execute(contracts, "c", "owner", process_id, action)
            paused = False
            if action == "cancel":
                with pytest.raises(AnalysisCancelled):
                    await asyncio.wait_for(task, 5)
                assert not contracts.saved
                assert sum(judged.values()) == concurrency
            else:
                result = await asyncio.wait_for(task, 5)
                assert result["analysis"]["coverage"]["da_kiem"] == 6
                assert len(result["risks"]) == 6 and len(contracts.saved) == 1
                assert judged == Counter({str(i): 1 for i in range(1, 7)})
            assert extracted == [1]
            with pytest.raises(NotFoundError):
                processes.execute(contracts, "c", "owner", process_id, "pause")
        finally:
            release.set()
            if not task.done():
                processes.execute(contracts, "c", "owner", process_id, "cancel")
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())


@pytest.mark.parametrize("action", ["continue", "cancel"])
def test_pause_during_extraction_prevents_starting_the_next_stage(monkeypatch, action):
    async def scenario():
        processes, contracts = AnalysisProcesses(), repository()
        process_id, started, boundary = uuid4(), asyncio.Event(), asyncio.Event()
        release = threading.Event()
        loop = asyncio.get_running_loop()
        analysis = ContractAnalysis(contract_id="c", clauses=[Clause(clause_number="1", title="Mục", summary="Nội dung")])

        def parse(*args):
            loop.call_soon_threadsafe(started.set)
            assert release.wait(5)
            return analysis

        async def checkpoint():
            boundary.set()
            await analysis_checkpoint()

        async def operation():
            return await wf._extract_node({"contract_id": "c", "contract_text": "Nội dung", "provider": "standard"})

        monkeypatch.setattr(wf, "parse_contract", parse)
        monkeypatch.setattr(wf, "analysis_checkpoint", checkpoint)
        task = asyncio.create_task(processes.run(contracts, "c", "owner", process_id, operation))
        try:
            await asyncio.wait_for(started.wait(), 5)
            boundary.clear()
            processes.execute(contracts, "c", "owner", process_id, "pause")
            release.set()
            await asyncio.wait_for(boundary.wait(), 5)
            assert not task.done()
            processes.execute(contracts, "c", "owner", process_id, action)
            if action == "cancel":
                with pytest.raises(AnalysisCancelled):
                    await task
            else:
                assert (await task)["analysis"] is analysis
        finally:
            release.set()
            if not task.done():
                processes.execute(contracts, "c", "owner", process_id, "cancel")
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())


def test_controls_check_ownership_process_id_and_duplicate_runs():
    async def scenario():
        processes, contracts, process_id = AnalysisProcesses(), repository(), uuid4()
        started, finish = asyncio.Event(), asyncio.Event()

        async def operation():
            started.set()
            await finish.wait()

        task = asyncio.create_task(processes.run(contracts, "c", "owner", process_id, operation))
        await started.wait()
        for cid, uid, pid in [("c", "foreign", process_id), ("other", "owner", process_id), ("c", "owner", uuid4())]:
            with pytest.raises(NotFoundError):
                processes.execute(contracts, cid, uid, pid, "cancel")
        with pytest.raises(NotFoundError):
            await processes.run(contracts, "c", "foreign", uuid4(), operation)
        with pytest.raises(ConflictError):
            await processes.run(contracts, "c", "owner", uuid4(), operation)
        finish.set()
        await task
        # A new run is allowed after completion; an old control cannot affect it.
        finish.clear()
        started.clear()
        next_id = uuid4()
        task = asyncio.create_task(processes.run(contracts, "c", "owner", next_id, operation))
        await started.wait()
        with pytest.raises(NotFoundError):
            processes.execute(contracts, "c", "owner", process_id, "pause")
        finish.set()
        await task

    asyncio.run(scenario())


def test_cancel_just_before_save_keeps_the_previous_report():
    async def scenario():
        processes, contracts, process_id = AnalysisProcesses(), repository(), uuid4()
        old_analysis = contracts.contract.analysis.copy()

        async def pipeline(*args):
            processes.execute(contracts, "c", "owner", process_id, "cancel")
            return {"clauses": [{"clause_number": "2"}]}, []

        use_case = AnalyzeContract(contracts, object(), SimpleNamespace(run=pipeline))
        with pytest.raises(AnalysisCancelled):
            await processes.run(contracts, "c", "owner", process_id, lambda: use_case.execute("c", "owner", force=True))
        assert contracts.saved == []
        assert contracts.contract.analysis == old_analysis
        # The context must not leak to other requests after cancellation.
        await analysis_checkpoint()

    asyncio.run(scenario())


def test_disconnect_releases_a_paused_run():
    async def scenario():
        processes, contracts, pid = AnalysisProcesses(), repository(), uuid4()
        started, disconnected = asyncio.Event(), asyncio.Event()

        async def is_disconnected():
            return disconnected.is_set()

        async def operation():
            processes.execute(contracts, "c", "owner", pid, "pause")
            started.set()
            await analysis_checkpoint()

        task = asyncio.create_task(processes.run(contracts, "c", "owner", pid, operation, is_disconnected))
        await started.wait()
        disconnected.set()
        with pytest.raises(AnalysisCancelled):
            await asyncio.wait_for(task, 2)
        with pytest.raises(NotFoundError):
            processes.execute(contracts, "c", "owner", pid, "continue")

    asyncio.run(scenario())


def test_control_api_validation_and_cancelled_response():
    async def scenario():
        processes, contracts = AnalysisProcesses(), repository()
        started, finish = asyncio.Event(), asyncio.Event()

        async def pipeline(*args):
            started.set()
            await finish.wait()
            await analysis_checkpoint()

        container = SimpleNamespace(contracts=contracts, contract_chunks=object(),
                                    analyze_pipeline=SimpleNamespace(run=pipeline), analysis_processes=processes)
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_container_dep] = lambda: container
        app.dependency_overrides[get_current_user_id] = lambda: "owner"
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as client:
            pid = str(uuid4())
            request = asyncio.create_task(client.post("/api/v1/analyze", json={"contract_id": "c", "force": True, "process_id": pid}))
            await asyncio.wait_for(started.wait(), 5)
            body = {"contract_id": "c", "process_id": pid, "action": "pause"}
            response = await client.post("/api/v1/analyze/control", json=body)
            assert response.json()["status"] == "paused"
            assert (await client.post("/api/v1/analyze/control", json={**body, "action": "restart"})).status_code == 422
            assert (await client.post("/api/v1/analyze/control", json={**body, "process_id": "bad"})).status_code == 422
            app.dependency_overrides[get_current_user_id] = lambda: "foreign"
            assert (await client.post("/api/v1/analyze/control", json=body)).status_code == 404
            app.dependency_overrides[get_current_user_id] = lambda: "owner"
            response = await client.post("/api/v1/analyze/control", json={**body, "action": "cancel"})
            assert response.json()["status"] == "cancelling"
            finish.set()
            response = await asyncio.wait_for(request, 5)
            assert response.status_code == 409
            assert response.json()["code"] == "analysis_cancelled"
            assert not contracts.saved
            assert (await client.post("/api/v1/analyze/control", json=body)).status_code == 404

    asyncio.run(scenario())
