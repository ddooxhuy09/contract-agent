import { contractName } from "./lib/presentation";
import { paginateReport } from "./lib/reportPagination";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
const STORAGE_KEY = "contractlens_auth";

/** fetch() that reports an unreachable server in Vietnamese instead of the raw "Failed to fetch". */
async function apiFetch(url, init) {
  try {
    return await fetch(url, init);
  } catch (err) {
    if (err instanceof TypeError) {
      throw new Error("Không kết nối được máy chủ. Vui lòng kiểm tra kết nối hoặc thử lại sau ít phút.", { cause: err });
    }
    throw err;
  }
}

async function authHeaders() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    const auth = raw ? JSON.parse(raw) : null;
    const token = auth?.access_token;
    return token ? { Authorization: `Bearer ${token}` } : {};
  } catch {
    return {};
  }
}

async function handleResponse(res) {
  if (!res.ok) {
    if (res.status === 401) {
      // Stale/invalid token: drop it and reload so App falls back to the login screen.
      try {
        localStorage.removeItem(STORAGE_KEY);
      } catch {
        // ignore
      }
      window.location.reload();
    }
    let detail = res.statusText;
    let code;
    try {
      const data = await res.json();
      if (Array.isArray(data.detail)) {
        detail = data.detail.map((item) => {
          if (item?.type === "string_too_long" && item.loc?.includes("question") && Number.isInteger(item.ctx?.max_length)) {
            return `Câu hỏi và trích đoạn đính kèm quá dài (tối đa ${item.ctx.max_length.toLocaleString("vi-VN")} ký tự).`;
          }
          return typeof item?.msg === "string" ? item.msg : "Thông tin gửi lên chưa hợp lệ.";
        }).join("\n") || detail;
      } else if (typeof data.detail === "string") {
        detail = data.detail || detail;
      }
      code = data.code;
    } catch {
      // ignore
    }
    const error = new Error(detail);
    error.code = code;
    throw error;
  }
  return res.json();
}

export async function uploadContract(file) {
  const formData = new FormData();
  formData.append("file", file);
  const res = await apiFetch(`${API_BASE}/api/v1/upload`, {
    method: "POST",
    headers: await authHeaders(),
    body: formData,
  });
  return handleResponse(res);
}

