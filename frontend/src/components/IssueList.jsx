import { useId, useMemo } from "react";
import ReportInfo from "./ReportInfo";
import IssueCard from "./IssueCard";
import { dedupeRisks, sortRisks } from "../lib/riskDisplay";

const FILTERS = [
  { key: "all", label: "Tất cả" },
  { key: "critical", label: "Nghiêm trọng" },
  { key: "warning", label: "Cần chú ý" },
  { key: "required", label: "Thiếu / cần xác minh" },
  { key: "info", label: "Góp ý" },
];

export default function IssueList({ risks, closedKeys, onToggle, clausesByNumber, filter, onFilterChange, onRequiredClick, requiredCount = 0, onDiscuss, supplemental = false }) {
  const resultsId = useId();
  const all = useMemo(() => dedupeRisks(sortRisks(risks)), [risks]);
  const counts = useMemo(() => {
    const c = { all: all.length, critical: 0, warning: 0, info: 0 };
    for (const r of all) if (r.severity in c) c[r.severity] += 1;
    return c;
  }, [all]);
  const matching = filter === "all" ? all : all.filter((r) => r.severity === filter);
  const filtered = matching.filter(risk => supplemental || !risk.optionalAddition);

  if (!all.length && !requiredCount) return null;

  return (
    <section id={supplemental ? undefined : "issues"} className="mb-section-gap animate-fade-in scroll-mt-20" aria-label={supplemental ? "Góp ý bổ sung không bắt buộc" : undefined} aria-labelledby={supplemental ? undefined : "issues-title"}>
      {!supplemental && <div className="flex flex-col gap-3 mb-3">
        <div className="flex items-center gap-1">
          <h2 id="issues-title" className="text-[1.125rem] font-semibold text-ink">
            Các mục cần rà soát
          </h2>
        <ReportInfo label="Giải thích mức Góp ý"><p>“Góp ý” là đề xuất cải thiện, không đồng nghĩa với vi phạm.</p></ReportInfo>
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Lọc và chuyển đến nhóm rà soát">
          {FILTERS.map((f) => {
            const active = filter === f.key;
            return (
              <button
                key={f.key}
                type="button"
                aria-pressed={f.key === "required" ? undefined : active}
                aria-controls={f.key === "required" ? "required-content" : resultsId}
                onClick={() => f.key === "required" ? onRequiredClick?.() : onFilterChange(f.key)}
                className={`inline-flex min-h-11 items-center gap-1.5 px-3.5 py-1.5 rounded-full border text-[0.8125rem] font-medium whitespace-nowrap transition-colors ${
                  active
                    ? "bg-quiet border-quiet text-white shadow-sm"
                    : "bg-paper-raised border-rule text-ink-muted hover:border-quiet/40 hover:text-ink"
                }`}
              >
                {f.label}
                <span
                  className={`text-[0.75rem] tabular-nums px-1.5 rounded-full ${
                    active ? "bg-white/20 text-white" : "bg-surface-container text-ink-faint"
                  }`}
                >
                  {f.key === "required" ? requiredCount : f.key === "all" ? counts.all + requiredCount : counts[f.key]}
                </span>
              </button>
            );
          })}
        </div>
      </div>}

      {!supplemental && <p role="status" className="sr-only">Bộ lọc: {FILTERS.find(item => item.key === filter)?.label}. {filtered.length} nhóm rủi ro hiển thị tại đây.</p>}
      <div id={resultsId}>
      {filtered.length === 0 ? (filter === "all" && requiredCount > 0 && !matching.length ? null : (
        <div className="border border-dashed border-rule-strong rounded-xl py-10 flex flex-col items-center justify-center gap-1.5 bg-paper-raised px-4">
          <span className="material-symbols-outlined text-ink-faint !text-[2rem]" aria-hidden="true">search_off</span>
          <p className="ui-text text-ink-muted text-center">
            {matching.some(risk => risk.optionalAddition)
              ? "Các góp ý bổ sung nằm trong mục Nội dung bổ sung bên dưới."
              : risks?.length
              ? "Không có mục nào trong bộ lọc này."
              : "Không phát hiện vấn đề cần xử lý trong phạm vi đã rà soát."}
          </p>
        </div>
      )) : (
        <div className="space-y-3">
          {filtered.map((risk) => {
            const num = String(risk.clause_ref || "").replace(/\D/g, "");
            const clause = num ? clausesByNumber?.get(num) : null;
            return (
              <IssueCard
                key={risk.key}
                cardId={risk.item_id ? `report-item-${risk.item_id}` : `issue-${risk.key}`}
                onDiscuss={onDiscuss}
                risk={risk}
                clauseFallback={clause}
                open={!closedKeys.has(risk.key)}
                onToggle={() => onToggle(risk.key)}
              />
            );
          })}
        </div>
      )}
      </div>
    </section>
  );
}
