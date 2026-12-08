# Từ điển dữ liệu ContractLens

20 bảng vật lý, 186 cột theo schema.sql ngày 08/12/2026. Mỗi bảng giữ đúng bốn cột như mẫu báo cáo. Các ràng buộc ghép được ghi tại từng cột liên quan và trong ghi chú bảng.

## Bảng 1. Cấu trúc bảng users

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| id | UUID | PRIMARY KEY DEFAULT gen_random_uuid() | Mã định danh tài khoản người dùng. |
| email | TEXT | NOT NULL UNIQUE | Địa chỉ email đăng ký và đăng nhập. |
| password_hash | TEXT | NOT NULL | Mật khẩu đã băm; không lưu mật khẩu dạng rõ. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |

## Bảng 2. Cấu trúc bảng uploaded_contracts

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| contract_id | TEXT | PRIMARY KEY | Mã định danh hợp đồng tải lên. |
| user_id | UUID | NOT NULL FK → users(id) ON DELETE CASCADE | Tài khoản sở hữu hợp đồng. |
| filename | TEXT | NOT NULL | Tên file hợp đồng tải lên. |
| file_type | TEXT | NOT NULL | Loại file hợp đồng. |
| storage_key | TEXT | NOT NULL | Khóa hoặc đường dẫn lưu file gốc. |
| full_text | TEXT | NULL | Toàn văn bản hợp đồng gốc sau trích xuất/OCR. |
| status | TEXT | NOT NULL DEFAULT 'pending' | Trạng thái xử lý hợp đồng; mặc định pending. |
| message | TEXT | NULL | Thông báo liên quan đến quá trình xử lý. |
| chunk_count | INTEGER | NOT NULL DEFAULT 0 | Số đoạn nội dung hợp đồng đã lưu. |
| analysis | JSONB | NULL | Bộ nhớ đệm kết quả phân tích để mở lại báo cáo. |
| risks | JSONB | NULL | Bộ nhớ đệm danh sách rủi ro/phát hiện. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |
| updated_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm cập nhật bản ghi. |
| current_version_id | TEXT | NULL | Mã phiên bản đang được công bố; liên kết do ứng dụng quản lý, không có FK trong schema. |

current_version_id là liên kết logic; schema không khai báo khóa ngoại cho cột này.

## Bảng 3. Cấu trúc bảng contract_chunks

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| id | BIGSERIAL | PRIMARY KEY | Mã định danh đoạn hợp đồng gốc. |
| contract_id | TEXT | NOT NULL FK → uploaded_contracts(contract_id) ON DELETE CASCADE, UNIQUE (contract_id, chunk_index) | Mã hợp đồng liên quan. |
| chunk_index | INTEGER | NOT NULL, UNIQUE (contract_id, chunk_index) | Số thứ tự đoạn trong phạm vi hợp đồng hoặc phiên bản. |
| clause_number | TEXT | NOT NULL | Số hoặc nhãn Điều hợp đồng mà đoạn nội dung thuộc về. |
| content | TEXT | NOT NULL | Nội dung đoạn hợp đồng. |
| embedding | vector(1024) | NULL | Vector biểu diễn ngữ nghĩa BGE-M3, gồm 1.024 chiều, dùng tìm kiếm tương đồng. |

Ràng buộc mức bảng: UNIQUE (contract_id, chunk_index).

BIGSERIAL cấp số tự tăng qua sequence; PRIMARY KEY ngầm bao gồm NOT NULL và UNIQUE.

embedding dùng STORAGE PLAIN.

