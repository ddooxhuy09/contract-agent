export function reportLabels(reports) {
  const versions = [...new Set([...reports].reverse().map(r => r.version_id))];
  const runs = new Map();
  return [...reports].reverse().map(r => {
    const run = (runs.get(r.version_id) || 0) + 1;
    runs.set(r.version_id, run);
    return { ...r, label: `Hợp đồng v${versions.indexOf(r.version_id) + 1} · Phân tích ${run}` };
  }).reverse();
}

export function lineDiff(before = '', after = '') {
  if (before === after) return [];
  const a = before.replace(/\r\n/g, '\n').split('\n');
  const b = after.replace(/\r\n/g, '\n').split('\n');
  let start = 0, endA = a.length, endB = b.length;
  while (start < endA && start < endB && a[start] === b[start]) start++;
  while (endA > start && endB > start && a[endA - 1] === b[endB - 1]) { endA--; endB--; }
  const rows = [];
  const push = (kind, i, j) => rows.push({ kind, text: kind === 'add' ? b[j] : a[i], oldLine: kind === 'add' ? null : i + 1, newLine: kind === 'remove' ? null : j + 1 });
  for (let i = 0; i < start; i++) push('same', i, i);
  const n = endA - start, m = endB - start;
  // shortcut: very large changed blocks use delete/add, upgrade to Myers if finer alignment is needed.
  if (n * m > 1000000) {
    for (let i = start; i < endA; i++) push('remove', i, start);
    for (let j = start; j < endB; j++) push('add', start, j);
  } else {
    const table = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
    for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--)
      table[i][j] = a[start + i] === b[start + j] ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1]);
    let i = 0, j = 0;
    while (i < n || j < m) {
      if (i < n && j < m && a[start + i] === b[start + j]) { push('same', start + i++, start + j++); }
      else if (i < n && (j === m || table[i + 1][j] >= table[i][j + 1])) push('remove', start + i++, start + j);
      else push('add', start + i, start + j++);
    }
  }
  for (let i = endA, j = endB; i < a.length; i++, j++) push('same', i, j);
  return rows;
}

export function riskDiff(before = [], after = []) {
  const key = value => JSON.stringify(value, (k, v) => ['item_id', 'report_id', 'version_id'].includes(k) ? undefined : v);
  const remaining = [...after];
  const removed = before.filter(r => {
    const index = remaining.findIndex(next => key(next) === key(r));
    if (index < 0) return true;
    remaining.splice(index, 1);
    return false;
  });
  return { removed, added: remaining };
}
