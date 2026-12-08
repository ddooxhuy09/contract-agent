import SelectField from "./SelectField";
import { lineDiff, riskDiff, reportLabels } from "../lib/versionDiff";
import { createPortal } from "react-dom";
import { useEffect, useState } from "react";
import { fetchVersions, fetchReportSnapshot } from "../api";

export default function ReportVersions({ contractId, reportId, onSelect, onOpenConversation, disabled, selectorTargets = [] }) {
  const [reports, setReports] = useState([]);
  const [comparison, setComparison] = useState(null);
  const [compareId, setCompareId] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    let cancelled = false;
    fetchVersions(contractId).then((data) => { if (!cancelled) setReports(reportLabels(data.reports)); })
      .catch((err) => { if (!cancelled) setError(err.message); });
    return () => { cancelled = true; };
  }, [contractId, reportId]);
  const current = reports.find((r) => r.report_id === reportId);
  const index = reports.findIndex((r) => r.report_id === reportId);
  const compare = async () => {
    setError(""); setLoading(true);
    try {
      const [before, after] = await Promise.all([fetchReportSnapshot(contractId, compareId || reports[index + 1].report_id), fetchReportSnapshot(contractId, reportId)]);
      setComparison({ before, after, lines: lineDiff(before.full_text, after.full_text), risks: riskDiff(before.risks, after.risks) });
    } catch (err) { setError(err.message); } finally { setLoading(false); }
  };
  const counts = (report) => ['critical','warning','info'].map((s) => `${{ critical: 'Nghiêm trọng', warning: 'Cần chú ý', info: 'Góp ý' }[s]}: ${report.risks.filter((r) => r.severity === s).length}`).join(' · ');
  const selector = <SelectField aria-label="Phiên bản báo cáo" title="Chọn phiên bản báo cáo" value={reportId || ''} disabled={disabled || loading} className="w-full" onChange={(event) => { setComparison(null); setCompareId(''); onSelect(event.target.value); }}>
    {!reports.length && <option value={reportId || ''}>Bản hiện tại</option>}
    {reports.map((report, position) => <option key={report.report_id} value={report.report_id} title={new Date(report.created_at).toLocaleString('vi-VN')}>{`${report.label}${position === 0 ? ' · mới nhất' : ''}`}</option>)}
  </SelectField>;
  return <>
    {selectorTargets.map((target, position) => createPortal(selector, target, `version-${position}`))}
    {(reports.length > 1 || current?.conversation_id || comparison || error) && <details className="report-versions content-detail mb-4 min-w-0" aria-label="Lịch sử phiên bản báo cáo" open={error ? true : undefined}>
    <summary>Lịch sử và đối chiếu báo cáo</summary>
    {reports.length > 1 && <div className="flex flex-col gap-3 p-3 sm:flex-row sm:items-center sm:gap-4 sm:px-4">
      <div className="flex shrink-0 items-center gap-2 text-sm font-semibold text-ink">
        <span className="material-symbols-outlined text-ink-faint" aria-hidden="true">compare_arrows</span>
        <span>Đối chiếu báo cáo</span>
      </div>
      <div className="flex min-w-0 flex-1 flex-col gap-2 xs:flex-row xs:items-center">
        <SelectField className="w-full min-w-0 xs:flex-1" aria-label="Báo cáo đối chiếu" value={compareId || reports[index + 1]?.report_id || ''} onChange={event => { setCompareId(event.target.value); setComparison(null); }} disabled={disabled || loading}><option value="">Chọn báo cáo đối chiếu</option>{reports.filter(r => r.report_id !== reportId).map(r => <option key={r.report_id} value={r.report_id}>{r.label}</option>)}</SelectField>
        <button type="button" className="inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-md bg-quiet px-4 text-xs font-semibold text-white transition-colors hover:bg-quiet/90 disabled:cursor-not-allowed disabled:opacity-50" disabled={disabled || loading || !(compareId || reports[index + 1]?.report_id) || compareId === reportId} onClick={compare}>
          {loading ? "Đang so sánh…" : "Xem khác biệt"}
          <span className="material-symbols-outlined text-base" aria-hidden="true">arrow_forward</span>
        </button>
      </div>
    </div>}
    {current?.conversation_id && <div className={`flex flex-col gap-1 bg-paper/60 px-3 py-2 sm:flex-row sm:items-center sm:justify-between sm:gap-4 sm:px-4 ${reports.length > 1 ? 'border-t border-rule' : ''}`}>
      <p className="flex min-w-0 items-start gap-2 text-xs leading-[1.6] text-ink-muted">
        <span className="material-symbols-outlined shrink-0 text-base text-ok" aria-hidden="true">task_alt</span>
        <span>{current.reason}</span>
      </p>
      <button type="button" className="inline-flex min-h-11 shrink-0 items-center justify-center gap-1.5 self-start rounded-md px-2 text-xs font-medium text-quiet transition-colors hover:bg-quiet-soft disabled:opacity-50 sm:self-auto" disabled={disabled} onClick={() => onOpenConversation(current.conversation_id)}>
        Xem thảo luận gốc
        <span className="material-symbols-outlined text-base" aria-hidden="true">arrow_outward</span>
      </button>
    </div>}
    {comparison && <div className="space-y-2 border-t border-rule p-3 sm:p-4">
      <div className="flex justify-between"><strong className="text-sm">So sánh câu chữ và rủi ro</strong><button className="text-sm underline" onClick={() => setComparison(null)}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Đóng so sánh">close</span><span className="action-label">Đóng so sánh</span></button></div>
      <p className="text-xs">Trước: {counts(comparison.before)} → Sau: {counts(comparison.after)}</p>
      <p className="text-xs">− Xóa / câu chữ cũ · + Thêm / câu chữ mới</p>
      {!comparison.lines.some(line => line.kind !== 'same') ? <p className="text-sm">Câu chữ hợp đồng không thay đổi; đây là các lần phân tích cùng nội dung.</p> : <div className="max-h-96 overflow-auto border border-rule rounded" aria-label="Khác biệt câu chữ hợp đồng">
        {comparison.lines.map((line, i) => <div key={i} className={`flex gap-2 px-2 py-1 text-sm ${line.kind === 'remove' ? 'bg-red-100 text-red-950' : line.kind === 'add' ? 'bg-green-100 text-green-950' : ''}`}><span className="shrink-0 w-16 text-xs tabular-nums">{line.oldLine ?? '·'} / {line.newLine ?? '·'}</span><span aria-hidden="true">{line.kind === 'remove' ? '−' : line.kind === 'add' ? '+' : ' '}</span><span className="whitespace-pre-wrap break-words min-w-0">{line.text || ' '}</span></div>)}
      </div>}
      <h4 className="text-sm font-semibold">Thay đổi đánh giá rủi ro</h4>
      {!comparison.risks.removed.length && !comparison.risks.added.length && <p className="text-sm">Không có thay đổi đánh giá rủi ro.</p>}
      {[['removed', '− Đánh giá cũ', 'bg-red-100 text-red-950'], ['added', '+ Đánh giá mới', 'bg-green-100 text-green-950']].map(([kind, label, color]) => comparison.risks[kind].map((risk, i) => <div key={`${kind}-${i}`} className={`p-2 rounded text-sm ${color}`}><strong>{label}: {risk.clause_ref} · {risk.severity}</strong><p>{risk.title}</p><p>{risk.issue}</p>{risk.revised_clause && <p className="whitespace-pre-wrap">{risk.revised_clause}</p>}</div>))}
    </div>}
    {error && <p role="alert" className="px-4 py-3 text-sm text-stamp">{error}</p>}
  </details>}
  </>;
}