## Bảng 4. Cấu trúc bảng legal_documents

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| doc_id | TEXT | PRIMARY KEY | Mã định danh văn bản pháp luật. |
| doc_num | TEXT | NOT NULL | Số hiệu văn bản pháp luật. |
| title | TEXT | NOT NULL | Tên hoặc trích yếu văn bản. |
| doc_type | TEXT | NOT NULL | Loại văn bản pháp luật. |
| majors | TEXT[] | NULL, DEFAULT '{}' | Danh sách nhóm ngành/chuyên ngành của văn bản. |
| fields | TEXT[] | NULL, DEFAULT '{}' | Danh sách lĩnh vực của văn bản. |
| issue_date | DATE | NULL | Ngày ban hành văn bản. |
| eff_from | DATE | NULL | Ngày bắt đầu hiệu lực được lưu trong dữ liệu nguồn. |
| eff_to | DATE | NULL | Mốc kết thúc hiệu lực; tại ngày này nội dung được xem là hết hiệu lực. |
| eff_flag | TEXT | NULL | Nhãn diễn giải tình trạng hiệu lực. |
| status_flag | SMALLINT | NOT NULL DEFAULT 0 | Mã nhóm tình trạng hiệu lực (0–5), dùng kiểm tra và lọc nguồn. |
| agency | TEXT | NULL | Cơ quan ban hành văn bản. |
| signer_name | TEXT | NULL | Họ tên người ký văn bản. |
| signer_title | TEXT | NULL | Chức danh người ký. |
| source_url | TEXT | NULL | Đường dẫn nguồn văn bản. |
| full_text | TEXT | NULL | Toàn văn văn bản pháp luật. |
| path | ltree | NULL | Đường dẫn gốc ltree từ doc_id đã chuẩn hóa. |
| crawled_at | TIMESTAMPTZ | NULL | Thời điểm thu thập dữ liệu văn bản. |
| updated_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm cập nhật bản ghi. |

CHECK: eff_from IS NULL OR eff_to IS NULL OR eff_from < eff_to. Constraint được thêm với NOT VALID: kiểm tra dữ liệu mới, chưa xác nhận lại toàn bộ dữ liệu cũ.

Trigger kiểm tra ngày, đồng bộ nhãn/mã hiệu lực và lan truyền tình trạng theo quan hệ văn bản.

## Bảng 5. Cấu trúc bảng legal_parts

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| id | BIGSERIAL | PRIMARY KEY | Mã nút Phần. |
| doc_id | TEXT | NOT NULL FK → legal_documents(doc_id) ON DELETE CASCADE, UNIQUE (doc_id, path) | văn bản pháp luật cha của nút Phần. |
| title | TEXT | NOT NULL DEFAULT 'Không có' | Tiêu đề Phần. |
| content | TEXT | NOT NULL DEFAULT 'Không có' | Nội dung Phần. |
| path | ltree | NOT NULL, UNIQUE (doc_id, path) | Đường dẫn cấu trúc ltree của Phần. |
| parent_path | ltree | NULL | Đường dẫn ltree của nút cha; không có ràng buộc khóa ngoại. |
| eff_from | DATE | NULL | Ngày bắt đầu hiệu lực được lưu trong dữ liệu nguồn. |
| eff_to | DATE | NULL | Mốc kết thúc hiệu lực; tại ngày này nội dung được xem là hết hiệu lực. |
| eff_flag | TEXT | NULL | Nhãn diễn giải tình trạng hiệu lực. |
| status_flag | SMALLINT | NOT NULL DEFAULT 0 | Mã nhóm tình trạng hiệu lực (0–5), dùng kiểm tra và lọc nguồn. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |

Ràng buộc mức bảng: UNIQUE (doc_id, path).

CHECK: eff_from IS NULL OR eff_to IS NULL OR eff_from < eff_to. Constraint được thêm với NOT VALID: kiểm tra dữ liệu mới, chưa xác nhận lại toàn bộ dữ liệu cũ.

Trigger đồng bộ nhãn/mã hiệu lực, kiểm tra ngày, lan truyền hết hiệu lực và đồng bộ cờ truy hồi.

BIGSERIAL cấp số tự tăng qua sequence; PRIMARY KEY ngầm bao gồm NOT NULL và UNIQUE.

## Bảng 6. Cấu trúc bảng legal_chapters

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| id | BIGSERIAL | PRIMARY KEY | Mã nút Chương. |
| part_id | BIGINT | NOT NULL FK → legal_parts(id) ON DELETE CASCADE | Phần cha của nút Chương. |
| title | TEXT | NOT NULL DEFAULT 'Không có' | Tiêu đề Chương. |
| content | TEXT | NOT NULL DEFAULT 'Không có' | Nội dung Chương. |
| path | ltree | NOT NULL UNIQUE | Đường dẫn cấu trúc ltree của Chương. |
| parent_path | ltree | NULL | Đường dẫn ltree của nút cha; không có ràng buộc khóa ngoại. |
| eff_from | DATE | NULL | Ngày bắt đầu hiệu lực được lưu trong dữ liệu nguồn. |
| eff_to | DATE | NULL | Mốc kết thúc hiệu lực; tại ngày này nội dung được xem là hết hiệu lực. |
| eff_flag | TEXT | NULL | Nhãn diễn giải tình trạng hiệu lực. |
| status_flag | SMALLINT | NOT NULL DEFAULT 0 | Mã nhóm tình trạng hiệu lực (0–5), dùng kiểm tra và lọc nguồn. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |

