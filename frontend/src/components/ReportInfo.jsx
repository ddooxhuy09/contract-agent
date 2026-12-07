export default function ReportInfo({ label, children }) {
  return <details className="report-info relative shrink-0 text-sm font-normal text-ink-muted">
    <summary aria-label={label} className="flex min-h-11 min-w-11 cursor-pointer list-none items-center justify-center rounded-full text-quiet [&::-webkit-details-marker]:hidden">
      <span className="material-symbols-outlined" aria-hidden="true">info</span>
    </summary>
    <div className="report-info-content fixed inset-x-4 top-28 z-40 sm:absolute sm:inset-x-auto sm:right-0 sm:top-full sm:w-80 max-w-[calc(100vw-2rem)] rounded-xl border border-rule bg-paper-raised p-4 text-left leading-relaxed shadow-soft">
      {children}
    </div>
  </details>;
}
