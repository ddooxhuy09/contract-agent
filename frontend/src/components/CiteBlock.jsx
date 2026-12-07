import { useState } from "react";
import { citationBody, citationHeading, citationHref } from "../lib/riskDisplay";

export default function CiteBlock({ cite, compact = false, defaultExpanded = false }) {
  const [full, setFull] = useState(defaultExpanded);
  const body = citationBody(cite);
  if (!cite) return null;
  const heading = citationHeading(cite);
  const href = citationHref(cite);
  const documentTitle = cite.title?.includes("—") ? cite.title.split("—").slice(1).join("—").trim() : "";
  const documentName = cite.docNumber ? documentTitle.replace(cite.docNumber, "").replace(/\s+số\s*$/iu, "").trim() : documentTitle;
  const meta = [documentName, cite.status].filter(Boolean).join(" · ");
  const long = (body.text || "").length > 260;
  if (compact) return <div className="chat-source-row">
    <span className="chat-source-number">[{cite.sourceNumber}]</span>
    <div className="min-w-0">
      {href ? <a href={href} target="_blank" rel="noopener noreferrer"
        className="chat-source-title" title="Mở đúng vị trí điều luật">
        {heading} <span className="material-symbols-outlined !text-base" aria-hidden="true">open_in_new</span>
      </a> : <span className="chat-source-title">{heading}</span>}
      {body.text && <details open={defaultExpanded} className="chat-source-excerpt">
        <summary>Trích đoạn</summary>
        <blockquote>{body.text}</blockquote>
      </details>}
      {!href && <p className="text-sm text-ink-faint">Chưa có liên kết nguồn</p>}
    </div>
  </div>;
  return (
    <div className="rounded-lg border border-quiet/25 bg-quiet-soft/30 p-3 min-w-0">
      <p className="flex items-start gap-2 text-base font-semibold text-ink leading-snug">
        <span className="material-symbols-outlined text-quiet !text-[1rem] shrink-0 mt-px" aria-hidden="true">
          menu_book
        </span>
        <span className="min-w-0 break-words">{heading}</span>
      </p>
      {meta && <p className="mt-0.5 pl-6 text-sm text-ink-faint break-words">{meta}</p>}
      {body.text ? (
        <div className="mt-2 pl-6">
          <blockquote
            className={`border-l-2 border-quiet/40 pl-2.5 text-base leading-relaxed text-ink whitespace-pre-wrap break-words ${
              long && !full ? "line-clamp-3" : ""
            }`}
          >
            {body.text}
          </blockquote>
        </div>
      ) : (
        <p className="mt-2 pl-6 ui-text text-ink-faint italic">Chưa lấy được nội dung điều luật.</p>
      )}
      <div className="mt-1.5 ml-6 flex flex-wrap items-center gap-x-4 gap-y-1">
        {long && <button type="button" onClick={() => setFull(v => !v)} aria-expanded={full}
          className="min-h-9 text-sm font-medium text-quiet hover:underline">
          {full ? "Thu gọn" : "Xem đầy đủ"}
        </button>}
        {href && <a href={href}
          target="_blank" rel="noopener noreferrer"
          className="min-h-9 inline-flex items-center gap-1 text-sm font-medium text-quiet hover:underline">
          {href.includes(":~:text=") || cite.deepLink ? "Mở nguồn tại vị trí trích dẫn" : "Mở văn bản nguồn"}
          <span className="material-symbols-outlined !text-base" aria-hidden="true">open_in_new</span>
        </a>}
      </div>
    </div>
  );
}
