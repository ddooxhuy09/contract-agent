export function createAnalysisProcess(analyze, control, onChange) {
  let active = null;
  const publish = () => onChange(active ? { ...active } : null);
  return {
    get pending() { return active !== null; },
    async run(contractId, provider, force = false) {
      if (active) throw new Error("Một hợp đồng đang được phân tích. Hãy kết thúc hoặc hủy lượt hiện tại.");
      const request = { id: crypto.randomUUID(), contractId, status: "running", action: null, error: null };
      active = request;
      publish();
      try {
        return await analyze(contractId, provider, force, request.id);
      } catch (error) {
        if (error.code === "analysis_cancelled") return null;
        throw error;
      } finally {
        if (active === request) {
          active = null;
          publish();
        }
      }
    },
    async change(action) {
      const request = active;
      if (!request || request.action || request.status === "cancelling") return;
      request.action = action;
      request.error = null;
      publish();
      try {
        const result = await control(request.contractId, request.id, action);
        if (active === request) request.status = result.status;
      } catch (error) {
        if (active === request) request.error = error.message || "Chưa điều khiển được phân tích. Vui lòng thử lại.";
      } finally {
        if (active === request) {
          request.action = null;
          publish();
        }
      }
    },
  };
}
