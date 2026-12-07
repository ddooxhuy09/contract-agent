import { useState } from "react";
import { severityLabel } from "../lib/riskDisplay";

export default function ClauseIndex({ risks, onOpenIssueKey, onNavigate }) {
  const [query, setQuery] = useState("");
  const search = query.trim().toLocaleLowerCase("vi").replace(/^điều\s*/, "");
  const rows = risks.filter(risk =>
    !search || `${severityLabel(risk.severity)} ${risk.number} ${risk.clause_ref || ""} ${risk.title || ""}`.toLocaleLowerCase("vi").includes(search),
  );

  return <nav aria-label="Mục lục lỗi" className="min-w-0 pt-1">
      <div className="px-2 pt-1 pb-2">
        <input aria-label="Tìm lỗi theo số, mức độ hoặc điều khoản" type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Tìm lỗi…" className="min-h-10 w-full rounded-md border border-rule bg-paper/50 px-3 text-xs" />
      </div>
      <ul className="max-h-[45vh] space-y-1 overflow-y-auto overscroll-contain pb-1">
        {rows.map(risk => {
          return <li key={risk.key} className="rounded-lg hover:bg-quiet-soft focus-within:bg-quiet-soft">
            <button type="button" onClick={() => { onOpenIssueKey(risk.key); onNavigate?.(); }} className="flex min-h-11 w-full items-center gap-2 rounded-lg px-3 py-2.5 text-left">
              <span aria-hidden="true" className={risk.severity === "critical" ? "text-stamp" : "text-caution"}>●</span>
              <span className="min-w-0 text-xs font-semibold text-quiet">{severityLabel(risk.severity)} · {risk.number}{risk.clause_ref ? ` · ${risk.clause_ref}` : ""}</span>
            </button>
          </li>;
        })}
      </ul>
      {rows.length === 0 && <p role="status" className="px-4 pb-3 text-sm text-ink-muted">{search ? "Không tìm thấy lỗi phù hợp." : "Không có lỗi cần xử lý."}</p>}
  </nav>;
}