CHECK: eff_from IS NULL OR eff_to IS NULL OR eff_from < eff_to. Constraint được thêm với NOT VALID: kiểm tra dữ liệu mới, chưa xác nhận lại toàn bộ dữ liệu cũ.

Trigger đồng bộ nhãn/mã hiệu lực, kiểm tra ngày, lan truyền hết hiệu lực và đồng bộ cờ truy hồi.

BIGSERIAL cấp số tự tăng qua sequence; PRIMARY KEY ngầm bao gồm NOT NULL và UNIQUE.

## Bảng 7. Cấu trúc bảng legal_sections

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| id | BIGSERIAL | PRIMARY KEY | Mã nút Mục. |
| chapter_id | BIGINT | NOT NULL FK → legal_chapters(id) ON DELETE CASCADE | Chương cha của nút Mục. |
| title | TEXT | NOT NULL DEFAULT 'Không có' | Tiêu đề Mục. |
| content | TEXT | NOT NULL DEFAULT 'Không có' | Nội dung Mục. |
| path | ltree | NOT NULL UNIQUE | Đường dẫn cấu trúc ltree của Mục. |
| parent_path | ltree | NULL | Đường dẫn ltree của nút cha; không có ràng buộc khóa ngoại. |
| eff_from | DATE | NULL | Ngày bắt đầu hiệu lực được lưu trong dữ liệu nguồn. |
| eff_to | DATE | NULL | Mốc kết thúc hiệu lực; tại ngày này nội dung được xem là hết hiệu lực. |
| eff_flag | TEXT | NULL | Nhãn diễn giải tình trạng hiệu lực. |
| status_flag | SMALLINT | NOT NULL DEFAULT 0 | Mã nhóm tình trạng hiệu lực (0–5), dùng kiểm tra và lọc nguồn. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |

CHECK: eff_from IS NULL OR eff_to IS NULL OR eff_from < eff_to. Constraint được thêm với NOT VALID: kiểm tra dữ liệu mới, chưa xác nhận lại toàn bộ dữ liệu cũ.

Trigger đồng bộ nhãn/mã hiệu lực, kiểm tra ngày, lan truyền hết hiệu lực và đồng bộ cờ truy hồi.

BIGSERIAL cấp số tự tăng qua sequence; PRIMARY KEY ngầm bao gồm NOT NULL và UNIQUE.

## Bảng 8. Cấu trúc bảng legal_sub_sections

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| id | BIGSERIAL | PRIMARY KEY | Mã nút Tiểu mục. |
| section_id | BIGINT | NOT NULL FK → legal_sections(id) ON DELETE CASCADE | Mục cha của nút Tiểu mục. |
| title | TEXT | NOT NULL DEFAULT 'Không có' | Tiêu đề Tiểu mục. |
| content | TEXT | NOT NULL DEFAULT 'Không có' | Nội dung Tiểu mục. |
| path | ltree | NOT NULL UNIQUE | Đường dẫn cấu trúc ltree của Tiểu mục. |
| parent_path | ltree | NULL | Đường dẫn ltree của nút cha; không có ràng buộc khóa ngoại. |
| eff_from | DATE | NULL | Ngày bắt đầu hiệu lực được lưu trong dữ liệu nguồn. |
| eff_to | DATE | NULL | Mốc kết thúc hiệu lực; tại ngày này nội dung được xem là hết hiệu lực. |
| eff_flag | TEXT | NULL | Nhãn diễn giải tình trạng hiệu lực. |
| status_flag | SMALLINT | NOT NULL DEFAULT 0 | Mã nhóm tình trạng hiệu lực (0–5), dùng kiểm tra và lọc nguồn. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |

CHECK: eff_from IS NULL OR eff_to IS NULL OR eff_from < eff_to. Constraint được thêm với NOT VALID: kiểm tra dữ liệu mới, chưa xác nhận lại toàn bộ dữ liệu cũ.

