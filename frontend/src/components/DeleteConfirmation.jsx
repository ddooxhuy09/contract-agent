// Lucian UX/UI Prompt #436 · MIT License (c) 2026 Seokwoooo · https://lucianlabs.dev/uxui-prompt/#436
import { useEffect, useId, useRef, useState } from "react";
import "./DeleteConfirmation.css";

export default function DeleteConfirmation({ title, name, warning, onConfirm, onClose }) {
  const dialog = useRef(null), locked = useRef(false), timer = useRef(null);
  const [busy, setBusy] = useState(false), [done, setDone] = useState(false), [error, setError] = useState("");
  const id = useId();
  useEffect(() => {
    const opener = document.activeElement, element = dialog.current;
    element.showModal();
    return () => {
      clearTimeout(timer.current); element.close();
      const target = opener?.isConnected && !opener.disabled ? opener : document.querySelector("#discussion-input, main h1");
      if (target) { if (!target.hasAttribute("tabindex")) target.setAttribute("tabindex", "-1"); target.focus(); }
    };
  }, []);
  const confirm = async () => {
    if (locked.current) return;
    locked.current = true; setBusy(true); setError("");
    try {
      await onConfirm();
      setDone(true);
      timer.current = setTimeout(onClose, matchMedia("(prefers-reduced-motion: reduce)").matches ? 200 : 1350);
    } catch (err) { locked.current = false; setBusy(false); setError(err.message || "Không xóa được dữ liệu. Vui lòng thử lại."); }
  };
  return <dialog ref={dialog} className="u436-dialog" aria-labelledby={`${id}-title`} aria-describedby={`${id}-description`} onCancel={event => { event.preventDefault(); if (!locked.current) onClose(); }}>
    <div className={`ux u436 ${done ? "is-del" : ""}`}>
      <div className="u436-d" role="alertdialog" aria-modal="true" aria-labelledby={`${id}-title`} aria-describedby={`${id}-description`} aria-busy={busy} tabIndex={-1}>
        <div className="u436-ic" aria-hidden="true"><svg viewBox="0 0 32 32">
          <defs><clipPath id={`${id}-clip`}><rect x="-10" y="-30" width="52" height="40.5" /></clipPath></defs>
          <g clipPath={`url(#${id}-clip)`}><g className="doc"><path d="M12.5 -1.5h5l3 3v8h-8z" /><path d="M14.5 3.5h3.5M14.5 6h3.5" strokeWidth="1.2" /></g></g>
          <g className="lid"><path d="M5.5 9.5h21" /><path d="M12.5 9V7a1.5 1.5 0 0 1 1.5-1.5h4A1.5 1.5 0 0 1 19.5 7v2" /></g>
          <g className="bd"><path d="M8 10.5l1.3 14.6a2.4 2.4 0 0 0 2.4 2.2h8.6a2.4 2.4 0 0 0 2.4-2.2L24 10.5" /><path d="M13.5 15v7.5M18.5 15v7.5" /></g>
        </svg></div>
        <h3 id={`${id}-title`}>{title}</h3>
        <p id={`${id}-description`}>Bạn có chắc chắn muốn xóa “{name}” không? Hành động này không thể hoàn tác. {warning}</p>
        {error && <p role="alert" className="text-stamp">{error}</p>}
        <div className="u436-bs"><button type="button" autoFocus className="u436-no" disabled={busy} aria-disabled={busy} onClick={onClose}>Hủy</button><button type="button" className="u436-ok" disabled={busy} aria-disabled={busy} onClick={confirm}>{done ? "Đã xóa" : busy ? "Đang xóa…" : "Xác nhận xóa"}</button></div>
        <span className="u436-live" role="status">{done ? "Đã xóa thành công." : busy ? "Đang xóa…" : ""}</span>
      </div>
    </div>
  </dialog>;
}
