/** Normalize + parse risk payloads for Legal Consultant Report UI. */
import { formatDisplayText } from "./presentation.js";

export function completenessNotes(risks, items) {
  const key = text => cleanText(text).replace(/\s+/g, " ").replace(/[.;]+$/, "").toLocaleLowerCase("vi");
  const displayed = new Set(items.flatMap(item => [
    ...(item.con_thieu || []), ...(item.can_xac_minh || []), ...(item.da_co || []),
    item.note || item.ghi_chu || "",
  ]).filter(Boolean).map(key));
  const views = risks.map(risk => normalizeRiskView(risk));
  const remaining = field => {
    const seen = new Set(displayed);
    return views.flatMap(view => view[field]).filter(text => {
      const value = key(text);
      if (!value || seen.has(value)) return false;
      seen.add(value);
      return true;
    });
  };
  return { impact: remaining("impact"), actions: remaining("actions") };
}

export function severityLabel(severity) {
  if (severity === "critical") return "Nghiêm trọng";
  if (severity === "warning") return "Cần chú ý";
  if (severity === "info") return "Góp ý";
  return "Ổn";
}

/** Count the independent findings and extra reasons shown inside an actionable card. */
export function countRiskProblems(risks) {
  return risks.filter(risk => ["critical", "warning"].includes(risk.severity)).reduce((total, risk) => {
    const view = normalizeRiskView(risk);
    const reasons = [...new Set(view.reasons.filter(reason => reason !== view.title))];
    if (!view.findings.length) return total + Math.max(1, reasons.length);
    const findings = view.findings.filter(finding => ["critical", "warning"].includes(finding.severity || risk.severity));
    const extra = reasons.filter(reason => !view.findings.some(finding => finding.description === reason));
    return total + findings.length + extra.length;
  }, 0);
}

export function cleanText(s) {
  return formatDisplayText(s || "")
    .replace(/\*\*(.+?)\*\*/g, "$1")
    .replace(/__(.+?)__/g, "$1")
    .replace(/^[-•*]+\s+/, "")
    .replace(/^\d+[.)]\s+/, "")
    .trim();
}

/** Strip internal chunk_ref / DB ids from legal_basis strings. */
export function formatLegalBasis(raw) {
  const text = formatDisplayText(raw || "").trim();
  if (!text) return null;

  let s = text.replace(/\[\s*([^\]|]+?)\s*\|\s*[^\]]+\]/g, (_, doc) => doc.trim());
  s = s.replace(/\b\d{3,}:[A-Za-z0-9.]+/g, "");
  s = s
    .replace(/\s*[|]\s*/g, " ")
    .replace(/\s{2,}/g, " ")
    .replace(/\s+([,.;:])/g, "$1")
    .replace(/:\s*:/g, ":")
    .trim();
  return s || null;
}

const LABEL_RE =
  /^(Kết\s*luận|Vi\s*phạm\s*pháp\s*luật|Lý\s*do|Rủi\s*ro(?:\s*hợp\s*đồng)?|Khuyến\s*nghị)\s*:\s*(.*)$/i;

function isDraftLabel(cleaned) {
  return /^(Đề xuất câu thay thế|Đề xuất sửa(?: điều khoản)?|Câu thay thế(?: đề xuất)?)\s*:?\s*$/i.test(
    cleaned,
  );
}

export function parseIssue(issue) {
  const text = (issue || "").trim();
  if (!text) {
    return { conclusion: "Chưa có mô tả vấn đề.", reasons: [] };
  }

  const lines = text
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean)
    .map((l) => l.replace(/^[-•*]+\s+/, "").trim());

  let conclusion = "";
  const reasons = [];
  let mode = "start";

  for (const line of lines) {
    const labeled = line.match(LABEL_RE);
    if (labeled) {
      const label = labeled[1].toLowerCase().replace(/\s+/g, " ");
      const rest = labeled[2].trim();
      if (/kết luận|vi phạm/.test(label)) {
        if (!conclusion && rest) conclusion = rest;
        else if (rest) reasons.push(rest);
        mode = "after-conclusion";
      } else if (/lý do|rủi ro/.test(label)) {
        mode = "reasons";
        if (rest) reasons.push(rest);
      }
      continue;
    }

    if (/^Lý\s*do\s*:?\s*$/i.test(line)) {
      mode = "reasons";
      continue;
    }

    if (!conclusion && mode === "start") {
      conclusion = line;
      mode = "after-conclusion";
      continue;
    }

    reasons.push(line);
  }

  if (!conclusion) conclusion = lines[0] || "";

  const cleanConclusion = cleanText(conclusion);
  const cleanReasons = reasons
    .map(cleanText)
    .filter(Boolean)
    .filter((r) => r !== cleanConclusion);

  return {
    conclusion: cleanConclusion || "Chưa có mô tả vấn đề.",
    reasons: cleanReasons,
  };
}

