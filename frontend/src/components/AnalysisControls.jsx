export default function AnalysisControls({ process, onAction }) {
  if (!process) return null;
  const paused = process.status === "paused";
  const cancelling = process.status === "cancelling";
  const disabled = Boolean(process.action) || cancelling;
  return (
    <section aria-label="Điều khiển phân tích hợp đồng" className="fixed z-50 bottom-4 left-4 right-4 sm:left-auto sm:w-96 rounded-xl border border-rule bg-paper-raised shadow-lg p-4">
      <p role="status" className="text-ui font-semibold text-ink">
        {cancelling ? "Đang hủy phân tích…" : paused ? "Đã yêu cầu tạm dừng" : "Đang phân tích hợp đồng"}
      </p>
      <p className="text-meta text-ink-muted mt-1">
        {cancelling ? "Bước đang chạy sẽ kết thúc. Báo cáo dở dang sẽ không được lưu." : paused
          ? "Dừng sau bước đang chạy. Giữ trang mở để tiếp tục từ phần đã phân tích."
          : "Bạn có thể tạm dừng hoặc hủy lượt phân tích này."}
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" className="workspace-action" disabled={disabled} onClick={() => onAction(paused ? "continue" : "pause")}>
          <span className="material-symbols-outlined" aria-hidden="true">{paused ? "play_arrow" : "pause"}</span>
          {process.action === "pause" ? "Đang tạm dừng…" : process.action === "continue" ? "Đang tiếp tục…" : paused ? "Tiếp tục" : "Tạm dừng"}
        </button>
        <button type="button" className="workspace-action is-ghost text-stamp" disabled={disabled} onClick={() => onAction("cancel")}>
          <span className="material-symbols-outlined" aria-hidden="true">stop_circle</span>
          {process.action === "cancel" || cancelling ? "Đang hủy…" : "Hủy phân tích"}
        </button>
      </div>
      {process.error && <p role="alert" className="text-ui text-stamp mt-2">{process.error}</p>}
    </section>
  );
}