Trigger đồng bộ nhãn/mã hiệu lực, kiểm tra ngày, lan truyền hết hiệu lực và đồng bộ cờ truy hồi.

BIGSERIAL cấp số tự tăng qua sequence; PRIMARY KEY ngầm bao gồm NOT NULL và UNIQUE.

## Bảng 9. Cấu trúc bảng legal_articles

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| id | BIGSERIAL | PRIMARY KEY | Mã nút Điều. |
| sub_section_id | BIGINT | NOT NULL FK → legal_sub_sections(id) ON DELETE CASCADE | Tiểu mục cha của nút Điều. |
| title | TEXT | NOT NULL | Tiêu đề Điều. |
| content | TEXT | NOT NULL DEFAULT 'Không có' | Nội dung Điều. |
| path | ltree | NOT NULL UNIQUE | Đường dẫn cấu trúc ltree của Điều. |
| parent_path | ltree | NULL | Đường dẫn ltree của nút cha; không có ràng buộc khóa ngoại. |
| eff_from | DATE | NULL | Ngày bắt đầu hiệu lực được lưu trong dữ liệu nguồn. |
| eff_to | DATE | NULL | Mốc kết thúc hiệu lực; tại ngày này nội dung được xem là hết hiệu lực. |
| eff_flag | TEXT | NULL | Nhãn diễn giải tình trạng hiệu lực. |
| status_flag | SMALLINT | NOT NULL DEFAULT 0 | Mã nhóm tình trạng hiệu lực (0–5), dùng kiểm tra và lọc nguồn. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |

CHECK: eff_from IS NULL OR eff_to IS NULL OR eff_from < eff_to. Constraint được thêm với NOT VALID: kiểm tra dữ liệu mới, chưa xác nhận lại toàn bộ dữ liệu cũ.

Trigger đồng bộ nhãn/mã hiệu lực, kiểm tra ngày, lan truyền hết hiệu lực và đồng bộ cờ truy hồi.

BIGSERIAL cấp số tự tăng qua sequence; PRIMARY KEY ngầm bao gồm NOT NULL và UNIQUE.

## Bảng 10. Cấu trúc bảng legal_clauses

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| id | BIGSERIAL | PRIMARY KEY | Mã nút Khoản. |
| article_id | BIGINT | NOT NULL FK → legal_articles(id) ON DELETE CASCADE | Điều cha của nút Khoản. |
| title | TEXT | NOT NULL | Tiêu đề Khoản. |
| content | TEXT | NOT NULL DEFAULT 'Không có' | Nội dung Khoản. |
| path | ltree | NOT NULL UNIQUE | Đường dẫn cấu trúc ltree của Khoản. |
| parent_path | ltree | NULL | Đường dẫn ltree của nút cha; không có ràng buộc khóa ngoại. |
| eff_from | DATE | NULL | Ngày bắt đầu hiệu lực được lưu trong dữ liệu nguồn. |
| eff_to | DATE | NULL | Mốc kết thúc hiệu lực; tại ngày này nội dung được xem là hết hiệu lực. |
| eff_flag | TEXT | NULL | Nhãn diễn giải tình trạng hiệu lực. |
| status_flag | SMALLINT | NOT NULL DEFAULT 0 | Mã nhóm tình trạng hiệu lực (0–5), dùng kiểm tra và lọc nguồn. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |

CHECK: eff_from IS NULL OR eff_to IS NULL OR eff_from < eff_to. Constraint được thêm với NOT VALID: kiểm tra dữ liệu mới, chưa xác nhận lại toàn bộ dữ liệu cũ.

Trigger đồng bộ nhãn/mã hiệu lực, kiểm tra ngày, lan truyền hết hiệu lực và đồng bộ cờ truy hồi.

BIGSERIAL cấp số tự tăng qua sequence; PRIMARY KEY ngầm bao gồm NOT NULL và UNIQUE.