export function parseRecommendation(recommendation) {
  const text = (recommendation || "").trim();
  if (!text) {
    return { sections: [], draft: null };
  }

  // Bản sửa đề xuất chỉ nằm ở cuối chuỗi («…»); «…» giữa câu là trích dẫn tên văn bản, không phải bản sửa.
  const draftMatch = text.match(/«([^»]+)»\s*$/);
  const draft = draftMatch ? draftMatch[1].trim() : null;
  const withoutDraft = draft ? text.slice(0, draftMatch.index).trim() : text;

  const lines = withoutDraft
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);

  const sections = [];
  let current = { title: null, items: [] };

  const flush = () => {
    if (current.title || current.items.length) {
      sections.push(current);
      current = { title: null, items: [] };
    }
  };

  for (const line of lines) {
    let raw = line.replace(/^[-•*]+\s+/, "").replace(/^\d+[.)]\s+/, "").trim();
    const cleaned = cleanText(raw);
    if (!cleaned || isDraftLabel(cleaned)) continue;

    const isHeading =
      (/^Đối với\b/i.test(cleaned) || /^Về\b/i.test(cleaned)) && cleaned.length < 140;

    if (
      isHeading ||
      (/:\s*$/.test(cleaned) && cleaned.length < 100 && !/[.!?…]/.test(cleaned.slice(0, -1)))
    ) {
      flush();
      current.title = cleaned.replace(/:$/, "");
      continue;
    }
    current.items.push(cleaned);
  }
  flush();

  const pruned = sections.filter((s) => s.items.length > 0);

  if (!pruned.length && withoutDraft) {
    const fallback = cleanText(withoutDraft.replace(/«[^»]+»/g, ""));
    if (fallback && !isDraftLabel(fallback)) {
      pruned.push({ title: null, items: [fallback] });
    }
  }

  return { sections: pruned, draft };
}

function deriveTopics(reasons, conclusion) {
  const src = [...reasons, conclusion].join(" ").toLowerCase();
  const catalog = [
    { topic: "Làm thêm giờ", keys: ["làm thêm", "overtime", "thêm giờ"] },
    { topic: "Tiền lương OT", keys: ["lương làm thêm", "tiền lương", "ot", "overtime pay"] },
    { topic: "Giới hạn OT", keys: ["giới hạn", "không quá", "vượt quá"] },
    { topic: "Bảo hiểm", keys: ["bảo hiểm", "bhxh", "bhyt"] },
    { topic: "Chấm dứt HĐLĐ", keys: ["chấm dứt", "sa thải", "đơn phương"] },
    { topic: "Thai sản / kết hôn", keys: ["mang thai", "thai sản", "kết hôn"] },
    { topic: "Kỷ luật / phạt tiền", keys: ["kỷ luật", "phạt tiền", "khấu trừ"] },
    { topic: "Tranh chấp", keys: ["tranh chấp", "tòa án", "trọng tài"] },
  ];
  const hit = catalog.filter((c) => c.keys.some((k) => src.includes(k))).map((c) => c.topic);
  return hit.slice(0, 5);
}

/**
 * Unified view-model for IssueCard — works with new structured risks and legacy text.
 */
