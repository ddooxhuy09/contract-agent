import asyncio
import json

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from app.core.logging import diagnostic_stage
from app.core.usage import UsageCallback, track_usage


@pytest.fixture(autouse=True)
def no_real_http(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError("Real HTTP is forbidden in usage tests")
    async def deny_async(*args, **kwargs):
        raise AssertionError("Real HTTP is forbidden in usage tests")
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", deny)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", deny_async)


def result(*, usage=True):
    message = AIMessage(content="private answer", response_metadata={
        "model_name": "fixture-model", "token_usage": {"prompt_tokens": 100, "completion_tokens": 20,
        "prompt_tokens_details": {"cached_tokens": 40}, "completion_tokens_details": {"reasoning_tokens": 7}} if usage else {},
        "ignored_secret": "DO_NOT_LOG"},
        usage_metadata={"input_tokens": 100, "output_tokens": 20, "total_tokens": 120} if usage else None)
    return LLMResult(generations=[[ChatGeneration(message=message)]])


def test_per_step_receipts_keep_summary_compatible_and_do_not_log_content():
    events = []
    with track_usage(on_request=events.append) as usage:
        for stage in ("qa.plan", "qa.generate", "qa.checker"):
            with diagnostic_stage(stage, secret="DO_NOT_LOG"):
                UsageCallback().on_llm_end(result())
    assert [row["stage"] for row in events] == ["qa.plan", "qa.generate", "qa.checker"]
    assert events[0]["cached_input_tokens"] == 40
    assert events[0]["reasoning_tokens"] == 7
    assert usage.summary()["output_tokens"] == 60
    assert set(usage.summary()) == {"requests", "failed_requests", "input_tokens", "output_tokens", "total_tokens", "by_model"}
    assert "DO_NOT_LOG" not in json.dumps(events) and "private answer" not in json.dumps(events)


def test_missing_usage_and_http_402_are_unknown_not_a_free_request():
    events = []
    with track_usage(on_request=events.append):
        callback = UsageCallback("fixture-model")
        callback.on_llm_end(result(usage=False))
        response = httpx.Response(402, request=httpx.Request("POST", "https://example.test"))
        callback.on_llm_error(httpx.HTTPStatusError("DO_NOT_LOG", request=response.request, response=response))
    assert all(not event["usage_reported"] for event in events)
    assert events[1]["http_status"] == 402 and events[1]["failed"] is True
    assert "DO_NOT_LOG" not in json.dumps(events)
    assert all(row["input_tokens"] is None for row in events)


def test_adapter_default_zero_counts_are_not_a_provider_receipt():
    message = AIMessage(content="fixture", usage_metadata={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
                        response_metadata={"token_usage": {"unknown_field": 1}})
    events = []
    with track_usage(on_request=events.append):
        UsageCallback().on_llm_end(LLMResult(generations=[[ChatGeneration(message=message)]]))
    assert events[0]["usage_reported"] is False and events[0]["input_tokens"] is None


def test_sync_planner_adapter_emits_usage_with_mock_http(monkeypatch):
    from app.agents import llm_client
    body = {"model": "fixture-model", "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}}
    original = httpx.Client
    monkeypatch.setattr(llm_client.httpx, "Client", lambda **kwargs: original(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=body))))
    events = []
    model = llm_client.VilaoChatModel(model="fixture-model", api_key="fixture-key", callbacks=[UsageCallback("fixture-model")])
    with track_usage(on_request=events.append), diagnostic_stage("qa.plan"):
        model.invoke([HumanMessage(content="fixture")])
    assert len(events) == 1 and events[0]["stage"] == "qa.plan"
    assert events[0]["input_tokens"] == 100 and events[0]["output_tokens"] == 20


@pytest.mark.parametrize("stream", [False, True])
def test_real_vilao_adapter_reports_one_receipt_with_mock_http(monkeypatch, stream):
    from app.agents import llm_client
    body = {"model": "fixture-model", "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120,
                      "prompt_cache_hit_tokens": 40, "completion_tokens_details": {"reasoning_tokens": 7}}}

    def respond(request):
        payload = json.loads(request.content)
        if payload["stream"]:
            frames = [
                {"model": "fixture-model", "choices": [{"delta": {"content": "{}"}, "finish_reason": "stop"}]},
                {"choices": [], "usage": body["usage"]},
            ]
            return httpx.Response(200, text="".join("data: " + json.dumps(frame) + "\n\n" for frame in frames) + "data: [DONE]\n\n")
        return httpx.Response(200, json=body)

    original = httpx.AsyncClient
    monkeypatch.setattr(llm_client.httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(respond)))
    events = []
    model = llm_client.VilaoChatModel(model="fixture-model", api_key="fixture-key", callbacks=[UsageCallback("fixture-model")])

    async def invoke():
        with track_usage(on_request=events.append), diagnostic_stage("qa.checker"):
            await model.bind(**({"stream": True} if stream else {})).ainvoke([HumanMessage(content="fixture")])

    asyncio.run(invoke())
    assert len(events) == 1 and events[0]["usage_reported"] is True
    assert (events[0]["input_tokens"], events[0]["output_tokens"], events[0]["cached_input_tokens"]) == (100, 20, 40)


def test_http_402_in_real_callback_path_prevents_the_next_http_request(tmp_path, monkeypatch):
    from app.agents import llm_client
    from evaluation.qa_failed_budget import MODEL, PRICE, BudgetStop, UsageLedger
    calls = []

    def respond(request):
        calls.append(request)
        return httpx.Response(402, json={"error": {"message": "fixture balance"}})

    original_client = httpx.AsyncClient
    monkeypatch.setattr(llm_client.httpx, "AsyncClient", lambda **kwargs: original_client(transport=httpx.MockTransport(respond)))
    ledger = UsageLedger(tmp_path, PRICE, 5000, 10)
    original_payload = llm_client.VilaoChatModel._payload

    def gate(model, messages, stop, **kwargs):
        value = original_payload(model, messages, stop, **kwargs)
        ledger.before_request(value, "qa.checker")
        return value

    monkeypatch.setattr(llm_client.VilaoChatModel, "_payload", gate)
    model = llm_client.VilaoChatModel(model=MODEL, api_key="fixture-key", callbacks=[UsageCallback(MODEL)])

    async def invoke():
        with track_usage(on_request=ledger.record):
            with pytest.raises(httpx.HTTPStatusError):
                await model.ainvoke([HumanMessage(content="fixture")])
            with pytest.raises(BudgetStop):
                await model.ainvoke([HumanMessage(content="fixture")])

    asyncio.run(invoke())
    assert len(calls) == 1 and ledger.stopped
