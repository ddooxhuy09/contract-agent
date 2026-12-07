const VN_ZONE = "Asia/Ho_Chi_Minh";

// Explanatory prose only; keep contract quotations, proposed wording and legal sources intact.
export function reportText(value) {
  const terms = { NLĐ: "người lao động", NSDLĐ: "người sử dụng lao động", HĐLĐ: "hợp đồng lao động", BLLĐ: "Bộ luật Lao động", BHXH: "bảo hiểm xã hội", BHYT: "bảo hiểm y tế", BHTN: "bảo hiểm thất nghiệp", CCCD: "căn cước công dân", CMND: "chứng minh nhân dân", OT: "làm thêm giờ" };
  return formatDisplayText(value)
    .replaceAll("Đối chiếu bản gốc đối với trường chỉ còn token che trước khi kết luận thiếu hoặc bổ sung.", "Kiểm tra lại hợp đồng gốc với các thông tin đã được che trước khi xác nhận thiếu hoặc bổ sung.")
    .replaceAll("Đã có cách xưng hô ông/bà nhưng chưa ghi rõ giới tính; cần xác nhận, không suy đoán từ xưng hô.", "Hợp đồng mới ghi cách xưng hô “ông/bà”, chưa ghi rõ giới tính. Bạn cần xác nhận và bổ sung mục giới tính.")
    .replaceAll("Đã xác nhận có giá trị trong văn bản gốc; khi gửi LLM được che PII:", "Các thông tin cá nhân nhạy cảm sau đã có trong hợp đồng và được che trước khi gửi cho AI phân tích để bảo vệ thông tin của bạn:")
    .replaceAll("Có token che dữ liệu nhưng chưa có giá trị gốc để xác minh:", "Các thông tin sau đã được che nên cần đối chiếu lại với hợp đồng gốc:")
    .replaceAll("Không kết luận các mục này thiếu hoàn toàn.", "Chưa thể xác nhận các thông tin này đã được ghi đầy đủ; không kết luận là hợp đồng bị thiếu.")
    .replaceAll("Cơ sở kiểm tra: đối chiếu trực tiếp giá trị trong văn bản gốc trước khi che PII; trường chỉ có token che được đánh dấu cần xác minh, không coi là thiếu hoàn toàn.", "Thông tin được kiểm tra trực tiếp trên hợp đồng gốc trước khi che để bảo vệ thông tin cá nhân. Nếu thông tin đã được che và chưa thể kiểm tra bản gốc, bạn sẽ được nhắc đối chiếu lại, thay vì báo là hợp đồng bị thiếu.")
    .split(/(https?:\/\/[^\s<>"']+)/gu).map(part =>
    /^https?:\/\//u.test(part) ? part : part.replace(
      /(?<![\p{L}\p{N}_])(NSDLĐ|NLĐ|HĐLĐ|BLLĐ|BHXH|BHYT|BHTN|CCCD|CMND|(?:làm\s+)?OT)(?![\p{L}\p{N}_])/gu,
      term => terms[term] || "làm thêm giờ",
    ),
  ).join("");
}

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

export function conversationTitle(value) {
  const title = String(value || '').replace(/\s+/gu, ' ').trim()
    .replace(/^Tôi muốn thảo luận và tìm phương án sửa cho\s+/iu, '') || 'Phiên thảo luận';
  if (title.length <= 64) return title;
  const shortened = title.slice(0, 63).replace(/\s+\S*$/u, '').trimEnd();
  return shortened + '…';
}