## Bảng 11. Cấu trúc bảng legal_points

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| id | BIGSERIAL | PRIMARY KEY | Mã nút Điểm. |
| clause_id | BIGINT | NOT NULL FK → legal_clauses(id) ON DELETE CASCADE | Khoản cha của nút Điểm. |
| symbol | VARCHAR(10) | NOT NULL | Ký hiệu Điểm, tương ứng nhãn cuối của đường dẫn ltree. |
| title | TEXT | NOT NULL DEFAULT 'Không có' | Tiêu đề Điểm. |
| content | TEXT | NOT NULL DEFAULT 'Không có' | Nội dung Điểm. |
| path | ltree | NOT NULL UNIQUE | Đường dẫn cấu trúc ltree của Điểm. |
| parent_path | ltree | NULL | Đường dẫn ltree của nút cha; không có ràng buộc khóa ngoại. |
| eff_from | DATE | NULL | Ngày bắt đầu hiệu lực được lưu trong dữ liệu nguồn. |
| eff_to | DATE | NULL | Mốc kết thúc hiệu lực; tại ngày này nội dung được xem là hết hiệu lực. |
| eff_flag | TEXT | NULL | Nhãn diễn giải tình trạng hiệu lực. |
| status_flag | SMALLINT | NOT NULL DEFAULT 0 | Mã nhóm tình trạng hiệu lực (0–5), dùng kiểm tra và lọc nguồn. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |

CHECK: eff_from IS NULL OR eff_to IS NULL OR eff_from < eff_to. Constraint được thêm với NOT VALID: kiểm tra dữ liệu mới, chưa xác nhận lại toàn bộ dữ liệu cũ.

Trigger đồng bộ nhãn/mã hiệu lực, kiểm tra ngày, lan truyền hết hiệu lực và đồng bộ cờ truy hồi.

BIGSERIAL cấp số tự tăng qua sequence; PRIMARY KEY ngầm bao gồm NOT NULL và UNIQUE.

## Bảng 12. Cấu trúc bảng legal_embeddings

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| id | BIGSERIAL | PRIMARY KEY | Mã định danh đoạn văn bản pháp luật. |
| doc_id | TEXT | NOT NULL FK → legal_documents(doc_id) ON DELETE CASCADE | Văn bản pháp luật chứa đoạn. |
| chunk_type | TEXT | NOT NULL DEFAULT 'body' CHECK (chunk_type IN ( 'body', 'preamble', 'effectivity', 'appendix', 'signature', 'other' )) | Nhóm đoạn: nội dung, căn cứ/mở đầu, hiệu lực, phụ lục, chữ ký hoặc khác. |
| chunk_text | TEXT | NOT NULL | Nội dung đoạn văn bản dùng cho truy hồi. |
| embedding | vector(1024) | NULL | Vector biểu diễn ngữ nghĩa BGE-M3, gồm 1.024 chiều, dùng tìm kiếm tương đồng. |
| is_effective | BOOLEAN | NOT NULL DEFAULT TRUE | Cờ hiệu lực được đồng bộ để lọc truy hồi; là bộ nhớ đệm, không thay dữ liệu hiệu lực nguồn. |
| tsv | tsvector | NULL, GENERATED ALWAYS AS ( to_tsvector('simple', coalesce(chunk_text, '')) ) STORED | Vector từ vựng được PostgreSQL sinh và lưu để tìm kiếm toàn văn. |
| path | ltree | NOT NULL UNIQUE | Đường dẫn ltree duy nhất xác định đoạn pháp luật. |
| root_path | ltree | NULL | Đường dẫn Điều gốc của đoạn; có thể NULL với đoạn ngoài Điều. |
| source_element_id | TEXT | NULL | Mã phần tử nội dung tại nguồn, hỗ trợ liên kết đến vị trí văn bản. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |

BIGSERIAL cấp số tự tăng qua sequence; PRIMARY KEY ngầm bao gồm NOT NULL và UNIQUE.

tsv là cột GENERATED ALWAYS … STORED, không nhập trực tiếp. embedding dùng STORAGE PLAIN. is_effective là cache phục vụ truy hồi.

## Bảng 13. Cấu trúc bảng legal_document_relations

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| id | BIGSERIAL | PRIMARY KEY | Mã định danh quan hệ giữa hai văn bản. |
| from_doc_id | TEXT | NOT NULL FK → legal_documents(doc_id) ON DELETE CASCADE, UNIQUE (from_doc_id, to_doc_id, relation_type) | Văn bản nguồn của quan hệ có hướng. |
| to_doc_id | TEXT | NOT NULL FK → legal_documents(doc_id) ON DELETE CASCADE, UNIQUE (from_doc_id, to_doc_id, relation_type) | Văn bản đích của quan hệ có hướng. |
| relation_type | TEXT | NOT NULL, UNIQUE (from_doc_id, to_doc_id, relation_type) | Loại quan hệ giữa các văn bản, ví dụ thay thế hoặc sửa đổi/bổ sung. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |

