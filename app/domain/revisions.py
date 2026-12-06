"""Request-local revision identity; copied safely into asynchronous tasks and worker threads."""

from contextlib import contextmanager
from contextvars import ContextVar
from uuid import NAMESPACE_URL, uuid5
import json

_revision = ContextVar("contract_revision", default=None)


@contextmanager
def revision_scope(contract_id: str, version_id: str | None):
    token = _revision.set((contract_id, version_id))
    try:
        yield
    finally:
        _revision.reset(token)


def selected_revision(contract_id: str) -> str | None:
    value = _revision.get()
    return value[1] if value and value[0] == contract_id else None


def identify_report(analysis: dict, risks: list, version_id: str, report_id: str):
    analysis["version_id"], analysis["report_id"] = version_id, report_id
    for group in [risks, analysis.get("required_content") or []]:
        for item in group:
            if not item.get("item_id"):
                value = json.dumps(item, sort_keys=True, ensure_ascii=False)
                item["item_id"] = str(uuid5(NAMESPACE_URL, report_id + value))
    return analysis, risks
