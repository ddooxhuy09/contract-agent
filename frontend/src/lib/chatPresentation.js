import { formatDisplayText } from "./presentation.js";

// shortcut: a flat Markdown subset for legal answers; use a full parser if nested formatting is required.
const SECTION = /^(?:\*\*)?(Kết luận|Căn cứ(?: pháp lý| pháp luật)?|Khuyến nghị|Đề xuất|Lưu ý|Dẫn chứng)(?:\*\*)?\s*:(?:\*\*)?\s*(.*)$/iu;
const ITEM = /^\s*(?:([-*•])|(\d+)[.)])\s+(.+)$/u;

export function safeChatHref(value) {
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? url.href : null;
  } catch {
    return null;
  }
}

export function chatInline(text) {
  text = formatDisplayText(text);
  const pattern = /\*\*([^*\n]+)\*\*|`([^`\n]+)`|\[([^\]\n]+)\]\(([^\s)]+)\)/gu;
  const parts = [];
  let end = 0;
  for (const match of text.matchAll(pattern)) {
    if (match.index > end) parts.push({ type: "text", text: text.slice(end, match.index) });
    if (match[1]) parts.push({ type: "strong", text: match[1] });
    else if (match[2]) parts.push({ type: "code", text: match[2] });
    else parts.push({ type: "link", text: match[3], href: safeChatHref(match[4]) });
    end = match.index + match[0].length;
  }
  if (end < text.length) parts.push({ type: "text", text: text.slice(end) });
  return parts.flatMap(part => {
    if (part.type !== "text") return [part];
    const refs = /(?<![\p{L}\p{N}])(?:Điều|Khoản|Điểm)\s+(?:\d+[a-z]?|\([ivx]+\))(?:\s+(?:khoản|điểm)\s*(?:\d+[a-z]?|\([ivx]+\)|[a-z]))*/giu;
    const output = [];
    let offset = 0;
    for (const match of part.text.matchAll(refs)) {
      if (match.index > offset) output.push({ type: "text", text: part.text.slice(offset, match.index) });
      output.push({ type: "reference", text: match[0] });
      offset = match.index + match[0].length;
    }
    if (offset < part.text.length) output.push({ type: "text", text: part.text.slice(offset) });
    return output;
  });
}

export function chatSections(value) {
  const lines = String(value ?? "").replace(/\r\n?/g, "\n")
    .replace(/\\[ \t]*(?=\n|$)/g, "")
    .replace(/^(\s*)\\([-*#>])/gm, "$1$2").split("\n");
  const sections = [];
  let section = { title: "", blocks: [] };
  const heading = (line) => {
    const markdown = line.match(/^#{1,4}\s+(.+?)\s*#*$/u);
    if (markdown) return [markdown[1].replace(/\*\*/g, ""), ""];
    const legacy = line.match(SECTION);
    return legacy ? [legacy[1], legacy[2]] : null;
  };
  const flush = () => {
    if (section.title || section.blocks.length) sections.push(section);
  };
  for (let i = 0; i < lines.length;) {
    const line = lines[i].trim();
    if (!line) { i++; continue; }
    const title = heading(line);
    if (title) {
      flush();
      section = { title: title[0], blocks: [] };
      if (title[1]) section.blocks.push({ type: "paragraph", text: title[1] });
      i++;
    } else if (line.startsWith("```")) {
      const content = [];
      for (i++; i < lines.length && !lines[i].trim().startsWith("```"); i++) content.push(lines[i]);
      section.blocks.push({ type: "code", text: content.join("\n") });
      if (i < lines.length) i++;
    } else if (line.startsWith(">")) {
      const content = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) content.push(lines[i++].trim().replace(/^>\s?/, ""));
      section.blocks.push({ type: "quote", text: content.join("\n") });
    } else if (ITEM.test(line)) {
      const ordered = Boolean(line.match(ITEM)[2]);
      const items = [];
      while (i < lines.length) {
        const match = lines[i].trim().match(ITEM);
        if (!match || Boolean(match[2]) !== ordered) break;
        items.push({ text: match[3], number: match[2] ? Number(match[2]) : undefined });
        i++;
      }
      section.blocks.push({ type: "list", ordered, items });
    } else {
      const content = [line];
      i++;
      while (i < lines.length && lines[i].trim() && !heading(lines[i].trim())
        && !ITEM.test(lines[i].trim()) && !/^(?:>|```)/.test(lines[i].trim())) content.push(lines[i++].trim());
      section.blocks.push({ type: "paragraph", text: content.join("\n") });
    }
  }
  flush();
  return sections;
}

export function chatSourceCards(blocks) {
  const cards = [];
  for (const block of blocks) {
    if (block.type === "paragraph") {
      const match = block.text.match(/^\*\*Nguồn (\d+) — (.+?)\*\*\s*(.*)$/u);
      if (!match) return null;
      const link = chatInline(match[3]).find(part => part.type === "link" && part.href);
      cards.push({
        sourceNumber: Number(match[1]),
        title: match[2],
        deepLink: link?.href,
        status: null,
        quote: "",
      });
    } else if (block.type === "quote" && cards.length) {
      const card = cards.at(-1);
      card.quote += (card.quote ? "\n\n" : "") + block.text;
    } else return null;
  }
  return cards.length ? cards : null;
}