Ràng buộc mức bảng: UNIQUE (from_doc_id, to_doc_id, relation_type).

BIGSERIAL cấp số tự tăng qua sequence; PRIMARY KEY ngầm bao gồm NOT NULL và UNIQUE.

## Bảng 14. Cấu trúc bảng legal_path_relations

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| id | BIGSERIAL | PRIMARY KEY | Mã định danh quan hệ giữa các vị trí pháp luật. |
| source_path | ltree | NOT NULL, UNIQUE (source_path, target_path, ref_type) | Đường dẫn ltree nguồn của quan hệ; không phải FK. |
| target_path | ltree | NOT NULL, UNIQUE (source_path, target_path, ref_type) | Đường dẫn ltree đích của quan hệ; không phải FK. |
| ref_type | VARCHAR(50) | NOT NULL DEFAULT 'dan_chieu', UNIQUE (source_path, target_path, ref_type) | Loại liên kết giữa các vị trí, mặc định dan_chieu. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |

Ràng buộc mức bảng: UNIQUE (source_path, target_path, ref_type).

BIGSERIAL cấp số tự tăng qua sequence; PRIMARY KEY ngầm bao gồm NOT NULL và UNIQUE.

## Bảng 15. Cấu trúc bảng contract_versions

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| version_id | TEXT | PRIMARY KEY | Mã định danh ảnh chụp phiên bản câu chữ hợp đồng. |
| contract_id | TEXT | NOT NULL FK → uploaded_contracts(contract_id) ON DELETE CASCADE | Mã hợp đồng liên quan. |
| parent_id | TEXT | NULL, FK → contract_versions(version_id) | Mã phiên bản cha; NULL nếu không có phiên bản cha. |
| full_text | TEXT | NOT NULL | Toàn văn câu chữ của phiên bản hợp đồng. |
| reason | TEXT | NOT NULL | Lý do hoặc mô tả tạo phiên bản. |
| conversation_id | TEXT | NULL | Cuộc trò chuyện khởi nguồn thay đổi; không khai báo FK. |
| changes | JSONB | NOT NULL DEFAULT '[]' | Danh sách thay đổi tạo nên phiên bản, lưu dạng JSON. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |

conversation_id là liên kết logic, không có FK. parent_id là FK tự tham chiếu.

## Bảng 16. Cấu trúc bảng contract_reports

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| report_id | TEXT | PRIMARY KEY | Mã định danh lần/bản báo cáo phân tích. |
| contract_id | TEXT | NOT NULL FK → uploaded_contracts(contract_id) ON DELETE CASCADE | Mã hợp đồng liên quan. |
| version_id | TEXT | NOT NULL FK → contract_versions(version_id) | Mã phiên bản văn bản hợp đồng. |
| analysis | JSONB | NOT NULL | Ảnh chụp kết quả phân tích của báo cáo. |
| risks | JSONB | NOT NULL | Ảnh chụp danh sách rủi ro/phát hiện của báo cáo. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |

## Bảng 17. Cấu trúc bảng contract_version_chunks

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| version_id | TEXT | Thành phần PRIMARY KEY (version_id, chunk_index), NOT NULL FK → contract_versions(version_id) ON DELETE CASCADE | Phiên bản chứa đoạn; cùng chunk_index tạo khóa chính ghép. |
| contract_id | TEXT | NOT NULL FK → uploaded_contracts(contract_id) ON DELETE CASCADE | Mã hợp đồng liên quan. |
| chunk_index | INTEGER | Thành phần PRIMARY KEY (version_id, chunk_index), NOT NULL | Số thứ tự đoạn trong phạm vi hợp đồng hoặc phiên bản. |
| clause_number | TEXT | NOT NULL | Số hoặc nhãn Điều hợp đồng mà đoạn nội dung thuộc về. |
| content | TEXT | NOT NULL | Nội dung đoạn hợp đồng. |
| embedding | vector(1024) | NULL | Vector biểu diễn ngữ nghĩa BGE-M3, gồm 1.024 chiều, dùng tìm kiếm tương đồng. |

