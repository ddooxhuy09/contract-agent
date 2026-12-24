import asyncio

from app.domain.analysis_control import AnalysisCancelled, AnalysisControl, analysis_control_scope
from app.domain.errors import ConflictError, NotFoundError
from app.domain.ports.repositories import ContractRepository


class AnalysisProcesses:
    """shortcut: active runs live in one API process; use shared jobs before adding workers."""

    def __init__(self):
        self._active = {}

    async def run(self, contracts: ContractRepository, contract_id, user_id, process_id, operation, is_disconnected=None):
        if contracts.get_owned(contract_id, user_id) is None:
            raise NotFoundError("Không tìm thấy hợp đồng.")
        if contract_id in self._active:
            raise ConflictError("Hợp đồng này đang được phân tích. Hãy kết thúc hoặc hủy lượt hiện tại.")
        control = AnalysisControl()
        self._active[contract_id] = (user_id, process_id, control)
        watcher = asyncio.create_task(self._watch_disconnect(control, is_disconnected)) if is_disconnected else None
        try:
            with analysis_control_scope(control):
                return await operation()
        except Exception:
            # LangGraph can wrap cooperative cancellation in a node error.
            if control.status == "cancelling":
                raise AnalysisCancelled() from None
            raise
        finally:
            control.change("cancel")
            del self._active[contract_id]
            if watcher is not None:
                watcher.cancel()
                await asyncio.gather(watcher, return_exceptions=True)

    @staticmethod
    async def _watch_disconnect(control, is_disconnected):
        while True:
            if await is_disconnected():
                control.change("cancel")
                return
            await asyncio.sleep(0.5)

    def execute(self, contracts: ContractRepository, contract_id, user_id, process_id, action):
        if contracts.get_owned(contract_id, user_id) is None:
            raise NotFoundError("Không tìm thấy hợp đồng.")
        active = self._active.get(contract_id)
        if active is None or active[:2] != (user_id, process_id):
            raise NotFoundError("Lượt phân tích đã kết thúc hoặc không còn trên máy chủ.")
        return {"process_id": process_id, "status": active[2].change(action)}
