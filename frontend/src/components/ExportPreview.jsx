import { useEffect, useId, useRef, useState } from "react";
import { fetchReportPreview } from "../api";
import { paginateReport } from "../lib/reportPagination";
import "./ExportPreview.css";

export default function ExportPreview({ contractId, reportId, kind, label, hint, onClose, onDownload, downloading, downloadError }) {
  const dialog = useRef(null), frame = useRef(null);
  const exportMenu = useRef(null), exportTrigger = useRef(null);
  const exportMenuId = useId();
  const [html, setHtml] = useState(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const preparePreview = async () => {
    const doc = frame.current?.contentDocument;
    if (!doc) return;
    setReady(false);
    try {
      await paginateReport(doc);
      if (frame.current?.contentDocument === doc) setReady(true);
    } catch (err) {
      if (frame.current?.contentDocument === doc) {
        setReady(false);
        setError(err.message || "Không dàn trang được báo cáo.");
      }
    }
  };
  useEffect(() => {
    const opener = document.activeElement, element = dialog.current;
    element.showModal();
    return () => { element.close(); if (opener?.isConnected) opener.focus(); };
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    fetchReportPreview(contractId, kind, reportId, controller.signal).then(value => {
      if (!controller.signal.aborted) setHtml(value);
    }).catch(err => { if (!controller.signal.aborted) setError(err.message || "Không tải được bản xem trước."); });
    return () => controller.abort();
  }, [contractId, reportId, kind, retry]);
  const print = () => {
    try { frame.current.contentWindow.focus(); frame.current.contentWindow.print(); }
    catch { setError("Không mở được hộp thoại In. Vui lòng thử lại hoặc tải Word."); }
  };
  const exportFile = format => {
    exportMenu.current.hidePopover();
    exportTrigger.current.focus();
    if (format === "pdf") print();
    else onDownload(format, kind);
  };
  return <dialog ref={dialog} className="export-preview" aria-labelledby="export-preview-title" aria-describedby="export-preview-hint" onCancel={event => { event.preventDefault(); onClose(); }}>
    <header className="export-preview-header">
      <div className="min-w-0 flex-1"><p className="text-xs font-medium text-quiet">Xem trước khi xuất</p><h2 id="export-preview-title" className="text-base font-semibold text-ink">{label}</h2><p id="export-preview-hint" className="text-sm text-ink-muted">{hint}</p></div>
      <button type="button" autoFocus className="workspace-action is-ghost is-icon" aria-label="Đóng xem trước" onClick={onClose}><span className="material-symbols-outlined" aria-hidden="true">close</span></button>
    </header>
    <div className="export-preview-toolbar">
      <button ref={exportTrigger} type="button" className="workspace-action export-print-action" disabled={downloading} popoverTarget={exportMenuId}><span className="material-symbols-outlined" aria-hidden="true">download</span>{downloading ? "Đang tải…" : "Xuất tài liệu"}<span className="material-symbols-outlined" aria-hidden="true">expand_more</span></button>
      <div ref={exportMenu} id={exportMenuId} popover="auto" className="export-format-menu" aria-label="Chọn cách xuất tài liệu">
        <button type="button" disabled={!ready || downloading} onClick={() => exportFile("pdf")}><span className="material-symbols-outlined" aria-hidden="true">print</span>In / Lưu PDF</button>
        <button type="button" disabled={downloading} onClick={() => exportFile("docx")}><span className="material-symbols-outlined" aria-hidden="true">description</span>Word (.docx)</button>
        {kind === "report" && <><button type="button" disabled={downloading} onClick={() => exportFile("md")}><span className="material-symbols-outlined" aria-hidden="true">article</span>Markdown (.md)</button><button type="button" disabled={downloading} onClick={() => exportFile("json")}><span className="material-symbols-outlined" aria-hidden="true">data_object</span>Dữ liệu (.json)</button></>}
      </div>
    </div>
    {downloadError && <p role="alert" className="px-4 py-3 text-sm text-stamp">{downloadError}</p>}
    {error && <div role="alert" className="px-4 py-3 text-sm text-stamp">{error}<button type="button" className="workspace-action ml-3" onClick={() => { setError(""); setHtml(null); setReady(false); setRetry(value => value + 1); }}>Thử lại</button></div>}
    {!html && !error && <p role="status" className="p-4 text-sm text-ink-muted">Đang tạo bản xem trước…</p>}
    {html && !ready && !error && <p role="status" className="p-4 text-sm text-ink-muted">Đang dàn trang A4 và cập nhật số trang mục lục…</p>}
    {html && <iframe ref={frame} className="export-preview-frame" title={`Xem trước ${label}`} sandbox="allow-same-origin allow-modals" srcDoc={html} onLoad={preparePreview} />}
  </dialog>;
}
