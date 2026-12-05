import { useState } from "react";
import { citationBody } from "../lib/riskDisplay";

export default function CiteBlock({ cite, compact = false }) {
  const [full, setFull] = useState(false);
  const body = citationBody(cite);
  if (!cite) return null;
  const heading = cite.article && cite.docNumber ? `${cite.article} · ${cite.docNumber}` : cite.title;
  const meta =
    [cite.title?.includes("—") ? cite.title.split("—").slice(1).join("—").trim() : null, cite.status]
      .filter(Boolean)
      .join(" · ") || (cite.status === null ? "" : "Còn hiệu lực");
  const long = (body.text || "").length > 260;
  if (compact) return <div className="chat-source-row">
    <span className="chat-source-number">[{cite.sourceNumber}]</span>
    <div className="min-w-0">
      {cite.deepLink || cite.sourceUrl ? <a href={cite.deepLink || cite.sourceUrl} target="_blank" rel="noopener noreferrer"
        className="chat-source-title" title="Mở đúng vị trí điều luật">
        {heading} <span aria-hidden="true">↗</span>
      </a> : <span className="chat-source-title">{heading}</span>}
      {body.text && <details className="chat-source-excerpt">
        <summary>Trích đoạn</summary>
        <blockquote>{body.text}</blockquote>
      </details>}
      {!cite.deepLink && !cite.sourceUrl && <p className="text-[0.75rem] text-ink-faint">Chưa có liên kết nguồn</p>}
    </div>
  </div>;
  return (
    <div className="rounded-lg border border-quiet/25 bg-quiet-soft/30 p-3 min-w-0">
      <p className="flex items-start gap-2 text-[0.8125rem] font-semibold text-ink leading-snug">
        <span className="material-symbols-outlined text-quiet !text-[1rem] shrink-0 mt-px" aria-hidden="true">
          menu_book
        </span>
        <span className="min-w-0 break-words">{heading}</span>
      </p>
      {meta && <p className="mt-0.5 pl-6 text-[0.75rem] text-ink-faint break-words">{meta}</p>}
      {body.gist && <p className="mt-2 pl-6 text-[0.8125rem] text-ink-muted leading-relaxed">{body.gist}</p>}
      {body.text ? (
        <div className="mt-2 pl-6">
          <blockquote
            className={`border-l-2 border-quiet/40 pl-2.5 text-[0.8125rem] leading-relaxed text-ink whitespace-pre-wrap break-words ${
              long && !full ? "line-clamp-4" : ""
            }`}
          >
            {body.text}
          </blockquote>
          {long && (
            <button
              type="button"
              onClick={() => setFull((v) => !v)}
              className="mt-1 text-[0.75rem] font-medium text-quiet hover:underline"
            >
              {full ? "Thu gọn" : body.kind === "verbatim" ? "Xem toàn bộ nguyên văn" : "Xem thêm"}
            </button>
          )}
        </div>
      ) : (
        <p className="mt-2 pl-6 ui-text text-ink-faint italic">Chưa lấy được nội dung điều luật.</p>
      )}
      {(cite.deepLink || cite.sourceUrl) && (
        <a
          href={cite.deepLink || cite.sourceUrl}
          target="_blank"
          rel="noreferrer"
          className="mt-2.5 ml-6 inline-flex items-center gap-1 text-[0.8125rem] font-medium text-quiet hover:text-ink"
        >
          <span className="material-symbols-outlined !text-[0.875rem]" aria-hidden="true">open_in_new</span>
          {cite.deepLink ? "Mở đúng vị trí điều luật" : "Mở văn bản nguồn"}
        </a>
      )}
    </div>
  );
}
