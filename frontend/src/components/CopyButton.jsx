/* Lucian UX/UI Prompt #008 · MIT License (c) 2026 Seokwoooo · https://lucianlabs.dev/uxui-prompt/#008 */
import { useEffect, useId, useRef, useState } from "react";
import "./CopyButton.css";

export default function CopyButton({ text, label = "Sao chép", className = "" }) {
  const [status, setStatus] = useState("idle");
  const pending = useRef(false);
  const feedbackId = useId();
  useEffect(() => {
    if (status !== "copied") return;
    const timer = setTimeout(() => setStatus("idle"), 1800);
    return () => clearTimeout(timer);
  }, [status]);
  const copy = async () => {
    if (pending.current) return;
    pending.current = true;
    setStatus("copying");
    try {
      await navigator.clipboard.writeText(text);
      setStatus("copied");
    } catch {
      setStatus("error");
    } finally {
      pending.current = false;
    }
  };
  return <span className={`ux u008 ${status === "copied" ? "is-copied" : status === "error" ? "is-error" : ""} ${className}`}>
    <button type="button" className="u008-btn" onClick={copy} disabled={status === "copying" || !text}
      aria-label={label} title={label} aria-describedby={status === "error" ? feedbackId : undefined}>
      <svg className="u008-cp" viewBox="0 0 24 24" aria-hidden="true"><rect x="8.5" y="8.5" width="11" height="11" rx="2.5" /><path d="M15.5 8.5V6.5a2 2 0 0 0-2-2h-7a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h2" /></svg>
      <svg className="u008-ok" viewBox="0 0 24 24" aria-hidden="true"><path d="M5.5 12.5l4.2 4.2L18.5 8" /></svg>
    </button>
    <span id={feedbackId} className="u008-tip" role={status === "error" ? "alert" : "status"}>
      {status === "copied" ? "Đã sao chép" : status === "error" ? "Không sao chép được. Hãy chọn nội dung và sao chép thủ công." : ""}
    </span>
  </span>;
}
