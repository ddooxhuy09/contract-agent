import { useEffect, useId, useRef, useState } from "react";

export default function ReportInfo({ label, children }) {
  const id = useId(), trigger = useRef(null), panel = useRef(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open) return;
    const dismiss = event => { if (!panel.current?.contains(event.target)) panel.current?.hidePopover(); };
    window.addEventListener("resize", dismiss);
    window.addEventListener("scroll", dismiss, true);
    return () => { window.removeEventListener("resize", dismiss); window.removeEventListener("scroll", dismiss, true); };
  }, [open]);
  const position = () => {
    const rect = trigger.current.getBoundingClientRect();
    const viewportWidth = document.documentElement.clientWidth;
    const leftEdge = Math.max(12, (trigger.current.closest("main")?.getBoundingClientRect().left || 0) + 12);
    const width = Math.min(320, viewportWidth - leftEdge - 12);
    const below = innerHeight - rect.bottom - 12, above = rect.top - 12;
    const up = below < 160 && above > below;
    Object.assign(panel.current.style, {
      width: `${width}px`, left: `${Math.max(leftEdge, Math.min(rect.left, viewportWidth - width - 12))}px`,
      top: up ? "auto" : `${rect.bottom + 6}px`, bottom: up ? `${innerHeight - rect.top + 6}px` : "auto",
      maxHeight: `${Math.max(0, (up ? above : below) - 6)}px`,
    });
  };
  return <span className="shrink-0 text-sm font-normal text-ink-muted">
    <button ref={trigger} id={`${id}-label`} type="button" aria-label={label} aria-expanded={open} aria-controls={id} popoverTarget={id} onClick={position} className="flex min-h-11 min-w-11 items-center justify-center rounded-full text-quiet hover:bg-quiet-soft">
      <span className="material-symbols-outlined" aria-hidden="true">info</span>
    </button>
    <div ref={panel} id={id} popover="auto" aria-labelledby={`${id}-label`} onToggle={event => setOpen(event.newState === "open")} className="fixed inset-auto m-0 overflow-y-auto rounded-lg border border-rule bg-paper-raised p-4 text-left text-body leading-[1.6] text-ink-muted shadow-soft">
      {children}
    </div>
  </span>;
}
