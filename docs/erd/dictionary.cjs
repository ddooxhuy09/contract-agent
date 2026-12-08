const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { tables } = require('./generate.cjs');
const common = {
  created_at: 'Thời điểm tạo bản ghi.', updated_at: 'Thời điểm cập nhật bản ghi.',
  contract_id: 'Mã hợp đồng liên quan.', version_id: 'Mã phiên bản văn bản hợp đồng.',
  conversation_id: 'Mã cuộc trò chuyện.',
  full_text: 'Toàn văn nội dung.',
  chunk_index: 'Số thứ tự đoạn trong phạm vi hợp đồng hoặc phiên bản.',
  clause_number: 'Số hoặc nhãn Điều hợp đồng mà đoạn nội dung thuộc về.',
  content: 'Nội dung đoạn hợp đồng.',
  embedding: 'Vector biểu diễn ngữ nghĩa BGE-M3, gồm 1.024 chiều, dùng tìm kiếm tương đồng.',
  eff_from: 'Ngày bắt đầu hiệu lực được lưu trong dữ liệu nguồn.',
  eff_to: 'Mốc kết thúc hiệu lực; tại ngày này nội dung được xem là hết hiệu lực.',
  eff_flag: 'Nhãn diễn giải tình trạng hiệu lực.',
  status_flag: 'Mã nhóm tình trạng hiệu lực (0–5), dùng kiểm tra và lọc nguồn.',
  parent_path: 'Đường dẫn ltree của nút cha; không có ràng buộc khóa ngoại.',
  path: 'Đường dẫn cấu trúc ltree.',
};
const meanings = {
  users: {id:'Mã định danh tài khoản người dùng.',email:'Địa chỉ email đăng ký và đăng nhập.',password_hash:'Mật khẩu đã băm; không lưu mật khẩu dạng rõ.'},
  uploaded_contracts: {contract_id:'Mã định danh hợp đồng tải lên.',user_id:'Tài khoản sở hữu hợp đồng.',filename:'Tên file hợp đồng tải lên.',file_type:'Loại file hợp đồng.',storage_key:'Khóa hoặc đường dẫn lưu file gốc.',full_text:'Toàn văn bản hợp đồng gốc sau trích xuất/OCR.',status:'Trạng thái xử lý hợp đồng; mặc định pending.',message:'Thông báo liên quan đến quá trình xử lý.',chunk_count:'Số đoạn nội dung hợp đồng đã lưu.',analysis:'Bộ nhớ đệm kết quả phân tích để mở lại báo cáo.',risks:'Bộ nhớ đệm danh sách rủi ro/phát hiện.',current_version_id:'Mã phiên bản đang được công bố; liên kết do ứng dụng quản lý, không có FK trong schema.'},
  contract_chunks:{id:'Mã định danh đoạn hợp đồng gốc.'},
  legal_documents:{doc_id:'Mã định danh văn bản pháp luật.',doc_num:'Số hiệu văn bản pháp luật.',title:'Tên hoặc trích yếu văn bản.',doc_type:'Loại văn bản pháp luật.',majors:'Danh sách nhóm ngành/chuyên ngành của văn bản.',fields:'Danh sách lĩnh vực của văn bản.',issue_date:'Ngày ban hành văn bản.',agency:'Cơ quan ban hành văn bản.',signer_name:'Họ tên người ký văn bản.',signer_title:'Chức danh người ký.',source_url:'Đường dẫn nguồn văn bản.',full_text:'Toàn văn văn bản pháp luật.',path:'Đường dẫn gốc ltree từ doc_id đã chuẩn hóa.',crawled_at:'Thời điểm thu thập dữ liệu văn bản.'},
  legal_embeddings:{id:'Mã định danh đoạn văn bản pháp luật.',doc_id:'Văn bản pháp luật chứa đoạn.',chunk_type:'Nhóm đoạn: nội dung, căn cứ/mở đầu, hiệu lực, phụ lục, chữ ký hoặc khác.',chunk_text:'Nội dung đoạn văn bản dùng cho truy hồi.',is_effective:'Cờ hiệu lực được đồng bộ để lọc truy hồi; là bộ nhớ đệm, không thay dữ liệu hiệu lực nguồn.',tsv:'Vector từ vựng được PostgreSQL sinh và lưu để tìm kiếm toàn văn.',path:'Đường dẫn ltree duy nhất xác định đoạn pháp luật.',root_path:'Đường dẫn Điều gốc của đoạn; có thể NULL với đoạn ngoài Điều.',source_element_id:'Mã phần tử nội dung tại nguồn, hỗ trợ liên kết đến vị trí văn bản.'},
  legal_document_relations:{id:'Mã định danh quan hệ giữa hai văn bản.',from_doc_id:'Văn bản nguồn của quan hệ có hướng.',to_doc_id:'Văn bản đích của quan hệ có hướng.',relation_type:'Loại quan hệ giữa các văn bản, ví dụ thay thế hoặc sửa đổi/bổ sung.'},
  legal_path_relations:{id:'Mã định danh quan hệ giữa các vị trí pháp luật.',source_path:'Đường dẫn ltree nguồn của quan hệ; không phải FK.',target_path:'Đường dẫn ltree đích của quan hệ; không phải FK.',ref_type:'Loại liên kết giữa các vị trí, mặc định dan_chieu.'},
  contract_versions:{version_id:'Mã định danh ảnh chụp phiên bản câu chữ hợp đồng.',parent_id:'Mã phiên bản cha; NULL nếu không có phiên bản cha.',full_text:'Toàn văn câu chữ của phiên bản hợp đồng.',reason:'Lý do hoặc mô tả tạo phiên bản.',conversation_id:'Cuộc trò chuyện khởi nguồn thay đổi; không khai báo FK.',changes:'Danh sách thay đổi tạo nên phiên bản, lưu dạng JSON.'},
  contract_reports:{report_id:'Mã định danh lần/bản báo cáo phân tích.',analysis:'Ảnh chụp kết quả phân tích của báo cáo.',risks:'Ảnh chụp danh sách rủi ro/phát hiện của báo cáo.'},
  contract_version_chunks:{version_id:'Phiên bản chứa đoạn; cùng chunk_index tạo khóa chính ghép.'},
  contract_conversations:{conversation_id:'Mã định danh cuộc trò chuyện.',thread_id:'Mã luồng LangGraph duy nhất của cuộc trò chuyện.',title:'Tên hiển thị cuộc trò chuyện.',perspective:'Góc nhìn tranh luận: trung lập (neutral), bên A (party_a) hoặc bên B (party_b).',version_id:'Phiên bản làm bối cảnh của cuộc trò chuyện.',busy:'Cờ cho biết cuộc trò chuyện đang có thao tác xử lý.',busy_token:'Mã nhận diện lần xử lý đang giữ trạng thái bận.'},
  contract_proposals:{proposal_id:'Mã định danh đề xuất sửa hợp đồng.',version_id:'Phiên bản cơ sở của đề xuất.',payload:'Nội dung và dữ liệu có cấu trúc của đề xuất.',applied_version_id:'Phiên bản được tạo khi đề xuất đã áp dụng; có thể chưa có.'},
  contract_applications:{operation_id:'Mã định danh thao tác áp dụng đề xuất.',fingerprint:'Dấu vân tay nội dung thao tác để phát hiện thao tác trùng.',attempt_id:'Mã lần thử xử lý, ngăn lần thử cũ công bố kết quả sau lần mới.',status:'Trạng thái thao tác: running, failed hoặc complete.',result:'Kết quả thao tác được lưu dạng JSON.'},
};
const levels = {legal_parts:['Phần','doc_id','văn bản pháp luật'],legal_chapters:['Chương','part_id','Phần'],legal_sections:['Mục','chapter_id','Chương'],legal_sub_sections:['Tiểu mục','section_id','Mục'],legal_articles:['Điều','sub_section_id','Tiểu mục'],legal_clauses:['Khoản','article_id','Điều'],legal_points:['Điểm','clause_id','Khoản']};
for (const [table,[level,parent,parentName]] of Object.entries(levels)) meanings[table] = {
  id:`Mã nút ${level}.`,[parent]:`${parentName} cha của nút ${level}.`,
  title:`Tiêu đề ${level}.`,content:`Nội dung ${level}.`,
  path:`Đường dẫn cấu trúc ltree của ${level}.`,
  ...(table==='legal_points' ? {symbol:'Ký hiệu Điểm, tương ứng nhãn cuối của đường dẫn ltree.'}:{}),
};
const intro = 'Từ điển dữ liệu ContractLens';
const scope = '20 bảng vật lý, 186 cột theo schema.sql ngày 08/12/2026. Mỗi bảng giữ đúng bốn cột như mẫu báo cáo. Các ràng buộc ghép được ghi tại từng cột liên quan và trong ghi chú bảng.';
const esc = s => s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
let md = `# ${intro}\n\n${scope}\n\n`;
let html = `<!doctype html><html lang="vi"><meta charset="utf-8"><title>${intro}</title><style>
@page{size:A4;margin:18mm 16mm}body{font-family:"Times New Roman",serif;font-size:12pt;color:#000;margin:32px auto;max-width:1000px}h1{font-size:18pt;text-align:center}p{line-height:1.25}section{break-before:page;margin-top:32px}h2{font-size:14pt;font-weight:normal;text-align:center;margin:0 0 8pt;break-after:avoid}table{width:100%;border-collapse:collapse;table-layout:fixed}th,td{border:1.2px solid #000;padding:8px 9px;vertical-align:top;overflow-wrap:anywhere;line-height:1.22}th{font-weight:bold;text-align:left}thead{display:table-header-group}tr{break-inside:avoid}.note{font-size:11pt}.footer{margin-top:20px}@media print{body{margin:0;max-width:none}section{margin-top:0}a{color:black;text-decoration:none}}
</style><body><h1>${intro}</h1><p>${scope}</p><p>Các mã bảng 1–20 là số thứ tự trong phụ lục này; có thể đổi sang số chương/mục của báo cáo. Mở file HTML trong trình duyệt để in hoặc sao chép bảng sang Word.</p>`;
let count=0;
for (const [i,t] of tables.entries()) {
  const caption=`Bảng ${i+1}. Cấu trúc bảng ${t.name}`;
  md+=`## ${caption}\n\n| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |\n|---|---|---|---|\n`;
  html+=`<section><h2>${caption}</h2><table><colgroup><col style="width:22%"><col style="width:18%"><col style="width:35%"><col style="width:25%"></colgroup><thead><tr><th>Field name</th><th>Kiểu dữ liệu</th><th>Ràng buộc/Default</th><th>Ý nghĩa</th></tr></thead><tbody>`;
  for (const c of t.columns) {
    const meaning=meanings[t.name]?.[c.name] || common[c.name];
    assert.ok(meaning,`Missing meaning: ${t.name}.${c.name}`);
    let constraint=c.raw.slice(c.name.length).trim().slice(c.type.length).trim().replace(/\s+/g,' ');
    if (!constraint) constraint='NULL';
    else if (c.nullable && !/\bNULL\b/.test(constraint)) constraint='NULL, '+constraint;
    if(c.pk && !/PRIMARY KEY/.test(constraint)) constraint='Thành phần PRIMARY KEY (version_id, chunk_index), '+constraint;
    constraint=constraint.replace(/REFERENCES (\w+)\((\w+)\)/g,'FK → $1($2)');
    for (const unique of t.constraints.filter(s=>/^UNIQUE/.test(s)&&new RegExp(`\\b${c.name}\\b`).test(s))) constraint+=', '+unique;
    const cells=[c.name,c.type,constraint,meaning];
    md+='| '+cells.map(s=>s.replaceAll('|','\\|')).join(' | ')+' |\n';
    html+='<tr>'+cells.map(s=>'<td>'+esc(s)+'</td>').join('')+'</tr>';
    count++;
  }
  html+='</tbody></table>';
  const notes=[];
  if(t.constraints.length) notes.push('Ràng buộc mức bảng: '+t.constraints.map(s=>s.replace(/\s+/g,' ')).join('; ')+'.');
  if(levels[t.name] || t.name==='legal_documents') notes.push('CHECK: eff_from IS NULL OR eff_to IS NULL OR eff_from < eff_to. Constraint được thêm với NOT VALID: kiểm tra dữ liệu mới, chưa xác nhận lại toàn bộ dữ liệu cũ.');
  if(levels[t.name]) notes.push('Trigger đồng bộ nhãn/mã hiệu lực, kiểm tra ngày, lan truyền hết hiệu lực và đồng bộ cờ truy hồi.');
  if(t.name==='legal_documents') notes.push('Trigger kiểm tra ngày, đồng bộ nhãn/mã hiệu lực và lan truyền tình trạng theo quan hệ văn bản.');
  if(t.columns.some(c=>c.type==='BIGSERIAL')) notes.push('BIGSERIAL cấp số tự tăng qua sequence; PRIMARY KEY ngầm bao gồm NOT NULL và UNIQUE.');
  if(t.name==='uploaded_contracts') notes.push('current_version_id là liên kết logic; schema không khai báo khóa ngoại cho cột này.');
  if(t.name==='contract_versions') notes.push('conversation_id là liên kết logic, không có FK. parent_id là FK tự tham chiếu.');
  if(t.name==='legal_embeddings') notes.push('tsv là cột GENERATED ALWAYS … STORED, không nhập trực tiếp. embedding dùng STORAGE PLAIN. is_effective là cache phục vụ truy hồi.');
  if(t.name==='contract_chunks') notes.push('embedding dùng STORAGE PLAIN.');
  for(const note of notes) {md+='\n'+note+'\n';html+='<p class="note">'+esc(note)+'</p>';}
  md+='\n'; html+='</section>';
}
assert.equal(count,186);
const footer='Mã hiệu lực: 0 = Chưa xác định; 1 = Còn hiệu lực; 2 = Hết hiệu lực toàn bộ (cũng nhóm Ngưng hiệu lực/Không còn phù hợp); 3 = Chưa có hiệu lực; 4 = Hết hiệu lực một phần (cũng nhóm Ngưng hiệu lực một phần); 5 = Có hiệu lực một phần. Phạm vi: các bảng do dự án khai báo; chưa gồm bảng checkpoint/memory do thư viện LangGraph tự tạo lúc chạy. contract_revision_chunks là VIEW (không phải bảng vật lý), hợp nhất chunk gốc và chunk theo phiên bản, gồm version_id, contract_id, chunk_index, clause_number, content, embedding; view không khai báo PK/FK riêng. Đối chiếu mã nguồn, chưa phải schema dump của DB triển khai.';
md+='## Ghi chú phạm vi\n\n'+footer+'\n';
html+='<p class="footer">'+esc(footer)+'</p></body></html>';
fs.writeFileSync(path.join(__dirname,'tu-dien-du-lieu.md'),md);
fs.writeFileSync(path.join(__dirname,'tu-dien-du-lieu.html'),html);
console.log(`Dictionary verified: ${tables.length} tables, ${count} rows; all fields have Vietnamese meanings.`);
