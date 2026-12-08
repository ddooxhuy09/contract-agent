const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const sql = fs.readFileSync(path.resolve(__dirname, '../../schema.sql'), 'utf8');
const write = (file, text) => fs.writeFileSync(path.join(__dirname, file), text);

// Split declarations only at the outer level, preserving CHECK expressions and SQL strings.
function declarations(body) {
  let depth = 0, quoted = false, start = 0;
  const result = [];
  for (let i = 0; i < body.length; i++) {
    const c = body[i];
    if (c === "'") {
      if (quoted && body[i + 1] === "'") { i++; continue; }
      quoted = !quoted;
    }
    if (quoted) continue;
    if (c === '(') depth++;
    if (c === ')') depth--;
    if (c === ',' && depth === 0) { result.push(body.slice(start, i).trim()); start = i + 1; }
  }
  result.push(body.slice(start).trim());
  return result;
}
assert.deepEqual(declarations("a TEXT DEFAULT 'x,y', CHECK(a IN ('x,y','z')), b vector(1024)"),
  ["a TEXT DEFAULT 'x,y'", "CHECK(a IN ('x,y','z'))", 'b vector(1024)']);
const tables = [...sql.matchAll(/CREATE TABLE IF NOT EXISTS (\w+) \(([\s\S]*?)\n\);/g)].map(m => {
  const items = declarations(m[2]);
  return {name: m[1], columns: items.filter(s => !/^(?:PRIMARY|UNIQUE|CHECK|CONSTRAINT|FOREIGN)\b/.test(s)), constraints: items.filter(s => /^(?:PRIMARY|UNIQUE|CHECK|CONSTRAINT|FOREIGN)\b/.test(s))};
});
for (const m of sql.matchAll(/ALTER TABLE (\w+) ADD COLUMN IF NOT EXISTS ([^;]+);/g)) {
  const t = tables.find(t => t.name === m[1]);
  const name = m[2].split(/\s/)[0];
  if (t && !t.columns.some(c => c.split(/\s/)[0] === name)) t.columns.push(m[2]);
}
assert.equal(tables.length, 20);
let columnCount = 0, fkCount = 0;
for (const t of tables) {
  t.columns = t.columns.map(raw => {
    const m = raw.match(/^(\w+)\s+([\w]+(?:\([^)]*\))?(?:\[\])?)/);
    assert.ok(m, raw);
    const [,name,type] = m;
    const pk = /PRIMARY KEY/.test(raw) || t.constraints.some(c => /^PRIMARY KEY/.test(c) && new RegExp(`\\b${name}\\b`).test(c));
    const fk = raw.match(/REFERENCES (\w+)\((\w+)\)/);
    columnCount++; if (fk) fkCount++;
    return {name,type,raw,pk,fk,nullable:!pk && !/NOT NULL/.test(raw),unique:/\bUNIQUE\b/.test(raw)};
  });
}
const config = `---
config:
  theme: base
  themeVariables:
    primaryColor: '#ffffff'
    primaryTextColor: '#111111'
    primaryBorderColor: '#333333'
    lineColor: '#333333'
    fontFamily: Arial
    fontSize: 16px
  er:
    minEntityWidth: 260
    minEntityHeight: 80
    entityPadding: 14
    nodeSpacing: 55
    rankSpacing: 85
---
`;
const groups = [
  ['erd-toan-bo', 'ERD toàn bộ cơ sở dữ liệu', tables],
  ['erd-hop-dong', 'ERD tài khoản và hợp đồng', tables.filter(t => !t.name.startsWith('legal_'))],
  ['erd-phap-luat', 'ERD kho văn bản pháp luật', tables.filter(t => t.name.startsWith('legal_'))],
];
for (const [file,title,group] of groups) {
  let body = config + 'erDiagram\n    direction LR\n';
  const names = new Set(group.map(t => t.name));
  let count = 0;
  for (const t of group) {
    body += `    ${t.name} {\n`;
    for (const c of t.columns) {
      const keys = [c.pk && 'PK',c.fk && 'FK',c.unique && 'UK'].filter(Boolean);
      // Mermaid type tokens cannot contain PostgreSQL parentheses or square brackets.
      const type = c.type.replace(/\(([^)]*)\)/g,'_$1').replace('[]','_array');
      body += `        ${type} ${c.name}${keys.length ? ' '+keys.join(',') : ''} "${c.nullable ? 'NULL' : 'NOT NULL'}"\n`;
      count++;
    }
    body += '    }\n';
  }
  for (const t of group) for (const c of t.columns) if (c.fk && names.has(c.fk[1])) {
    // Solid = identifying (FK belongs to PK), dashed = non-identifying.
    body += `    ${c.fk[1]} ${c.nullable ? '|o' : '||'}${c.pk ? '--' : '..'}o{ ${t.name} : "${c.fk[2]} = ${c.name}"\n`;
  }
  assert.equal(count, group.reduce((n,t) => n+t.columns.length,0));
  write(file+'.mmd',body);
}
let doc = `# ERD cơ sở dữ liệu ContractLens\n\nMô hình quan hệ truyền thống bằng ký pháp Crow’s Foot: hình chữ nhật là bảng, mọi cột đều được liệt kê trong bảng. Đối chiếu với schema mã nguồn ngày 08/12/2026: **${tables.length} bảng, ${columnCount} cột, ${fkCount} khóa ngoại**. Không rút gọn chỉ còn khóa.\n\n`;
for (const [file,title] of groups) doc += `- [${title} — SVG](${file}.svg) · [PNG](${file}.png) · [Mermaid](${file}.mmd)\n`;
doc += `\n## Ký pháp\n\n- PK: khóa chính; FK: khóa ngoại; UK: UNIQUE đơn cột. PK,FK trên cùng cột nghĩa là cột vừa tham gia khóa chính vừa là khóa ngoại.\n- NOT NULL / NULL ghi rõ tại từng cột.\n- Đầu cạnh một vạch kép: đúng 1; vòng tròn và vạch: 0..1; vòng tròn và chân quạ: 0..n.\n- Nét liền: quan hệ định danh (FK nằm trong PK con); nét đứt: quan hệ không định danh. Cả hai đều là FK thật trong SQL. Nhãn cạnh ghi cột cha = cột con; tên bảng xác định hai đầu.\n- vector_1024 = vector(1024), VARCHAR_10 = VARCHAR(10), VARCHAR_50 = VARCHAR(50), TEXT_array = TEXT[]. Đây chỉ là cách viết kiểu dữ liệu cho Mermaid.\n\n## Ràng buộc và liên kết cần giải thích\n\n`;
for (const t of tables) if(t.constraints.length) doc += `- **${t.name}**: ${t.constraints.map(c=>'`'+c.replace(/\s+/g,' ')+'`').join('; ')}.\n`;
doc += '\n`uploaded_contracts.current_version_id` và `contract_versions.conversation_id` không khai báo REFERENCES, nên không vẽ thành FK. `legal_path_relations.source_path/target_path`, `parent_path`, `root_path` liên kết bằng ltree do ứng dụng xử lý, không phải FK. Bảng legal_path_relations vẫn hiển thị đầy đủ dù không có cạnh FK.\n\n`contract_revision_chunks` là VIEW UNION ALL của contract_chunks và contract_version_chunks, không phải bảng vật lý nên không tính vào 20 bảng. Các bảng checkpoint/memory do LangGraph tự tạo khi chạy không có DDL trong schema.sql; chưa lấy schema thực tế từ DB triển khai.\n\n## Từ điển cột để đối chiếu\n\n';
for(const t of tables) {
  doc += `### ${t.name}\n\n| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |\n|---|---|---|---|---|\n`;
  for(const c of t.columns) doc += `| ${c.name} | ${c.type} | ${[c.pk&&'PK',c.fk&&'FK',c.unique&&'UK'].filter(Boolean).join(', ')} | ${c.nullable?'Có':'Không'} | \`${c.raw.replace(/\s+/g,' ')}\` |\n`;
  doc += '\n';
}
doc += 'Nguồn: [schema.sql](../../schema.sql). Tái tạo nguồn ERD: `node docs/erd/generate.cjs`. SQL gốc và DB không bị thay đổi.\n';
write('README.md',doc);
console.log(`Verified ${tables.length} tables, ${columnCount} columns, ${fkCount} foreign keys; all three ERDs include every column in their scope.`);
module.exports = { tables };
