// Measure the same fixed A4 sheets that the browser prints; never estimate page numbers.
export async function paginateReport(doc) {
  if (!doc.body.classList.contains('report') || doc.body.dataset.paginated) return;
  await doc.fonts.ready;
  const original = [...doc.body.childNodes];
  const blocks = [...doc.body.children];
  const style = doc.createElement('style');
  style.textContent = `
    @page report { size: A4; margin: 0; @bottom-right { content: none; } }
    body.report { width: 210mm; max-width: none !important; padding: 0 !important; margin: 0 auto; }
    .report .report-page { position: relative; box-sizing: border-box; width: 210mm; height: 297mm; padding: 20mm 20mm 20mm 30mm; background: white; display: flow-root; }
    .report .report-page-content { height: 257mm; display: flow-root; }
    .report .report-page-footer { position: absolute; bottom: 10mm; right: 20mm; margin: 0; font: 13pt/1.3 "Times New Roman", serif; }
    .report .report-section, .report .report-toc { break-before: auto; break-after: auto; }
    .report .report-toc a { display: flex; justify-content: space-between; gap: 5mm; }
    .report .toc-page { flex: 0 0 15mm; text-align: right; }
    @media screen { .report .report-page { margin-bottom: 5mm; outline: 1px solid #ddd; } }
    @media print { .report .report-page { margin: 0; break-after: page; } .report .report-page:last-child { break-after: auto; } }
  `;
  doc.head.append(style);
  doc.body.replaceChildren();
  const pages = [];
  let content;
  const newPage = () => {
    const page = doc.createElement('div');
    page.className = 'report-page';
    content = doc.createElement('div');
    content.className = 'report-page-content';
    page.append(content);
    doc.body.append(page);
    pages.push(page);
  };
  const fits = () => {
    const bounds = content.getBoundingClientRect();
    const last = content.lastElementChild;
    if (!last) return true;
    const bottom = last.getBoundingClientRect().bottom + parseFloat(doc.defaultView.getComputedStyle(last).marginBottom || 0);
    return bottom <= bounds.bottom + 0.1 && content.scrollHeight <= Math.ceil(bounds.height) + 1;
  };
  const tryAppend = nodes => {
    content.append(...nodes);
    if (fits()) return true;
    nodes.forEach(node => node.remove());
    return false;
  };
  const keepNext = node => node.matches('h1,h2,h3,h4,.label') ||
    /^(Mức độ:|Căn cứ của nhóm điều khoản:)/.test(node.textContent);
  const slice = (node, start, end) => {
    const copy = node.cloneNode(false);
    if (start) copy.removeAttribute('id');
    const walker = doc.createTreeWalker(node, 4);
    const range = doc.createRange();
    let textNode, offset = 0, started = false;
    while ((textNode = walker.nextNode())) {
      const length = textNode.textContent.length;
      if (!started && start <= offset + length) {
        range.setStart(textNode, start - offset);
        started = true;
      }
      if (started && end <= offset + length) {
        range.setEnd(textNode, end - offset);
        break;
      }
      offset += length;
    }
    copy.append(range.cloneContents());
    return copy;
  };
  const appendText = node => {
    const text = node.textContent;
    const boundaries = [...text.matchAll(/\S+\s*/gu)].map(match => match.index + match[0].length);
    let start = 0;
    while (start < text.length) {
      const rest = slice(node, start, text.length);
      if (tryAppend([rest])) break;
      let low = 0, high = boundaries.length - 1, best = start;
      while (low <= high) {
        const mid = (low + high) >> 1, end = boundaries[mid];
        if (end <= start) { low = mid + 1; continue; }
        const part = slice(node, start, end);
        if (tryAppend([part])) {
          part.remove();
          best = end;
          low = mid + 1;
        } else high = mid - 1;
      }
      if (best === start) {
        if (!content.children.length) throw new Error('Có đoạn văn quá dài để dàn trong trang A4. Vui lòng tải Word để kiểm tra.');
        newPage();
        continue;
      }
      content.append(slice(node, start, best));
      start = best;
      newPage();
    }
  };
  const appendTable = table => {
    // shortcut: rows taller than A4 use Word; add cell fragmentation if such reports become common.
    let current, tbody;
    const startTable = () => {
      current = table.cloneNode(false);
      if (table.tHead) current.append(table.tHead.cloneNode(true));
      tbody = doc.createElement('tbody');
      current.append(tbody);
      content.append(current);
    };
    startTable();
    const rows = [...table.tBodies].flatMap(body => [...body.rows]);
    for (const row of rows) {
      const copy = row.cloneNode(true);
      tbody.append(copy);
      if (fits()) continue;
      copy.remove();
      if (!tbody.children.length) current.remove();
      if (!content.children.length) throw new Error('Một hàng bảng dài hơn trang A4. Vui lòng tải Word để kiểm tra.');
      newPage();
      startTable();
      tbody.append(copy);
      if (!fits()) throw new Error('Một hàng bảng dài hơn trang A4. Vui lòng tải Word để kiểm tra.');
    }
  };
  try {
    newPage();
    for (let i = 0; i < blocks.length; i++) {
      const block = blocks[i];
      if (block.matches('.report-section') && content.children.length) newPage();
      if (block.matches('table')) { appendTable(block); continue; }
      const group = [block];
      while (keepNext(group.at(-1)) && i + 1 < blocks.length && !blocks[i + 1].matches('table,.report-section,.report-toc')) {
        group.push(blocks[++i]);
      }
      let copies = group.map(node => node.cloneNode(true));
      if (!tryAppend(copies)) {
        if (content.children.length) newPage();
        copies = group.map(node => node.cloneNode(true));
        if (!tryAppend(copies)) {
          for (const node of group) appendText(node);
        }
      }
      if (block.matches('.report-toc')) newPage();
    }
    const targets = new Map();
    pages.forEach((page, index) => {
      page.querySelectorAll('[id^="report-section-"]').forEach(node => targets.set(node.id, index + 1));
      const footer = doc.createElement('p');
      footer.className = 'report-page-footer';
      footer.textContent = `Trang ${index + 1} / ${pages.length}`;
      page.append(footer);
    });
    doc.querySelectorAll('.report-toc a').forEach(link => {
      const number = targets.get(link.getAttribute('href').slice(1));
      if (!number) throw new Error('Không xác định được trang trong mục lục. Vui lòng thử lại.');
      let label = link.querySelector('.toc-page');
      if (!label) {
        const title = doc.createElement('span');
        title.textContent = link.textContent;
        link.replaceChildren(title);
        label = doc.createElement('span');
        label.className = 'toc-page';
        link.append(label);
      }
      label.textContent = String(number);
    });
    doc.body.dataset.paginated = 'true';
  } catch (error) {
    doc.body.replaceChildren(...original);
    style.remove();
    throw error;
  }
}
