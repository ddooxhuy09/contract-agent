import asyncio
from contextlib import contextmanager
from contextvars import ContextVar


class AnalysisCancelled(asyncio.CancelledError):
    """Cooperative cancellation, never treated as a failed clause or retried."""


class AnalysisControl:
    def __init__(self):
        self.status = "running"
        self._ready = asyncio.Event()
        self._ready.set()

    def change(self, action: str) -> str:
        if self.status == "cancelling":
            return self.status
        if action == "pause":
            self.status = "paused"
            self._ready.clear()
        elif action == "continue":
            self.status = "running"
            self._ready.set()
        elif action == "cancel":
            self.status = "cancelling"
            self._ready.set()
        else:
            raise ValueError("Unknown analysis action")
        return self.status

    async def checkpoint(self):
        while self.status == "paused":
            await self._ready.wait()
        if self.status == "cancelling":
            raise AnalysisCancelled()


_current: ContextVar[AnalysisControl | None] = ContextVar("analysis_control", default=None)


@contextmanager
def analysis_control_scope(control: AnalysisControl):
    token = _current.set(control)
    try:
        yield
    finally:
        _current.reset(token)


async def analysis_checkpoint():
    control = _current.get()
    if control is not None:
        await control.checkpoint()
