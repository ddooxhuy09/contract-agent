import { useEffect, useRef, useState } from "react";
import { fetchChatHistory, streamChat } from "../api";
import ChatAnswer from "./ChatAnswer";

function historyToMessages(historyItems) {
  const messages = [];
  for (const item of historyItems) {
    messages.push({ role: "user", text: item.question });
    messages.push({
      role: "assistant",
      text: item.answer,
      sourceClauses: item.source_clauses || [],
      needsClarification: item.needs_clarification,
    });
  }
  return messages;
}

function SourceClauseBadges({ clauses }) {
  if (!clauses?.length) return null;
  return (
    <div className="mt-4 border-t border-rule pt-3">
      <p className="text-[0.75rem] text-ink-muted mb-2">Điều hợp đồng đã đối chiếu</p>
      <div className="flex flex-wrap gap-1.5">
      {clauses.map((c) => (
        <span
          key={c}
          className="inline-flex items-center gap-1 bg-quiet-soft text-quiet px-2 py-0.5 rounded-full text-[0.75rem] font-medium"
        >
          <span className="material-symbols-outlined !text-[0.75rem]">bookmark</span>
          Điều {c}
        </span>
      ))}
      </div>
    </div>
  );
}

function ChatBubble({ message }) {
  const isUser = message.role === "user";

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[90%] sm:max-w-[75%] whitespace-pre-wrap break-words bg-quiet text-white px-4 py-2.5 rounded-2xl rounded-tr-sm text-[0.9375rem] shadow-sm">
          {message.text}
        </div>
      </div>
    );
  }

  const isClarification = message.needsClarification;

  return (
    <div className="flex justify-start">
      <div
        className={`min-w-0 text-[0.9375rem] ${
          isClarification
            ? "chat-clarification max-w-[42rem] px-1 py-1 text-ink"
            : "w-full sm:max-w-[56rem] px-4 py-4 sm:px-5 rounded-xl bg-paper-raised text-ink border border-rule shadow-sm"
        }`}
      >
        {isClarification && (
          <div className="mb-1 text-[0.75rem] font-medium text-ink-muted">
            Cần làm rõ thêm
          </div>
        )}
        <ChatAnswer text={message.text} />
        {!isClarification && message.sourceClauses?.length > 0 && !/\]\(https?:\/\//i.test(message.text) && (
          <p className="mt-4 rounded-lg bg-caution-soft border border-caution/20 p-3 text-[0.8125rem] text-ink-muted">
            Câu trả lời này chưa có liên kết nguồn pháp luật để đối chiếu. Hỏi lại để lấy trích dẫn và nguồn cho lượt trả lời mới.
          </p>
        )}
        {!isClarification && <SourceClauseBadges clauses={message.sourceClauses} />}
      </div>
    </div>
  );
}

export default function ChatTab({ contractId, provider }) {
  const [messages, setMessages] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [sending, setSending] = useState(false);
  const [status, setStatus] = useState(null);
  const [input, setInput] = useState("");
  const [error, setError] = useState(null);
  const scrollRef = useRef(null);

  // Show the history loader again when switching to another contract
  // (state adjusted during render instead of in an effect).
  const [historyFor, setHistoryFor] = useState(contractId);
  if (historyFor !== contractId) {
    setHistoryFor(contractId);
    setLoadingHistory(true);
  }

  useEffect(() => {
    let cancelled = false;
    fetchChatHistory(contractId)
      .then((res) => {
        if (!cancelled) setMessages(historyToMessages(res.messages || []));
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || "Không tải được lịch sử hỏi đáp.");
      })
      .finally(() => {
        if (!cancelled) setLoadingHistory(false);
      });
    return () => {
      cancelled = true;
    };
  }, [contractId]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, sending]);

  const handleSend = async () => {
    const question = input.trim();
    if (!question || sending) return;

    setError(null);
    setInput("");
    setMessages((prev) => [...prev, { role: "user", text: question }]);
    setSending(true);
    setStatus("Đang xử lý...");

    let answer = "";
    let sourceClauses = [];
    let needsClarification = false;

    try {
      await streamChat(contractId, question, provider, (event, data) => {
        if (event === "step") {
          setStatus(data.label || "Đang xử lý...");
        } else if (event === "done") {
          answer = data.answer || "";
          sourceClauses = data.source_clauses || [];
          needsClarification = data.needs_clarification || false;
        }
      });
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: answer,
          sourceClauses,
          needsClarification,
        },
      ]);
    } catch (err) {
      setError(err.message || "Đã xảy ra lỗi khi gửi câu hỏi.");
    } finally {
      setSending(false);
      setStatus(null);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="flex flex-col h-[calc(100vh-8.5rem)] md:h-[calc(100vh-8rem)] max-h-[900px] card overflow-hidden animate-fade-in">
      <div className="px-4 sm:px-5 py-3.5 border-b border-rule">
        <h3 className="section-title">Hỏi đáp về hợp đồng</h3>
        <p className="text-[0.8125rem] text-ink-muted mt-0.5">
          Hỏi về hợp đồng hoặc gửi nội dung sửa đổi để kiểm tra, kèm căn cứ đối chiếu.
        </p>
      </div>

      <div ref={scrollRef} className="flex-1 overflow-y-auto bg-paper/60 px-4 sm:px-5 py-4 space-y-3">
        {loadingHistory ? (
          <p className="text-ink-muted text-center ui-text">Đang tải lịch sử hỏi đáp...</p>
        ) : messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center gap-1.5 px-4">
            <span className="w-12 h-12 rounded-2xl bg-quiet-soft text-quiet flex items-center justify-center"><span className="material-symbols-outlined !text-[1.5rem]">forum</span></span>
            <p className="text-ink-muted max-w-sm ui-text">
              Hỏi về hợp đồng hoặc gửi: “Tôi muốn sửa Điều … thành: … Có đúng luật không?”
            </p>
          </div>
        ) : (
          messages.map((m, idx) => <ChatBubble key={idx} message={m} />)
        )}

        {sending && (
          <div className="flex justify-start">
            <div className="bg-paper-raised border border-rule rounded-2xl rounded-tl-sm px-4 py-2.5 flex items-center gap-2 ui-text text-ink-muted">
              <span className="w-1.5 h-1.5 rounded-full bg-quiet animate-pulse" />
              <span className="w-1.5 h-1.5 rounded-full bg-quiet animate-pulse [animation-delay:150ms]" />
              <span className="w-1.5 h-1.5 rounded-full bg-quiet animate-pulse [animation-delay:300ms]" />
              {status && <span className="text-[0.8125rem]">{status}</span>}
            </div>
          </div>
        )}
      </div>

      {error && <p className="px-4 sm:px-5 text-stamp text-[0.8125rem] font-medium pb-2">{error}</p>}

      <div className="border-t border-rule p-3 sm:p-4 flex items-end gap-2">
        <textarea
          aria-label="Câu hỏi về hợp đồng"
          className="flex-1 resize-none rounded-xl border border-rule bg-paper px-3.5 py-2.5 text-[0.9375rem] text-ink focus:outline-none focus:border-quiet focus:bg-paper-raised max-h-32"
          rows={1}
          placeholder="Nhập câu hỏi..."
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={sending}
        />
        <button
          type="button"
          className="shrink-0 w-11 h-11 rounded-xl bg-quiet text-white shadow-sm flex items-center justify-center hover:bg-quiet/90 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
          onClick={handleSend}
          disabled={sending || !input.trim()}
          aria-label="Gửi"
        >
          <span className="material-symbols-outlined">send</span>
        </button>
      </div>
    </div>
  );
}
