const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/**
 * Locate each of a risk's findings (its quoted `violated_text`) inside `text`, whitespace-tolerant.
 * Returns non-overlapping spans [{start, end, findings}] in text order; `text` must be NFC.
 */
export function locateFindings(text, risk) {
  const found = [];
  for (const finding of Array.isArray(risk?.findings) ? risk.findings : []) {
    const pieces = String(finding?.violated_text || "")
      .normalize("NFC")
      .split(/\s*(?:…|\.\.\.)\s*/) // the analyser joins separate sentences with " … "
      .map((s) => s.trim())
      .filter((s) => s.length > 8);
    for (const piece of pieces) {
      const m = new RegExp(piece.split(/\s+/).map(escapeRe).join("\\s+")).exec(text);
      if (m) found.push({ start: m.index, end: m.index + m[0].length, finding });
    }
  }
  found.sort((a, b) => a.start - b.start || b.end - a.end);
  const spans = [];
  for (const f of found) {
    const last = spans.at(-1);
    if (last && f.start < last.end) {
      last.end = Math.max(last.end, f.end);
      if (!last.findings.includes(f.finding)) last.findings.push(f.finding);
    } else {
      spans.push({ start: f.start, end: f.end, findings: [f.finding] });
    }
  }
  return spans;
}
