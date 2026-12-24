"""LLM usage per analysis run: request and token counts.

``track_usage()`` opens a collector in a context variable; ``UsageCallback`` (attached to every
chat model in ``agents/llm_client``) adds one entry per API call, successful or failed, so a
retry counts as the request it really was. The context variable follows ``asyncio.to_thread``
and LangGraph tasks, which is how calls made deep inside the workflow reach the collector.
"""

from __future__ import annotations

import threading
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from app.core.logging import diagnostic_context_fields, error_metadata

_TOKEN_KEYS = ("input_tokens", "output_tokens", "total_tokens")


class UsageCollector:
    def __init__(self, on_request: Callable[[dict], None] | None = None) -> None:
        self._lock = threading.Lock()
        self._on_request = on_request
        self._sequence = 0
        self._by_model: dict[str, dict[str, int]] = defaultdict(
            lambda: {"requests": 0, "failed_requests": 0, **dict.fromkeys(_TOKEN_KEYS, 0)}
        )

    def record(self, model: str, tokens: dict[str, int] | None = None, failed: bool = False,
               *, details: dict | None = None) -> None:
        with self._lock:
            entry = self._by_model[model or "unknown"]
            entry["requests"] += 1
            if failed:
                entry["failed_requests"] += 1
            for key in _TOKEN_KEYS:
                entry[key] += int((tokens or {}).get(key) or 0)
            if self._on_request is not None:
                self._sequence += 1
                self._on_request({"sequence": self._sequence, "model": model or "unknown",
                                  "failed": failed, **(tokens or {}), **(details or {}),
                                  **diagnostic_context_fields()})

    def summary(self) -> dict[str, Any]:
        with self._lock:
            by_model = {name: dict(entry) for name, entry in self._by_model.items()}
        total = {"requests": 0, "failed_requests": 0, **dict.fromkeys(_TOKEN_KEYS, 0)}
        for entry in by_model.values():
            for key in total:
                total[key] += entry[key]
        return {**total, "by_model": by_model}


_current: ContextVar[UsageCollector | None] = ContextVar("llm_usage", default=None)


@contextmanager
def track_usage(*, on_request: Callable[[dict], None] | None = None) -> Iterator[UsageCollector]:
    collector = UsageCollector(on_request)
    token = _current.set(collector)
    try:
        yield collector
    finally:
        _current.reset(token)


def _tokens_from(response: Any) -> tuple[str, dict[str, int]]:
    """(model name, token counts) from the first generation of a LangChain result."""
    try:
        message = response.generations[0][0].message
    except (AttributeError, IndexError):
        return "", {}
    meta = getattr(message, "usage_metadata", None) or {}
    meta = meta if isinstance(meta, dict) else {}
    tokens = {key: value if isinstance(value := meta.get(key), int)
              and not isinstance(value, bool) and value >= 0 else 0 for key in _TOKEN_KEYS}
    if not tokens["total_tokens"]:
        tokens["total_tokens"] = tokens["input_tokens"] + tokens["output_tokens"]
    model = (getattr(message, "response_metadata", None) or {}).get("model_name", "")
    return model, tokens


def _request_details(response: Any) -> dict:
    try:
        message = response.generations[0][0].message
    except (AttributeError, IndexError):
        return {"usage_reported": False, **dict.fromkeys(_TOKEN_KEYS)}
    meta = getattr(message, "usage_metadata", None) or {}
    meta = meta if isinstance(meta, dict) else {}
    response_meta = getattr(message, "response_metadata", None) or {}
    raw = response_meta.get("token_usage") or {}
    raw = raw if isinstance(raw, dict) else {}
    inputs = raw.get("prompt_tokens_details") or {}
    outputs = raw.get("completion_tokens_details") or {}
    normalized = meta.get("input_token_details") or {}
    def count(value):
        return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None
    cached = count(raw.get("prompt_cache_hit_tokens"))
    if cached is None:
        cached = count(inputs.get("cached_tokens")) if isinstance(inputs, dict) else None
    if cached is None:
        cached = count(normalized.get("cache_read")) if isinstance(normalized, dict) else None
    reported = all(count(meta.get(key)) is not None for key in ("input_tokens", "output_tokens"))
    if "token_usage" in response_meta:
        # Some adapters fill absent counts with zero; that is not a usage receipt.
        reported = reported and all(count(raw.get(key)) is not None for key in ("prompt_tokens", "completion_tokens"))
    return {
        **({} if reported else dict.fromkeys(_TOKEN_KEYS)),
        "usage_reported": reported,
        "cached_input_tokens": cached,
        "reasoning_tokens": count(outputs.get("reasoning_tokens")) if isinstance(outputs, dict) else None,
    }


class UsageCallback(BaseCallbackHandler):
    """Feeds the active ``UsageCollector``; a no-op outside ``track_usage()``."""

    # Cheap and thread-safe: run in the calling thread so the context variable is the caller's.
    run_inline = True
    raise_error = False

    def __init__(self, default_model: str = "") -> None:
        self._default_model = default_model

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        collector = _current.get()
        if collector is not None:
            model, tokens = _tokens_from(response)
            collector.record(model or self._default_model, tokens,
                             details={**_request_details(response), "request_id": str(kwargs.get("run_id") or "")})

    def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
        collector = _current.get()
        if collector is not None:
            collector.record(self._default_model, failed=True,
                             details={"usage_reported": False, **dict.fromkeys(_TOKEN_KEYS), **error_metadata(error),
                                      "request_id": str(kwargs.get("run_id") or "")})
