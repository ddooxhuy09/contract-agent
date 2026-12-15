// A synchronous gate closes the gap before React commits the busy state.
export function createChatRequestGate() {
  let active = null;
  return {
    begin() {
      if (active) return null;
      active = new AbortController();
      return active;
    },
    owns(controller) { return active === controller && !controller.signal.aborted; },
    finish(controller) { if (active === controller) active = null; },
    invalidate() { active?.abort(); active = null; },
    get pending() { return active !== null; },
  };
}

export function validateChatImages(files, count, limits) {
  if (!limits) throw new Error("Đang tải giới hạn ảnh. Vui lòng chờ.");
  if (count + files.length > limits.max_count) throw new Error(`Mỗi tin nhắn tối đa ${limits.max_count} ảnh.`);
  for (const file of files) {
    if (!limits.mime_types.includes(file.type)) throw new Error("Chỉ nhận ảnh PNG hoặc JPEG.");
    if (!file.size || file.size > limits.max_bytes) throw new Error(`Mỗi ảnh tối đa ${limits.max_bytes / 1024 / 1024} MB.`);
  }
}

export function readChatImage(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve({ name: file.name, data_url: reader.result });
    reader.onerror = () => reject(new Error(`Không đọc được ảnh “${file.name}”.`));
    reader.readAsDataURL(file);
  });
}
