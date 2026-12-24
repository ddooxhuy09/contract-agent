import logging
import sys
import asyncio
import inspect
import json
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from time import perf_counter
from traceback import extract_tb
from uuid import uuid4


def setup_logging() -> logging.Logger:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
    )
    return logging.getLogger("contractlens")


logger = setup_logging()

_diagnostic_context: ContextVar[dict] = ContextVar("diagnostic_context", default={})


def error_metadata(error: BaseException) -> dict:
    """Classify failures without logging exception text, request bodies or credentials."""
    status = getattr(error, "status_code", None) or getattr(getattr(error, "response", None), "status_code", None)
    types = {cls.__name__ for cls in type(error).__mro__}
    if isinstance(error, (asyncio.CancelledError, GeneratorExit)):
        code = "cancelled"
    elif any("Timeout" in name for name in types):
        code = "timeout"
    elif status == 429 or "RateLimitError" in types:
        code = "rate_limit"
    elif status in (401, 403):
        code = "provider_access_denied"
    elif status:
        code = "http_error"
    elif types & {"OperationalError", "InterfaceError", "ConnectionDoesNotExistError"}:
        code = "database_unavailable"
    elif types & {"ConnectError", "ConnectionError"}:
        code = "connection_error"
    else:
        code = "unexpected_error"
    return {"error_code": code, "error_type": type(error).__name__, "http_status": status}


def diagnostic_context_fields() -> dict:
    """Safe correlation fields for per-request usage; never includes document content."""
    context = _diagnostic_context.get()
    return {key: context[key] for key in ("stage", "parent_stage", "trace_id") if key in context}


def diagnostic_event(event: str, *, status: str = "ok", **fields) -> None:
    record = {**_diagnostic_context.get(), "event": event, "status": status, **fields}
    level = logging.ERROR if status == "failed" else logging.WARNING if status in {"rejected", "warning"} else logging.INFO
    logger.log(level, "DIAG %s", json.dumps(record, ensure_ascii=False, default=str))


@contextmanager
def diagnostic_stage(stage: str, **fields):
    """Correlate nested stages, including asyncio tasks and asyncio.to_thread calls."""
    context = _diagnostic_context.get()
    token = _diagnostic_context.set({"trace_id": context.get("trace_id") or str(uuid4()), **context, **fields,
                                     "parent_stage": context.get("stage"), "stage": stage})
    started = perf_counter()
    outcome = {}
    diagnostic_event("stage_start")
    try:
        yield outcome
    except BaseException as error:
        location = extract_tb(error.__traceback__)[-1]
        diagnostic_event("stage_end", status="cancelled" if isinstance(error, (asyncio.CancelledError, GeneratorExit)) else "failed",
                         elapsed_ms=round((perf_counter() - started) * 1000, 1),
                         error_file=location.filename.replace("\\", "/").rsplit("/", 1)[-1],
                         error_line=location.lineno, error_function=location.name, **error_metadata(error))
        raise
    else:
        diagnostic_event("stage_end", elapsed_ms=round((perf_counter() - started) * 1000, 1), **outcome)
    finally:
        _diagnostic_context.reset(token)


def diagnostic_step(stage: str):
    def decorate(function):
        if inspect.iscoroutinefunction(function):
            @wraps(function)
            async def async_step(*args, **kwargs):
                with diagnostic_stage(stage):
                    return await function(*args, **kwargs)
            return async_step

        @wraps(function)
        def sync_step(*args, **kwargs):
            with diagnostic_stage(stage):
                return function(*args, **kwargs)
        return sync_step
    return decorate
