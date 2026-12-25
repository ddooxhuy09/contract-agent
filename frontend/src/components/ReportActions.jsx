import { useRef, useState } from "react";
import { createPortal } from "react-dom";
import { downloadReport } from "../api";
import ExportPreview from "./ExportPreview";

// [kind, title, hint, icon] for the document picker.
const EXPORTS = [
  ["report", "Báo cáo rà soát hợp đồng", "Kết quả rà soát, đề xuất sửa và căn cứ pháp luật.", "fact_check"],
  ["working", "Hợp đồng đã chốt", "Bản đang xem, đã ghép sẵn gợi ý sửa của AI.", "task_alt"],
  ["revised", "Bản đề xuất chưa duyệt", "Ghép các gợi ý để xem thử, chưa được duyệt.", "edit_document"],
];

/** Header actions of a result: download the report or the fixed contract, re-run the analysis. */
export default function ReportActions({ contractId, filename, onReanalyze, disabled, reportId, hasRevisions = false }) {
  const [downloading, setDownloading] = useState(null);
  const [error, setError] = useState(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [preview, setPreview] = useState(null);
  const exportTrigger = useRef(null);
  const openPreview = (kind, label, hint) => {
    setError(null);
    setMenuOpen(false);
    setPreview({ kind, label, hint });
  };

  const download = async (format, kind = "report") => {
    setError(null);
    setMenuOpen(false);
    setDownloading(`${kind}:${format}`);
    try {
      await downloadReport(contractId, format, kind, filename, reportId);
    } catch (err) {
      setError(err.message || "Không tải được báo cáo.");
    } finally {
      setDownloading(null);
    }
  };

  const reanalyze = () => {
    if (window.confirm("Phân tích lại sẽ gọi AI lần nữa (khoảng 30–90 giây) và tạo phiên bản báo cáo mới cho hợp đồng hiện hành. Tiếp tục?")) {
      onReanalyze();
    }
  };

  const icon = "material-symbols-outlined !text-[1.125rem]";
  const busy = Boolean(downloading);

  return (
    <div className="report-actions">
      {error && <p role="alert" className="order-last basis-full text-sm text-stamp">{error}</p>}
      <button type="button" className="workspace-action is-ghost report-reanalyze-action" disabled={disabled} onClick={reanalyze}
        aria-label="Phân tích lại" title="Phân tích lại hợp đồng">
        <span className={icon} aria-hidden="true">refresh</span>
        <span className="report-reanalyze-label">Phân tích lại</span>
      </button>
      <div
        className="relative"
        onKeyDown={(e) => e.key === "Escape" && setMenuOpen(false)}
        onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setMenuOpen(false)}
      >
        <button ref={exportTrigger} type="button" className="workspace-action is-primary report-export-action" disabled={disabled || busy} onClick={() => setMenuOpen((v) => !v)}
          aria-label="Xuất tài liệu" aria-expanded={menuOpen}
          title="Chọn tài liệu và định dạng xuất file">
          <span className={icon} aria-hidden="true">ios_share</span>
          <span>{busy ? "Đang tạo..." : "Xuất tài liệu"}</span>
          <span className={icon} aria-hidden="true">{menuOpen ? "expand_less" : "expand_more"}</span>
        </button>
        {menuOpen && (
          <div className="export-document-picker">
            <div className="export-picker-heading"><span>Chọn tài liệu</span><span>Xem trước khi xuất</span></div>
            {EXPORTS.map(([kind, label, hint, symbol]) => (
              <button key={kind} type="button" className="export-document-option" disabled={kind === "revised" && !hasRevisions} onClick={() => openPreview(kind, label, hint)}>
                <span className="export-document-icon material-symbols-outlined" aria-hidden="true">{symbol}</span>
                <span className="export-document-copy"><span className="export-document-title">{label}</span><span className="export-document-hint">{kind === "revised" && !hasRevisions ? "Chưa có câu chữ đề xuất trong báo cáo này." : hint}</span></span>
                <span className="export-document-arrow material-symbols-outlined" aria-hidden="true">arrow_forward</span>
              </button>
            ))}
            <p className="export-picker-footer">Xem nội dung rồi chọn in hoặc tải xuống.</p>
          </div>
        )}
      </div>
      {preview && createPortal(<ExportPreview key={`${contractId}:${reportId}:${preview.kind}`} contractId={contractId} reportId={reportId} {...preview} downloading={busy} downloadError={error} onDownload={download} onClose={() => { setPreview(null); requestAnimationFrame(() => exportTrigger.current?.focus()); }} />, document.body)}
    </div>
  );
}
