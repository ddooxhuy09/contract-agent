const VN_ZONE = "Asia/Ho_Chi_Minh";

export function contractName(filename) {
  return String(filename || "Hợp đồng").replace(/\.(?:docx?|pdf|txt|png|jpe?g)$/iu, "");
}

export function formatDate(value, withTime = false) {
  if (!value) return "";
  const raw = String(value).trim();
  const day = raw.match(/^(\d{4})-(\d{2})-(\d{2})$/u);
  if (day) {
    const date = new Date(`${raw}T00:00:00Z`);
    return Number.isNaN(date.getTime()) || date.toISOString().slice(0, 10) !== raw
      ? raw : `${day[3]}/${day[2]}/${day[1]}`;
  }
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/u.test(raw)) return formatDisplayText(raw);
  // Stored timestamps without an offset are UTC, like the database's created_at.
  const date = new Date(/(?:Z|[+-]\d{2}:\d{2})$/iu.test(raw) ? raw : `${raw}Z`);
  if (Number.isNaN(date.getTime())) return raw;
  const options = { timeZone: VN_ZONE, day: "2-digit", month: "2-digit", year: "numeric" };
  const dateText = date.toLocaleDateString("vi-VN", options);
  return withTime ? `${dateText}, ${date.toLocaleTimeString("vi-VN", { timeZone: VN_ZONE, hour: "2-digit", minute: "2-digit", hourCycle: "h23" })}` : dateText;
}

export function formatDisplayText(value) {
  // Keep source URLs intact; only their visible labels and surrounding prose change.
  return String(value ?? "").split(/(https?:\/\/[^\s<>"']+)/gu).map(part =>
    /^https?:\/\//u.test(part) ? part : part.replace(
      /\b\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?\b/gu,
      match => formatDate(match, match.includes("T")),
    ),
  ).join("");
}

export function clauseParagraphs(value) {
  return String(value || "").split(/\r?\n|\s+(?=(?:\d+\.\d+\.|\([ivx]+\))\s)/gu).map(s => s.trim()).filter(Boolean);
}
