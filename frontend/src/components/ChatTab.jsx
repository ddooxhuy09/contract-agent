import { formatDate, reportText } from "../lib/presentation";
import { historyMessages, sourcePaths } from "../lib/collaboration";
import { useEffect, useRef, useState } from "react";
import { fetchChatHistory, streamChat, fetchConversations, createConversation } from "../api";
import ChatAnswer from "./ChatAnswer";
import ProvisionGraph from "./ProvisionGraph";
import ProposalReview from "./ProposalReview";

const control = "min-h-11 rounded-lg border border-rule bg-paper-raised px-3 py-2 text-base disabled:opacity-50";
const sides = { neutral: "Trung lập", party_a: "Bảo vệ bên A", party_b: "Bảo vệ bên B" };


export default function ChatTab({ contractId, provider, versionId, discussion, onClearDiscussion, onOpenReport, onApplied, initialConversationId, onConversationChange }) {
  const [conversations, setConversations] = useState([]);
  const [conversationId, setConversationId] = useState(initialConversationId || "");
  const [perspective, setPerspective] = useState("neutral");
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState(discussion?.prompt || "");
  const [seenDiscussion, setSeenDiscussion] = useState(discussion);
  if (seenDiscussion !== discussion) {
    setSeenDiscussion(discussion);
    if (discussion) setInput(discussion.prompt || "");
  }
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const scrollRef = useRef(null), requestRef = useRef(null);
  const active = conversations.find((c) => c.conversation_id === conversationId);
  const proposals = messages.flatMap((m) => m.proposals || []);

  useEffect(() => {
    let cancelled = false;
    fetchConversations(contractId).then((res) => {
      if (cancelled) return;
      setConversations(res.conversations);
      setConversationId((id) => res.conversations.some((c) => c.conversation_id === id) ? id : res.conversations[0]?.conversation_id || "");
    }).catch((err) => { if (!cancelled) { setError(err.message); setLoading(false); } });
    return () => { cancelled = true; requestRef.current?.abort(); };
  }, [contractId]);
  useEffect(() => {
    if (!conversationId) return;
    let cancelled = false;
    fetchChatHistory(contractId, conversationId).then((res) => { if (!cancelled) setMessages(historyMessages(res.messages || [], res.transitions || [])); })
      .catch((err) => { if (!cancelled) setError(err.message); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [contractId, conversationId]);
  useEffect(() => { scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" }); }, [messages, status]);

  const switchConversation = (id) => { setConversationId(id); onConversationChange?.(id); setLoading(true); setError(""); };
  const startNew = async () => {
    setBusy(true); setError("");
    try { const created = await createConversation(contractId, perspective); setConversations((items) => [created, ...items]); switchConversation(created.conversation_id); }
    catch (err) { setError(err.message); } finally { setBusy(false); }
  };
  const send = async () => {
    const question = input.trim();
    if (!question || busy || !conversationId) return;
    setBusy(true); setError(""); setInput(""); setStatus("Đang đối chiếu hợp đồng và pháp luật…");
    const controller = new AbortController(); requestRef.current = controller;
    setMessages((items) => [...items, { role: "user", text: question }]);
    let final;
    try {
      await streamChat(contractId, question, provider, (event, data) => {
        if (event === "step") setStatus(data.label);
        if (event === "done") final = data;
      }, { conversation_id: conversationId, version_id: discussion?.version_id || versionId, report_context: discussion ? { report_id: discussion.report_id, item_id: discussion.item_id } : null }, controller.signal);
      if (controller.signal.aborted) return;
      setMessages((items) => [...items, { ...final, role: "assistant", text: final.answer }]);
      const res = await fetchConversations(contractId); setConversations(res.conversations);
    } catch (err) {
      if (!controller.signal.aborted) {
        setError(err.message); setInput(question);
        try { const res = await fetchChatHistory(contractId, conversationId); setMessages(historyMessages(res.messages || [], res.transitions || [])); } catch { /* keep the draft visible */ }
      }
    } finally { if (!controller.signal.aborted) { setBusy(false); setStatus(""); } }
  };
  const applied = async (result) => {
    onClearDiscussion?.(); onApplied?.(result);
    setMessages((items) => [...items.map((m) => ({ ...m, proposals: (m.proposals || []).map((p) => result.applied_proposal_ids?.includes(p.proposal_id) ? { ...p, applied_version_id: result.version_id } : p) })), { role: "system", text: "Đã tạo bản mới từ các thay đổi bạn duyệt. Báo cáo mới tiếp tục thể hiện các rủi ro còn lại.", report_id: result.report_id }]);
    try { const res = await fetchConversations(contractId); setConversations(res.conversations); } catch (err) { setError(err.message); }
  };

  return <div className="discussion-workspace grid min-h-0 flex-1 w-full grid-rows-[auto_minmax(0,1fr)] md:grid-rows-1 overflow-hidden rounded-xl border border-rule bg-paper-raised shadow-sm md:grid-cols-[17rem_minmax(0,1fr)]">
    <aside className="min-h-0 min-w-0 max-h-[30dvh] overflow-y-auto border-b border-rule bg-paper p-4 md:max-h-none md:border-b-0 md:border-r md:p-5">
      <h3 className="text-lg font-semibold text-ink">Thảo luận hợp đồng</h3>
      <p className="mt-1 text-sm text-ink-muted">Đối chiếu và thống nhất cách sửa</p>
      <div className="mt-5 border-b border-rule pb-5">
        <label className="block text-sm font-medium text-ink-muted" htmlFor="new-chat-perspective">Góc nhìn cho cuộc mới</label>
        <div className="mt-2 flex gap-2">
          <select id="new-chat-perspective" className={`${control} min-w-0 flex-1 text-ink`} disabled={busy} value={perspective} onChange={(e) => setPerspective(e.target.value)}>{Object.entries(sides).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>
          <button type="button" className="flex min-h-11 shrink-0 items-center gap-1 rounded-lg bg-quiet px-3 text-base font-medium text-white hover:bg-quiet/90 disabled:opacity-50" disabled={busy} onClick={startNew}><span aria-hidden="true">+</span> Mới</button>
        </div>
      </div>
      <nav aria-label="Lịch sử trò chuyện" className="mt-4">
        <p className="mb-2 text-sm font-medium text-ink-muted">Cuộc trò chuyện</p>
        <div className="max-h-40 space-y-1 overflow-y-auto md:max-h-72">
          {!conversations.length && <p className="py-2 text-base text-ink-muted">Chưa có cuộc trò chuyện</p>}
          {conversations.map(c => <button key={c.conversation_id} type="button" disabled={busy}
            aria-current={conversationId === c.conversation_id ? "true" : undefined}
            onClick={() => switchConversation(c.conversation_id)}
            className={`w-full rounded-lg border px-3 py-3 text-left disabled:opacity-50 ${conversationId === c.conversation_id ? "border-quiet/20 bg-quiet-soft text-quiet" : "border-transparent text-ink hover:bg-paper-raised"}`}>
            <span className="block truncate text-base font-medium" title={c.title}>{c.title}</span>
            <span className="mt-1 block text-sm text-ink-muted">{formatDate(c.updated_at, true)}</span>
          </button>)}
        </div>
      </nav>
      {discussion && <section className="mt-5 border-t border-rule pt-4">
        <p className="text-sm font-medium text-ink-muted">Vấn đề từ báo cáo</p>
        <p className="mt-2 text-base font-semibold leading-relaxed text-ink break-words">{reportText(discussion.title)}</p>
        <details className="mt-2 text-sm text-ink-muted">
          <summary className="cursor-pointer py-2 text-quiet">Nội dung đối chiếu</summary>
          <p className="mt-1 max-h-40 overflow-y-auto whitespace-pre-wrap break-words leading-relaxed">{reportText(discussion.prompt)}</p>
        </details>
        <div className="mt-1 flex flex-wrap gap-x-4">
          <button type="button" className="min-h-11 text-sm font-medium text-quiet hover:underline" disabled={busy} onClick={() => onOpenReport(discussion)}>Về báo cáo ↗</button>
          <button type="button" className="min-h-11 text-sm text-ink-muted hover:underline" disabled={busy} onClick={onClearDiscussion}>Bỏ ngữ cảnh</button>
        </div>
      </section>}
    </aside>
    <div className="flex min-h-0 min-w-0 flex-col">
      <header className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-rule px-5 py-4 sm:px-7">
        <h4 className="text-lg font-semibold text-ink">{messages.length ? active?.title || "Trao đổi" : "Cùng tìm phương án sửa"}</h4>
        <span className="inline-flex items-center gap-2 text-sm text-ink-muted"><span className="h-1.5 w-1.5 rounded-full bg-quiet" aria-hidden="true" />{sides[active?.perspective] || "Trung lập"}</span>
      </header>
      <div ref={scrollRef} className="flex-1 min-h-0 overflow-y-auto px-5 py-5 sm:px-7">
        <div className="w-full space-y-5 text-base leading-relaxed">
        {loading ? <p role="status" className="py-4 text-base text-ink-muted">Đang tải lịch sử…</p> : !messages.length && <div className="max-w-2xl py-5 sm:py-8">
          <p className="text-xl font-semibold leading-snug text-ink">{discussion ? "Bạn muốn điều chỉnh điểm nào?" : "Bạn muốn trao đổi điều khoản nào?"}</p>
          <p className="mt-3 text-base leading-relaxed text-ink-muted">{discussion ? "Nội dung vấn đề đã có trong ô soạn. Chỉnh lại yêu cầu hoặc gửi để bắt đầu đối chiếu." : "Đặt câu hỏi hoặc đưa câu chữ đề xuất. Mình sẽ đối chiếu với hợp đồng và căn cứ pháp luật."}</p>
        </div>}
      {messages.map((m, index) => m.role === "user" ? <div key={index} className="ml-auto max-w-[90%] sm:max-w-[85%] rounded-xl bg-quiet text-white p-3 whitespace-pre-wrap break-words">{m.text}</div> : m.role === "system" ? <div key={index} role="status" className="border-y border-rule py-3 text-sm text-quiet">{m.text} <button className="underline" onClick={() => onOpenReport({ report_id: m.report_id })}>Mở báo cáo mới</button></div> : <article key={index} className="rounded-xl border border-rule bg-paper-raised p-4 space-y-3 min-w-0">
        {m.version_id && <p className="text-xs text-ink-muted">Phiên bản đối chiếu: {m.version_id === versionId ? "bản hiện hành" : m.version_id.slice(0, 8)}</p>}
        {m.report_context?.report_id && <button className="text-xs text-quiet underline" onClick={() => onOpenReport(m.report_context)}>Về mục báo cáo nguồn</button>}
        <ChatAnswer text={m.text} />
        {m.source_clauses?.length > 0 && <p className="text-xs text-ink-muted">Điều hợp đồng đã đối chiếu: {m.source_clauses.join(", ")}</p>}
        {m.legal_sources?.some((source) => source.path) && <details><summary className="cursor-pointer text-sm text-quiet">Đồ thị căn cứ đã trích dẫn</summary><p className="text-xs text-ink-muted my-2">Đồ thị hiển thị tối đa 12 nguồn đã trích. Quan hệ mở rộng phục vụ tra cứu; danh sách nguồn đầy đủ nằm trong câu trả lời.</p><ProvisionGraph paths={sourcePaths(m.legal_sources)} /></details>}
      </article>)}
      {!loading && <ProposalReview key={conversationId} proposals={proposals} contractId={contractId} conversationId={conversationId} provider={provider} busy={busy} setBusy={setBusy} onApplied={applied} />}
      </div>
    </div>
    <footer className="shrink-0 px-5 pb-5 pt-2 sm:px-7">
      <div className="w-full space-y-2">
        {error && <p role="alert" className="text-base text-stamp">{error}</p>}
        {status && <p role="status" className="text-base text-quiet">{status}</p>}
        <div className="rounded-xl border border-rule bg-paper-raised p-2 focus-within:border-quiet focus-within:ring-1 focus-within:ring-quiet/20">
          <textarea aria-label="Nội dung thảo luận" placeholder="Nhập câu hỏi hoặc phương án sửa hợp đồng…"
            className="block w-full min-w-0 resize-y min-h-16 max-h-[20dvh] border-0 bg-transparent px-2 py-2 text-base text-ink leading-relaxed focus-visible:outline-none disabled:opacity-50"
            rows={2} spellCheck={false} value={input} disabled={busy || loading} onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
          <div className="mt-1 flex items-center justify-between gap-3 border-t border-rule/60 pt-2">
            <p className="pl-2 text-sm text-ink-faint">Enter để gửi · Shift + Enter để xuống dòng</p>
            <button type="button" className="inline-flex min-h-11 shrink-0 items-center gap-2 rounded-lg bg-quiet px-4 text-base font-semibold text-white hover:bg-quiet/90 disabled:opacity-50"
              disabled={busy || loading || !input.trim() || !conversationId} onClick={send}>Gửi <span className="material-symbols-outlined !text-[1rem]" aria-hidden="true">arrow_upward</span></button>
          </div>
        </div>
        <p className="text-center text-sm text-ink-faint">Thay đổi chỉ được áp dụng sau khi bạn xem và xác nhận.</p>
      </div>
    </footer>
    </div>
  </div>;
}
