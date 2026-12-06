import { useEffect, useState } from "react";
import { fetchVersions, fetchReportSnapshot } from "../api";

export default function ReportVersions({ contractId, reportId, onSelect, onOpenConversation, disabled }) {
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
  return <section className="mb-4 border border-rule rounded-xl p-3 bg-paper-raised space-y-2" aria-label="Lịch sử phiên bản báo cáo">
    <div className="flex flex-wrap items-center gap-2">
      <label htmlFor="report-version" className="text-sm font-medium">Phiên bản báo cáo</label>
      <select id="report-version" value={reportId || ''} disabled={disabled || loading} className="min-w-0 max-w-full rounded border border-rule bg-paper px-2 py-1 text-sm" onChange={(e) => { setComparison(null); onSelect(e.target.value); }}>
        {!reports.length && <option value={reportId || ''}>Đang tải phiên bản…</option>}
        {reports.map((r, i) => <option key={r.report_id} value={r.report_id}>{`Bản ${reports.length - i} · ${new Date(r.created_at).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })}${i === 0 ? ' · mới nhất' : ''}`}</option>)}
      </select>
      {index >= 0 && index < reports.length - 1 && <button className="text-sm text-quiet underline" disabled={disabled || loading} onClick={compare}>So với bản trước</button>}
    </div>
    {current && <p className="text-xs text-ink-muted">{current.reason}{current.conversation_id && <> · <button className="underline text-quiet" disabled={disabled} onClick={() => onOpenConversation(current.conversation_id)}>Mở cuộc thảo luận tạo thay đổi</button></>}</p>}
    {comparison && <div className="space-y-2 border-t border-rule pt-3">
      <div className="flex justify-between"><strong className="text-sm">So sánh câu chữ và rủi ro</strong><button className="text-sm underline" onClick={() => setComparison(null)}>Đóng so sánh</button></div>
      <div className="grid md:grid-cols-2 gap-3">{[['Trước', comparison.before], ['Sau', comparison.after]].map(([label, report]) => <div key={label} className="min-w-0"><h4 className="text-sm font-semibold">{label}</h4><p className="text-xs text-ink-muted my-2">{counts(report)}</p><textarea aria-label={`Văn bản ${label.toLowerCase()}`} readOnly value={report.full_text} rows={12} className="w-full text-sm border border-rule rounded p-2 bg-paper" /><ul className="mt-2 text-xs space-y-1">{report.risks.filter((r) => r.severity !== 'ok').map((r) => <li key={r.item_id}>{r.clause_ref}: {r.title || r.issue}</li>)}</ul></div>)}</div>
    </div>}
    {error && <p role="alert" className="text-sm text-stamp">{error}</p>}
  </section>;
}