export function normalizeRiskView(risk, clauseFallback) {
  const parsedIssue = parseIssue(risk.issue);
  const parsedRec = parseRecommendation(risk.recommendation);

  const suppliedTitle = risk.title && formatDisplayText(risk.title).trim();
  const findingTitles = (risk.findings || []).map(finding => cleanText(finding.title)).filter(Boolean);
  const title = suppliedTitle && /(?:…|\.{3})$/u.test(suppliedTitle) && findingTitles.length
    ? findingTitles.join(" · ")
    : suppliedTitle || parsedIssue.conclusion || "Vấn đề cần xử lý";

  const description = parsedIssue.conclusion;

  const reasons =
    (Array.isArray(risk.reasons) && risk.reasons.length
      ? risk.reasons.map(cleanText).filter(Boolean)
      : null) || parsedIssue.reasons;

  const summaryTopics =
    (Array.isArray(risk.summary_topics) && risk.summary_topics.length
      ? risk.summary_topics.map(cleanText).filter(Boolean)
      : null) || deriveTopics(reasons, description);

  const impact = Array.isArray(risk.impact)
    ? risk.impact.map(cleanText).filter(Boolean)
    : [];

  let citations = [];
  if (Array.isArray(risk.legal_citations) && risk.legal_citations.length) {
    // Structured from backend/LLM only — never re-split titles on / or -
    citations = risk.legal_citations
      .map((c) => {
        const title = cleanText(c.title || c.label || "");
        const summary =
          cleanText(c.summary || "") ||
          (Array.isArray(c.points) ? c.points.map(cleanText).filter(Boolean).join(" ") : "");
        return title
          ? {
              title,
              summary,
              docNumber: cleanText(c.doc_number || "") || null,
              location: cleanText(c.location || "") || null,
              article: cleanText(c.article || "") || null,
              clause: cleanText(c.clause || "") || null,
              point: cleanText(c.point || "") || null,
              quote: c.quote ? formatDisplayText(c.quote).trim() : null,
              sourceUrl: c.source_url || c.url || null,
              deepLink: c.deep_link || null,
              sourceElementId: c.source_element_id || null,
              status: formatCitationStatus(c.status || c.eff_flag || "") || null,
              evidencePath: c.evidence_path || c.path || null,
            }
          : null;
      })
      .filter(Boolean);
  } else if (risk.legal_basis) {
    // Legacy blob: show as one intact block (no client-side doc-number parsing)
    const text = formatLegalBasis(risk.legal_basis);
    if (text) {
      citations = [
        {
          title: "Căn cứ pháp lý",
          summary: text,
          docNumber: null,
          location: null,
          quote: null,
          sourceUrl: null,
          deepLink: null,
          status: null,
        },
      ];
    }
  }

  const actionsFromStruct = Array.isArray(risk.actions)
    ? risk.actions.map(cleanText).filter(Boolean)
    : [];
  const actionsFromRec = parsedRec.sections.flatMap((s) => s.items);
  const actions = actionsFromStruct.length ? actionsFromStruct : actionsFromRec;

  const revisedClause =
    (risk.revised_clause && formatDisplayText(risk.revised_clause).trim()) ||
    (parsedRec.draft && formatDisplayText(parsedRec.draft)) ||
    null;

  const originalClause =
    (risk.original_clause && formatDisplayText(risk.original_clause).trim()) ||
    (clauseFallback?.text && formatDisplayText(clauseFallback.text).trim()) ||
    (clauseFallback?.summary && formatDisplayText(clauseFallback.summary).trim()) ||
    null;

  let confidence = null;
  if (typeof risk.confidence === "number" && !Number.isNaN(risk.confidence)) {
    confidence = risk.confidence > 1 ? risk.confidence / 100 : risk.confidence;
    confidence = Math.max(0, Math.min(1, confidence));
  }

  return {
    title,
    description,
    summaryTopics,
    reasons,
    impact,
    citations,
    actions,
    originalClause,
    revisedClause,
    confidence,
    findings: (risk.findings || []).map((finding) => ({
      ...normalizeRiskView({
        title: finding.title,
        issue: finding.reason,
        original_clause: finding.violated_text,
        legal_citations: finding.legal_citations,
      }),
      key: finding.key,
      severity: finding.severity,
    })),
  };
}

/**
 * Word-level diff of a clause and its rewrite (LCS over words, punctuation-insensitive).
 * Returns runs [{t: "same" | "del" | "add", v}] in reading order, each run with its trailing spaces.
 */
