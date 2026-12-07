import SelectField from "./SelectField";
import { createPortal } from "react-dom";
import { useEffect, useState } from "react";
import { fetchVersions, fetchReportSnapshot } from "../api";

export default function ReportVersions({ contractId, reportId, onSelect, onOpenConversation, disabled, selectorTargets = [] }) {
  const [reports, setReports] = useState([]);
  const [comparison, setComparison] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    let cancelled = false;
    fetchVersions(contractId).then((data) => { if (!cancelled) setReports(data.reports); })
      .catch((err) => { if (!cancelled) setError(err.message); });
    return () => { cancelled = true; };
  }, [contractId, reportId]);
  const current = reports.find((r) => r.report_id === reportId);
  const index = reports.findIndex((r) => r.report_id === reportId);
  const compare = async () => {
    setError(""); setLoading(true);
    try {
      const [before, after] = await Promise.all([fetchReportSnapshot(contractId, reports[index + 1].report_id), fetchReportSnapshot(contractId, reportId)]);
      setComparison({ before, after });
    } catch (err) { setError(err.message); } finally { setLoading(false); }
  };
  const counts = (report) => ['critical','warning','info'].map((s) => `${{ critical: 'Nghiêm trọng', warning: 'Cần chú ý', info: 'Góp ý' }[s]}: ${report.risks.filter((r) => r.severity === s).length}`).join(' · ');
  const selector = <SelectField aria-label="Phiên bản báo cáo" title="Chọn phiên bản báo cáo" value={reportId || ''} disabled={disabled || loading} className="w-full" onChange={(event) => { setComparison(null); onSelect(event.target.value); }}>
    {!reports.length && <option value={reportId || ''}>Bản hiện tại</option>}
    {reports.map((report, position) => <option key={report.report_id} value={report.report_id} title={new Date(report.created_at).toLocaleString('vi-VN')}>{`Bản ${reports.length - position}${position === 0 ? ' · mới nhất' : ''}`}</option>)}
  </SelectField>;
  return <>
    {selectorTargets.map((target, position) => createPortal(selector, target, `version-${position}`))}
    {(index >= 0 && index < reports.length - 1 || current?.conversation_id || comparison || error) && <section className="mb-4 min-w-0 space-y-2" aria-label="Lịch sử phiên bản báo cáo">
    {index >= 0 && index < reports.length - 1 && <button className="min-h-11 text-sm text-quiet underline" disabled={disabled || loading} onClick={compare}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="So với bản trước">compare</span><span className="sr-only">So với bản trước</span></button>}
    {current?.conversation_id && <p className="text-xs text-ink-muted">{current.reason}{current.conversation_id && <> · <button className="underline text-quiet" disabled={disabled} onClick={() => onOpenConversation(current.conversation_id)}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Mở cuộc thảo luận tạo thay đổi">forum</span><span className="sr-only">Mở cuộc thảo luận tạo thay đổi</span></button></>}</p>}
    {comparison && <div className="space-y-2 border-t border-rule pt-3">
      <div className="flex justify-between"><strong className="text-sm">So sánh câu chữ và rủi ro</strong><button className="text-sm underline" onClick={() => setComparison(null)}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Đóng so sánh">close</span><span className="sr-only">Đóng so sánh</span></button></div>
      <div className="grid md:grid-cols-2 gap-3">{[['Trước', comparison.before], ['Sau', comparison.after]].map(([label, report]) => <div key={label} className="min-w-0"><h4 className="text-sm font-semibold">{label}</h4><p className="text-xs text-ink-muted my-2">{counts(report)}</p><textarea aria-label={`Văn bản ${label.toLowerCase()}`} readOnly value={report.full_text} rows={12} className="w-full text-sm border border-rule rounded p-2 bg-paper" /><ul className="mt-2 text-xs space-y-1">{report.risks.filter((r) => r.severity !== 'ok').map((r) => <li key={r.item_id}>{r.clause_ref}: {r.title || r.issue}</li>)}</ul></div>)}</div>
    </div>}
    {error && <p role="alert" className="text-sm text-stamp">{error}</p>}
  </section>}
  </>;
}
