import { contractName, formatDate } from "../lib/presentation";
import { useState } from "react";
import { deleteContract } from "../api";
import DeleteConfirmation from "./DeleteConfirmation";
import ContractEmptyState from "./ContractEmptyState";

const STATUS_STYLES = {
  analyzed: { label: "Đã phân tích", icon: "check_circle", className: "bg-ok-soft text-ok" },
  parsed: { label: "Chờ phân tích", icon: "schedule", className: "bg-caution-soft text-caution" },
  uploaded: { label: "Lỗi xử lý", icon: "error", className: "bg-stamp-soft text-stamp" },
};

function ContractRow({ contract, onOpen, onDelete, disabled }) {
  const style = STATUS_STYLES[contract.status] || STATUS_STYLES.uploaded;
  return (
    <div className="flex min-w-0 items-center">
    <button
      disabled={disabled}
      type="button"
      onClick={() => onOpen(contract)}
      className="group min-w-0 flex-1 text-left grid grid-cols-[auto_minmax(0,1fr)] sm:grid-cols-[auto_minmax(0,1fr)_auto] xl:grid-cols-[auto_minmax(0,1fr)_11rem_9rem_1.5rem] items-center gap-x-3 gap-y-1.5 md:gap-x-4 px-4 sm:px-5 py-3.5 hover:bg-quiet-soft/50 transition-colors disabled:opacity-50 disabled:cursor-wait"
    >
      <span className="w-10 h-10 rounded-xl bg-quiet-soft text-quiet flex items-center justify-center shrink-0">
        <span className="material-symbols-outlined" aria-hidden="true">description</span>
      </span>
      <div className="min-w-0">
        <p className="text-[0.9375rem] font-semibold text-ink truncate" title={contractName(contract.filename)}>{contractName(contract.filename)}</p>
        <p className="text-[0.8125rem] text-ink-faint mt-0.5 xl:hidden">{formatDate(contract.created_at, true)}</p>
      </div>
      <span className="hidden xl:block text-[0.8125rem] text-ink-muted tabular-nums">
        {formatDate(contract.created_at, true)}
      </span>
      <span
        className={`col-start-2 sm:col-start-auto justify-self-start sm:justify-self-end inline-flex items-center gap-1 whitespace-nowrap text-[0.75rem] font-semibold px-2.5 py-1 rounded-full ${style.className}`}
      >
        <span aria-hidden="true" className="material-symbols-outlined !text-[0.9375rem]" style={{ fontVariationSettings: "'FILL' 1" }}>
          {style.icon}
        </span>
        <span>{style.label}</span>
      </span>
      <span aria-hidden="true" className="material-symbols-outlined text-ink-faint group-hover:text-quiet hidden xl:block">
        chevron_right
      </span>
    </button>
    <button type="button" disabled={disabled} onClick={() => onDelete(contract)} aria-label={`Xóa hợp đồng ${contractName(contract.filename)}`} className="workspace-action is-ghost is-icon mr-2 text-stamp"><span className="material-symbols-outlined" aria-hidden="true">delete</span></button>
    </div>
  );
}

export default function ContractListScreen({
  contracts,
  loading,
  loadError,
  onRetry,
  onUpload,
  statusText,
  error,
  onOpenContract,
  mainClassName,
  onDeleted,
}) {
  const [deleting, setDeleting] = useState(null), [notice, setNotice] = useState("");
  return (
    <main className={mainClassName}>
      {deleting && <DeleteConfirmation title="Xóa hợp đồng" name={contractName(deleting.filename)} warning="Bản tải lên, các phiên bản, báo cáo và thảo luận liên quan sẽ không còn truy cập được." onClose={() => setDeleting(null)} onConfirm={async () => { await deleteContract(deleting.contract_id); onDeleted(deleting.contract_id); setNotice("Đã xóa hợp đồng."); }} />}
      <div className="page-pad max-w-content mx-auto w-full animate-fade-in">
        <div className="workspace-heading mb-4 flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="workspace-eyebrow">KHÔNG GIAN LÀM VIỆC</p>
            <h1 className="page-title">Hợp đồng của bạn</h1>
            <p className="ui-text text-ink-muted mt-1">
              Chọn một hợp đồng để xem kết quả đã phân tích.
              {contracts.length > 0 && <span className="text-ink-faint"> · {contracts.length} hợp đồng</span>}
            </p>
          </div>
          <button
            type="button"
            title="Tải hợp đồng mới" onClick={onUpload}
            className="shrink-0 inline-flex items-center gap-2 px-4 py-2.5 bg-quiet text-white text-[0.875rem] font-semibold rounded-lg shadow-sm hover:bg-quiet/90 transition-colors"
          >
            <span className="material-symbols-outlined">add</span>
            <span>Tải hợp đồng mới</span>
          </button>
        </div>

        {error && (
          <p role="alert" className="mb-3 px-3.5 py-2.5 rounded-xl bg-stamp-soft text-stamp text-[0.875rem] font-medium">
            {error}
          </p>
        )}
        {notice && <p role="status" className="workspace-note mb-3">{notice}</p>}

        {statusText && (
          <div role="status" className="mb-3 flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl border border-quiet/20 bg-quiet-soft">
            <span className="w-2 h-2 rounded-full bg-quiet animate-pulse" />
            <span className="text-[0.875rem] font-medium text-quiet">{statusText}</span>
          </div>
        )}

        {loadError && (
          <div role="alert" className="mb-4 border border-stamp/25 bg-stamp-soft/40 rounded-xl p-6 text-center">
            <p className="ui-text text-stamp font-medium">{loadError}</p>
            {contracts.length > 0 && <p className="mt-1 ui-text text-ink-muted">Đang hiển thị danh sách đã tải trước đó.</p>}
            <button
              type="button"
              disabled={loading}
              onClick={onRetry}
              className="mt-3 min-h-11 px-4 py-2 rounded-lg border border-rule bg-paper-raised text-[0.8125rem] font-medium text-ink hover:bg-quiet-soft transition-colors disabled:opacity-50"
            ><span className="material-symbols-outlined button-icon" aria-hidden="true">refresh</span><span className="action-label">{loading ? "Đang tải lại…" : "Thử lại"}</span></button>
          </div>
        )}
        {loading && <p role="status" className="text-ink-muted text-center py-6 ui-text">Đang tải danh sách…</p>}
        {!loading && !loadError && contracts.length === 0 && (
          <div className="border border-dashed border-rule-strong rounded-xl p-4 sm:p-8 flex justify-center bg-paper-raised">
            <ContractEmptyState onUpload={onUpload} />
          </div>
        )}
        {contracts.length > 0 && (
          <div className="card overflow-hidden" aria-busy={loading}>
            <div className="hidden xl:grid grid-cols-[auto_minmax(0,1fr)_11rem_9rem_1.5rem] gap-4 pl-5 pr-[4.5rem] py-2.5 border-b border-rule bg-paper meta-text uppercase text-ink-faint">
              <span className="w-10" />
              <span>Tên hợp đồng</span>
              <span>Ngày tạo</span>
              <span className="text-right">Trạng thái</span>
              <span />
            </div>
            <div className="divide-y divide-rule">
              {contracts.map((c) => (
                <ContractRow key={c.contract_id} contract={c} onOpen={onOpenContract} onDelete={setDeleting} disabled={Boolean(statusText) || Boolean(deleting)} />
              ))}
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