export async function analyzeContract(contractId, provider, force = false, processId) {
  const res = await apiFetch(`${API_BASE}/api/v1/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(await authHeaders()) },
    body: JSON.stringify({ contract_id: contractId, provider, force, process_id: processId }),
  });
  return handleResponse(res);
}

export async function controlAnalysis(contractId, processId, action) {
  const res = await apiFetch(`${API_BASE}/api/v1/analyze/control`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(await authHeaders()) },
    body: JSON.stringify({ contract_id: contractId, process_id: processId, action }),
  });
  return handleResponse(res);
}

export async function listContracts() {
  const res = await apiFetch(`${API_BASE}/api/v1/contracts`, {
    headers: await authHeaders(),
  });
  return handleResponse(res);
}

export async function fetchReportPreview(contractId, kind, reportId, signal) {
  const params = new URLSearchParams({ format: "html", kind });
  if (reportId) params.set("report_id", reportId);
  const res = await apiFetch(`${API_BASE}/api/v1/contracts/${encodeURIComponent(contractId)}/report?${params}`, {
    headers: await authHeaders(), signal,
  });
  if (!res.ok) await handleResponse(res);
  return res.text();
}

/** Print server-rendered HTML through a hidden frame; the browser's print dialog saves it as PDF. */
function printHtml(html) {
  return new Promise((resolve, reject) => {
    const frame = document.createElement("iframe");
    frame.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0";
    frame.srcdoc = html;
    frame.onload = async () => {
      try {
        await paginateReport(frame.contentDocument);
        frame.contentWindow.addEventListener("afterprint", () => frame.remove());
        frame.contentWindow.print();
        resolve();
      } catch (error) { frame.remove(); reject(error); }
    };
    document.body.appendChild(frame);
  });
}

/**
 * Download an analysed contract's report (kind "report": json/md/docx) or the contract with the
 * suggested fixes applied (kind "revised": docx). Format "pdf" opens the print dialog instead.
 */
export async function downloadReport(contractId, format = "json", kind = "report", filename = "Hợp đồng", reportId) {
  const serverFormat = format === "pdf" ? "html" : format;
  const res = await apiFetch(
    `${API_BASE}/api/v1/contracts/${contractId}/report?format=${serverFormat}&kind=${kind}${reportId ? `&report_id=${encodeURIComponent(reportId)}` : ""}`,
    { headers: await authHeaders() },
  );
  if (!res.ok) await handleResponse(res); // throws with the server's message
  if (format === "pdf") return printHtml(await res.text());
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = `${contractName(filename)}-${kind === "working" ? "da-chot" : kind === "revised" ? "de-xuat-chua-duyet" : "bao-cao"}.${format}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

async function legalGraphGet(path, { signal } = {}) {
  const res = await apiFetch(`${API_BASE}/api/v1/legal-graph${path}`, {
    headers: await authHeaders(),
    signal,
  });
  return handleResponse(res);
}

export function fetchLegalRelationNetwork({ limit, offset }, options) {
  return legalGraphGet(`/network?${new URLSearchParams({ limit, offset })}`, options);
}

export function fetchLegalNeighborhood(docId, options) {
  return legalGraphGet(`/nodes/${encodeURIComponent(docId)}/neighborhood`, options);
}

export function fetchProvisionGraph(paths, options) {
  const params = new URLSearchParams();
  paths.forEach((path) => params.append("path", path));
  return legalGraphGet(`/provisions?${params}`, options);
}

export function searchLegalGraph(q, limit, options) {
  return legalGraphGet(`/search?${new URLSearchParams({ q, limit })}`, options);
}

export async function fetchModels() {
  const res = await apiFetch(`${API_BASE}/api/v1/models`);
  return handleResponse(res);
}

export async function chatWithContract(contractId, question, provider) {
  const res = await apiFetch(`${API_BASE}/api/v1/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(await authHeaders()) },
    body: JSON.stringify({ contract_id: contractId, question, provider }),
  });
  return handleResponse(res);
}

export async function streamChat(contractId, question, provider, onEvent, context = {}, signal) {
  const res = await apiFetch(`${API_BASE}/api/v1/chat/stream`, {
    method: "POST", headers: { "Content-Type": "application/json", ...(await authHeaders()) },
    body: JSON.stringify({ contract_id: contractId, question, provider, ...context }), signal,
  });
  if (!res.ok) await handleResponse(res);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let sep;
      while ((sep = buffer.indexOf("\n\n")) !== -1) {
        const frame = buffer.slice(0, sep); buffer = buffer.slice(sep + 2);
        const event = frame.match(/^event:\s*(\S+)/m)?.[1];
        const line = frame.match(/^data:\s*(.+)$/m)?.[1];
        if (!event || !line) continue;
        let data;
        try { data = JSON.parse(line); } catch { continue; }
        if (event === "error") throw new Error(data.message || "Không hoàn tất được câu trả lời.");
        onEvent(event, data);
        if (event === "done") return;
      }
    }
    throw new Error("Kết nối bị ngắt. Tải lại lịch sử trước khi gửi lại.");
  } finally {
    // Transport cleanup must not delay a terminal answer or error.
    try { reader.cancel().catch(() => {}); } catch { /* Preserve the original result. */ }
    reader.releaseLock();
  }
}

export async function fetchChatHistory(contractId, conversationId) {
  const res = await apiFetch(`${API_BASE}/api/v1/chat/${encodeURIComponent(contractId)}/history${conversationId ? `?conversation_id=${encodeURIComponent(conversationId)}` : ""}`, { headers: await authHeaders() });
  return handleResponse(res);
}

async function collaborationApi(contractId, path, body) {
  const res = await apiFetch(`${API_BASE}/api/v1/contracts/${encodeURIComponent(contractId)}/${path}`, {
    method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", ...(await authHeaders()) },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  return handleResponse(res);
}
export const fetchVersions = (id) => collaborationApi(id, "versions");
export async function fetchOriginalContract(id, signal) {
  const res = await apiFetch(`${API_BASE}/api/v1/contracts/${encodeURIComponent(id)}/original?preview=true`, {
    headers: await authHeaders(), signal,
  });
  if (!res.ok) await handleResponse(res);
  return res.blob();
}
export const fetchReportSnapshot = (id, reportId) => collaborationApi(id, `reports/${encodeURIComponent(reportId)}`);
export const fetchConversations = (id) => collaborationApi(id, "conversations");
export const createConversation = (id, perspective) => collaborationApi(id, "conversations", { perspective });
export const reviewProposals = (id, body) => collaborationApi(id, "proposals/review", body);
export const applyProposals = (id, body) => collaborationApi(id, "proposals/apply", body);

export async function fetchChatImageLimits() {
  return handleResponse(await apiFetch(`${API_BASE}/api/v1/chat/image-limits`, { headers: await authHeaders() }));
}

export async function deleteContract(id) {
  return handleResponse(await apiFetch(`${API_BASE}/api/v1/contracts/${encodeURIComponent(id)}`, { method: "DELETE", headers: await authHeaders() }));
}

export async function deleteConversation(id, conversationId) {
  return handleResponse(await apiFetch(`${API_BASE}/api/v1/contracts/${encodeURIComponent(id)}/conversations/${encodeURIComponent(conversationId)}`, { method: "DELETE", headers: await authHeaders() }));
}
