import { useState } from "react";
import { downloadReport } from "../api";

// [kind, title, hint] of the documents behind the "Báo cáo" button.
const EXPORTS = [
  ["report", "Báo cáo rà soát hợp đồng", "Kết quả chính, vấn đề cần xử lý, bản sửa và căn cứ pháp luật"],
  ["working", "Hợp đồng đã chốt", "Đúng văn bản của phiên bản đang xem, chỉ gồm thay đổi đã được duyệt"],
  ["revised", "Bản đề xuất chưa duyệt", "Bản xem thử ghép mọi gợi ý của báo cáo; chưa phải hợp đồng đã chốt"],
];
const FORMATS = [
  ["docx", "DOCX", "Tải file Word"],
  ["pdf", "PDF", "Mở hộp thoại In, chọn “Lưu dưới dạng PDF”"],
  ["md", "MD", "Tải báo cáo Markdown"],
  ["json", "JSON", "Tải dữ liệu đầy đủ để lưu hoặc gửi đi đánh giá"],
];

/** Header actions of a result: download the report or the fixed contract, re-run the analysis. */
export default function ReportActions({ contractId, filename, onReanalyze, disabled, reportId }) {
  const [downloading, setDownloading] = useState(null);
  const [error, setError] = useState(null);
  const [menuOpen, setMenuOpen] = useState(false);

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

  const btn =
    "inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-rule bg-paper-raised text-[0.8125rem] font-medium text-ink hover:bg-quiet-soft hover:border-quiet/30 hover:text-quiet transition-colors disabled:opacity-40 disabled:cursor-not-allowed";
  const icon = "material-symbols-outlined !text-[1.125rem]";
  const busy = Boolean(downloading);

  return (
    <div className="ml-auto flex items-center gap-2 shrink-0">
      {error && <span className="text-[0.75rem] text-stamp hidden sm:inline">{error}</span>}
      <div
        className="relative"
        onKeyDown={(e) => e.key === "Escape" && setMenuOpen(false)}
        onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setMenuOpen(false)}
      >
        <button type="button" className={btn} disabled={disabled || busy} onClick={() => setMenuOpen((v) => !v)}
          aria-label="Tải báo cáo" aria-expanded={menuOpen}
          title="Chọn tài liệu và định dạng xuất file">
          <span className={icon}>description</span>
          <span className="sr-only">{busy ? "Đang tạo..." : "Báo cáo"}</span>
          <span className={icon} aria-hidden="true">{menuOpen ? "expand_less" : "expand_more"}</span>
        </button>
        {menuOpen && (
          <div className="absolute right-0 top-full mt-1.5 z-30 w-72 max-w-[calc(100vw-2rem)] rounded-lg border border-rule bg-paper-raised shadow-lg p-1.5">
            {EXPORTS.map(([kind, label, hint]) => (
              <details key={kind} className="group px-2.5 py-2 rounded-md hover:bg-quiet-soft/50"
                onMouseEnter={(e) => { e.currentTarget.open = true; }}
                onMouseLeave={(e) => { if (!e.currentTarget.contains(document.activeElement)) e.currentTarget.open = false; }}>
                <summary className="flex min-h-11 cursor-pointer list-none items-center gap-3 rounded focus-visible:outline focus-visible:outline-2 focus-visible:outline-quiet [&::-webkit-details-marker]:hidden">
                  <span className="min-w-0 flex-1">
                    <span className="block text-[0.8125rem] font-medium text-ink">{label}</span>
                    <span className="block text-[0.75rem] text-ink-muted mt-0.5">{hint}</span>
                  </span>
                  <span className={`${icon} shrink-0 transition-transform group-open:rotate-90`} aria-hidden="true">chevron_right</span>
                </summary>
                <div className="flex gap-1.5 mt-2">
                  {FORMATS.filter(([format]) => kind === "report" || ["docx", "pdf"].includes(format)).map(([format, text, tip]) => (
                    <button key={format} type="button" title={tip}
                      className="min-h-11 px-2.5 py-1 rounded-md border border-rule text-[0.75rem] font-medium text-ink hover:bg-quiet-soft hover:border-quiet/30 hover:text-quiet transition-colors"
                      onClick={() => download(format, kind)}>
                      {text}
                    </button>
                  ))}
                </div>
              </details>
            ))}
          </div>
        )}
      </div>
      <button type="button" className={btn} disabled={disabled} onClick={reanalyze}
        aria-label="Phân tích lại" title="Chạy lại AI trên hợp đồng này">
        <span className={icon}>refresh</span>
        <span className="sr-only">Phân tích lại</span>
      </button>
    </div>
  );
}