Ràng buộc mức bảng: PRIMARY KEY(version_id, chunk_index).

## Bảng 18. Cấu trúc bảng contract_conversations

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| conversation_id | TEXT | PRIMARY KEY | Mã định danh cuộc trò chuyện. |
| contract_id | TEXT | NOT NULL FK → uploaded_contracts(contract_id) ON DELETE CASCADE | Mã hợp đồng liên quan. |
| thread_id | TEXT | NOT NULL UNIQUE | Mã luồng LangGraph duy nhất của cuộc trò chuyện. |
| title | TEXT | NOT NULL DEFAULT 'Cuộc trò chuyện mới' | Tên hiển thị cuộc trò chuyện. |
| perspective | TEXT | NOT NULL DEFAULT 'neutral' CHECK(perspective IN ('neutral','party_a','party_b')) | Góc nhìn tranh luận: trung lập (neutral), bên A (party_a) hoặc bên B (party_b). |
| version_id | TEXT | NOT NULL FK → contract_versions(version_id) | Phiên bản làm bối cảnh của cuộc trò chuyện. |
| busy | BOOLEAN | NOT NULL DEFAULT FALSE | Cờ cho biết cuộc trò chuyện đang có thao tác xử lý. |
| busy_token | TEXT | NULL | Mã nhận diện lần xử lý đang giữ trạng thái bận. |
| updated_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm cập nhật bản ghi. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |

## Bảng 19. Cấu trúc bảng contract_proposals

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| proposal_id | TEXT | PRIMARY KEY | Mã định danh đề xuất sửa hợp đồng. |
| contract_id | TEXT | NOT NULL FK → uploaded_contracts(contract_id) ON DELETE CASCADE | Mã hợp đồng liên quan. |
| conversation_id | TEXT | NOT NULL FK → contract_conversations(conversation_id) | Mã cuộc trò chuyện. |
| version_id | TEXT | NOT NULL FK → contract_versions(version_id) | Phiên bản cơ sở của đề xuất. |
| payload | JSONB | NOT NULL | Nội dung và dữ liệu có cấu trúc của đề xuất. |
| applied_version_id | TEXT | NULL, FK → contract_versions(version_id) | Phiên bản được tạo khi đề xuất đã áp dụng; có thể chưa có. |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm tạo bản ghi. |

## Bảng 20. Cấu trúc bảng contract_applications

| Field name | Kiểu dữ liệu | Ràng buộc/Default | Ý nghĩa |
|---|---|---|---|
| operation_id | TEXT | PRIMARY KEY | Mã định danh thao tác áp dụng đề xuất. |
| contract_id | TEXT | NOT NULL FK → uploaded_contracts(contract_id) ON DELETE CASCADE | Mã hợp đồng liên quan. |
| fingerprint | TEXT | NOT NULL | Dấu vân tay nội dung thao tác để phát hiện thao tác trùng. |
| attempt_id | TEXT | NOT NULL | Mã lần thử xử lý, ngăn lần thử cũ công bố kết quả sau lần mới. |
| status | TEXT | NOT NULL CHECK(status IN ('running','failed','complete')) | Trạng thái thao tác: running, failed hoặc complete. |
| result | JSONB | NULL | Kết quả thao tác được lưu dạng JSON. |
| updated_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | Thời điểm cập nhật bản ghi. |

## Ghi chú phạm vi

Mã hiệu lực: 0 = Chưa xác định; 1 = Còn hiệu lực; 2 = Hết hiệu lực toàn bộ (cũng nhóm Ngưng hiệu lực/Không còn phù hợp); 3 = Chưa có hiệu lực; 4 = Hết hiệu lực một phần (cũng nhóm Ngưng hiệu lực một phần); 5 = Có hiệu lực một phần. Phạm vi: các bảng do dự án khai báo; chưa gồm bảng checkpoint/memory do thư viện LangGraph tự tạo lúc chạy. contract_revision_chunks là VIEW (không phải bảng vật lý), hợp nhất chunk gốc và chunk theo phiên bản, gồm version_id, contract_id, chunk_index, clause_number, content, embedding; view không khai báo PK/FK riêng. Đối chiếu mã nguồn, chưa phải schema dump của DB triển khai.