export function diffWords(original, revised) {
  const a = String(original || "").split(/(?<=\s)(?=\S)/);
  const b = String(revised || "").split(/(?<=\s)(?=\S)/);
  if (!b.join("").trim()) return [];
  const key = (w) => w.trim().toLowerCase().replace(/[«»"“”'‘’.,;:!?()]/g, "");
  // shortcut: O(n·m) table, fine for one clause (a few hundred words); switch to Myers if clauses grow past ~2k words.
  const n = a.length;
  const m = b.length;
  const lcs = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--)
    for (let j = m - 1; j >= 0; j--)
      lcs[i][j] = key(a[i]) === key(b[j]) ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
  const runs = [];
  const push = (t, v) => (runs.at(-1)?.t === t ? (runs.at(-1).v += v) : runs.push({ t, v }));
  let i = 0;
  let j = 0;
  while (i < n || j < m) {
    if (i < n && j < m && key(a[i]) === key(b[j])) {
      push("same", b[j]);
      i++;
      j++;
    } else if (i < n && (j === m || lcs[i + 1][j] >= lcs[i][j + 1])) {
      push("del", a[i++]); // removed words read before their replacement
    } else {
      push("add", b[j++]);
    }
  }
  return runs;
}

export function sortRisks(risks) {
  const rank = { critical: 0, warning: 1, info: 2, ok: 3 };
  return [...(risks || [])].sort((a, b) => {
    const sr = (rank[a.severity] ?? 9) - (rank[b.severity] ?? 9);
    if (sr !== 0) return sr;
    const na = parseInt(String(a.clause_ref || "").replace(/\D/g, ""), 10) || 0;
    const nb = parseInt(String(b.clause_ref || "").replace(/\D/g, ""), 10) || 0;
    return na - nb;
  });
}

/** Status labels from effectivity check — keep verified wording; soften legacy VBPL. */
export function formatCitationStatus(raw) {
  const s = cleanText(raw);
  if (!s) return null;
  const low = s.toLowerCase();
  // Already verified by backend — pass through
  if (low.includes("đã đối chiếu") || low.includes("chưa đối chiếu")) {
    return s;
  }
  if (low.includes("hết hiệu lực") && !low.includes("một phần") && !low.includes("áp dụng")) {
    return "Hết hiệu lực";
  }
  if (low.includes("chưa có hiệu lực") || low.includes("chưa hiệu lực")) {
    return "Chưa có hiệu lực";
  }
  if (
    low.includes("còn hiệu lực") ||
    low.includes("còn áp dụng") ||
    low.includes("một phần") ||
    low.includes("đang có hiệu lực")
  ) {
    return "Còn hiệu lực";
  }
  return s.length > 80 ? s.slice(0, 77) + "…" : s;
}

/** Use supplied coordinates only; a full-article quote does not identify a cited clause. */
export function citationHeading(cite) {
  const reference = [cite.location, cite.title].filter(Boolean).join(" · ");
  const coordinates = [["point", "điểm", /điểm\s+(?:dd|[a-zđ])/iu],
    ["clause", "khoản", /khoản\s+\d+[a-zđ]?/iu],
    ["article", "Điều", /Điều\s+\d+[a-zđ]?/iu]]
    .map(([field, label, pattern]) => {
      const value = cite[field]?.trim() || reference.match(pattern)?.[0];
      const raw = value?.replace(new RegExp(`^${label}\\s+`, "iu"), "");
      return raw ? `${label} ${field === "point" && raw.toLowerCase() === "dd" ? "đ" : raw}` : null;
    }).filter(Boolean).join(" ");
  if (!coordinates) return cite.title;
  const number = cite.docNumber || reference.match(/\d+\/\d{4}\/[\p{L}\p{N}-]+/u)?.[0];
  const name = !number && cite.title?.replace(/(?:Điều|Khoản)\s+\d+[a-zđ]?|Điểm\s+[a-zđ]/giu, "").replace(/^[\s·—>|,;:-]+|[\s·—>|,;:-]+$/gu, "");
  const heading = [coordinates, number ? `văn bản số ${number}` : name].filter(Boolean).join(" ");
  return heading.charAt(0).toLocaleUpperCase("vi") + heading.slice(1);
}

/** Upgrade saved anchor-only citations without changing links already built from full source text. */
export function citationHref(cite) {
  const href = cite.deepLink || cite.sourceUrl;
  if (!href) return null;
  let url;
  try { url = new URL(href); } catch { return null; }
  if (!["http:", "https:"].includes(url.protocol)) return null;
  if (url.hash.includes(":~:text=") || !cite.quote || !cite.evidencePath) return url.href;
  const lines = cite.quote.replace(/\s*…\s*$/u, "").split(/\r?\n/u)
    .map(line => line.replace(/^\s*#+\s*/u, "").replace(/\*\*/gu, "").trim()).filter(Boolean);
  if (!lines.length) return url.href;
  const encode = text => encodeURIComponent(text).replace(/-/gu, "%2D");
  const start = lines[0].length > 80 ? lines[0].slice(0, 80).replace(/\s+\S*$/u, "") : lines[0];
  const last = lines.at(-1);
  const end = last.length > 80 ? last.slice(-80).replace(/^\S*\s/u, "") : last;
  const selector = lines.length === 1 && lines[0].length <= 180 ? encode(lines[0]) : `${encode(start)},${encode(end)}`;
  if (!url.hash && cite.sourceElementId) url.hash = encodeURIComponent(cite.sourceElementId);
  url.hash += `:~:text=${selector}`;
  if (url.hostname === "vbpl.vn" || url.hostname.endsWith(".vbpl.vn")) url.searchParams.set("tabs", "toan-van");
  return url.href;
}

/** Pick one body for a cite — never render summary and quote when they're the same. */
export function citationBody(cite) {
  const quote = (cite?.quote || "").trim();
  const summary = (cite?.summary || "").trim();
  if (quote && summary) {
    const norm = (t) => t.replace(/\s+/g, " ").trim().toLowerCase();
    if (
      norm(quote) === norm(summary) ||
      norm(quote).includes(norm(summary)) ||
      norm(summary).includes(norm(quote))
    ) {
      return { text: quote, kind: cite?.evidencePath ? "verbatim" : "gist" };
    }
    return { text: quote, kind: "verbatim", gist: summary };
  }
  if (quote) return { text: quote, kind: cite?.evidencePath ? "verbatim" : "gist" };
  if (summary) return { text: summary, kind: "gist" };
  return { text: null, kind: null };
}

/**
 * Drop duplicate cards. Prefer one card per Điều when both are critical
 * (backend already merges red-flags); otherwise same clause + topic.
 */
export function dedupeRisks(risks) {
  const seen = new Set();
  const out = [];
  for (const r of sortRisks(risks)) {
    const clause = String(r.clause_ref || "").replace(/\s+/g, " ").trim().toLowerCase();
    // Prefer keeping the richer card (more reasons / revised_clause)
    const topic =
      (Array.isArray(r.summary_topics) && r.summary_topics[0]) ||
      r.title ||
      (r.issue || "").slice(0, 48);
    const key =
      r.severity === "critical" && clause
        ? `clause-critical::${clause}`
        : `${clause}::${String(topic).trim().toLowerCase()}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(r);
  }
  return out;
}

export function riskKey(risk, idx) {
  if (risk.item_id) return risk.item_id;
  return `${risk.clause_ref || "clause"}-${risk.severity || "x"}-${idx}`;
}

/** Only the whole-contract completeness summary overlaps the required-content checklist. */
export function isCompletenessSummary(risk) {
  return risk.clause_ref === "Hợp đồng (toàn văn)" && risk.severity === "warning"
    && (risk.summary_topics || []).some(topic => ["Thiếu nội dung bắt buộc", "Cần xác minh nội dung bắt buộc"].includes(topic));
}

export function isOptionalAddition(risk) {
  if (risk.severity !== "info" || (risk.finding_type && risk.finding_type !== "gop_y")) return false;
  return normalizeRiskView(risk).actions.some(action => /^(?:bổ sung|thêm)\s+/iu.test(action)
    && !/^(?:bổ sung|thêm)\s+(?:không\b|là không\b)/iu.test(action));
}

/** Assign numbers before filtering or moving optional additions to their section. */
export function numberReportRisks(risks) {
  const counts = { critical: 0, warning: 0, info: 0 };
  return dedupeRisks(risks.filter(risk => risk.clause_ref !== "Văn bản pháp luật áp dụng" && risk.severity in counts))
    .map((risk, index) => ({ ...risk, key: riskKey(risk, index), number: ++counts[risk.severity], optionalAddition: isOptionalAddition(risk) }));
}

/** A checklist point may use its exact source or a verified broader source, never a sibling point. */
export function requiredCitations(item, citations) {
  if (item.legal_citations?.length) return normalizeRiskView(item).citations;
  const ref = item.can_cu || "";
  const article = ref.match(/Điều\s+(\d+[a-zđ]?)/iu)?.[1];
  const clause = ref.match(/khoản\s+(\d+[a-zđ]?)/iu)?.[1];
  const point = ref.match(/điểm\s+(dd|[a-zđ])/iu)?.[1]?.toLowerCase().replace(/^dd$/u, "đ");
  if (!article) return [];
  return citations.filter(cite => {
    const text = [cite.article, cite.clause, cite.point, cite.location, cite.title].filter(Boolean).join(" ");
    const at = text.match(/Điều\s+(\d+[a-zđ]?)/iu)?.[1];
    const cl = text.match(/khoản\s+(\d+[a-zđ]?)/iu)?.[1];
    const pt = text.match(/điểm\s+(dd|[a-zđ])/iu)?.[1]?.toLowerCase().replace(/^dd$/u, "đ");
    return at === article && (!cl || cl === clause) && (!pt || pt === point);
  });
}
