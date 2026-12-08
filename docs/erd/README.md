# ERD cơ sở dữ liệu ContractLens

Mô hình quan hệ truyền thống bằng ký pháp Crow’s Foot: hình chữ nhật là bảng, mọi cột đều được liệt kê trong bảng. Đối chiếu với schema mã nguồn ngày 08/12/2026: **20 bảng, 186 cột, 25 khóa ngoại**. Không rút gọn chỉ còn khóa.

- [ERD toàn bộ cơ sở dữ liệu — SVG](erd-toan-bo.svg) · [PNG](erd-toan-bo.png) · [Mermaid](erd-toan-bo.mmd)
- [ERD tài khoản và hợp đồng — SVG](erd-hop-dong.svg) · [PNG](erd-hop-dong.png) · [Mermaid](erd-hop-dong.mmd)
- [ERD kho văn bản pháp luật — SVG](erd-phap-luat.svg) · [PNG](erd-phap-luat.png) · [Mermaid](erd-phap-luat.mmd)

## Ký pháp

- PK: khóa chính; FK: khóa ngoại; UK: UNIQUE đơn cột. PK,FK trên cùng cột nghĩa là cột vừa tham gia khóa chính vừa là khóa ngoại.
- NOT NULL / NULL ghi rõ tại từng cột.
- Đầu cạnh một vạch kép: đúng 1; vòng tròn và vạch: 0..1; vòng tròn và chân quạ: 0..n.
- Nét liền: quan hệ định danh (FK nằm trong PK con); nét đứt: quan hệ không định danh. Cả hai đều là FK thật trong SQL. Nhãn cạnh ghi cột cha = cột con; tên bảng xác định hai đầu.
- vector_1024 = vector(1024), VARCHAR_10 = VARCHAR(10), VARCHAR_50 = VARCHAR(50), TEXT_array = TEXT[]. Đây chỉ là cách viết kiểu dữ liệu cho Mermaid.

## Ràng buộc và liên kết cần giải thích

- **contract_chunks**: `UNIQUE (contract_id, chunk_index)`.
- **legal_parts**: `UNIQUE (doc_id, path)`.
- **legal_document_relations**: `UNIQUE (from_doc_id, to_doc_id, relation_type)`.
- **legal_path_relations**: `UNIQUE (source_path, target_path, ref_type)`.
- **contract_version_chunks**: `PRIMARY KEY(version_id, chunk_index)`.

`uploaded_contracts.current_version_id` và `contract_versions.conversation_id` không khai báo REFERENCES, nên không vẽ thành FK. `legal_path_relations.source_path/target_path`, `parent_path`, `root_path` liên kết bằng ltree do ứng dụng xử lý, không phải FK. Bảng legal_path_relations vẫn hiển thị đầy đủ dù không có cạnh FK.

`contract_revision_chunks` là VIEW UNION ALL của contract_chunks và contract_version_chunks, không phải bảng vật lý nên không tính vào 20 bảng. Các bảng checkpoint/memory do LangGraph tự tạo khi chạy không có DDL trong schema.sql; chưa lấy schema thực tế từ DB triển khai.

## Từ điển cột để đối chiếu

### users

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| id | UUID | PK | Không | `id UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| email | TEXT | UK | Không | `email TEXT NOT NULL UNIQUE` |
| password_hash | TEXT |  | Không | `password_hash TEXT NOT NULL` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### uploaded_contracts

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| contract_id | TEXT | PK | Không | `contract_id TEXT PRIMARY KEY` |
| user_id | UUID | FK | Không | `user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE` |
| filename | TEXT |  | Không | `filename TEXT NOT NULL` |
| file_type | TEXT |  | Không | `file_type TEXT NOT NULL` |
| storage_key | TEXT |  | Không | `storage_key TEXT NOT NULL` |
| full_text | TEXT |  | Có | `full_text TEXT` |
| status | TEXT |  | Không | `status TEXT NOT NULL DEFAULT 'pending'` |
| message | TEXT |  | Có | `message TEXT` |
| chunk_count | INTEGER |  | Không | `chunk_count INTEGER NOT NULL DEFAULT 0` |
| analysis | JSONB |  | Có | `analysis JSONB` |
| risks | JSONB |  | Có | `risks JSONB` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |
| updated_at | TIMESTAMPTZ |  | Không | `updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |
| current_version_id | TEXT |  | Có | `current_version_id TEXT` |

### contract_chunks

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| id | BIGSERIAL | PK | Không | `id BIGSERIAL PRIMARY KEY` |
| contract_id | TEXT | FK | Không | `contract_id TEXT NOT NULL REFERENCES uploaded_contracts(contract_id) ON DELETE CASCADE` |
| chunk_index | INTEGER |  | Không | `chunk_index INTEGER NOT NULL` |
| clause_number | TEXT |  | Không | `clause_number TEXT NOT NULL` |
| content | TEXT |  | Không | `content TEXT NOT NULL` |
| embedding | vector(1024) |  | Có | `embedding vector(1024)` |

### legal_documents

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| doc_id | TEXT | PK | Không | `doc_id TEXT PRIMARY KEY` |
| doc_num | TEXT |  | Không | `doc_num TEXT NOT NULL` |
| title | TEXT |  | Không | `title TEXT NOT NULL` |
| doc_type | TEXT |  | Không | `doc_type TEXT NOT NULL` |
| majors | TEXT[] |  | Có | `majors TEXT[] DEFAULT '{}'` |
| fields | TEXT[] |  | Có | `fields TEXT[] DEFAULT '{}'` |
| issue_date | DATE |  | Có | `issue_date DATE` |
| eff_from | DATE |  | Có | `eff_from DATE` |
| eff_to | DATE |  | Có | `eff_to DATE` |
| eff_flag | TEXT |  | Có | `eff_flag TEXT` |
| status_flag | SMALLINT |  | Không | `status_flag SMALLINT NOT NULL DEFAULT 0` |
| agency | TEXT |  | Có | `agency TEXT` |
| signer_name | TEXT |  | Có | `signer_name TEXT` |
| signer_title | TEXT |  | Có | `signer_title TEXT` |
| source_url | TEXT |  | Có | `source_url TEXT` |
| full_text | TEXT |  | Có | `full_text TEXT` |
| path | ltree |  | Có | `path ltree` |
| crawled_at | TIMESTAMPTZ |  | Có | `crawled_at TIMESTAMPTZ` |
| updated_at | TIMESTAMPTZ |  | Không | `updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### legal_parts

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| id | BIGSERIAL | PK | Không | `id BIGSERIAL PRIMARY KEY` |
| doc_id | TEXT | FK | Không | `doc_id TEXT NOT NULL REFERENCES legal_documents(doc_id) ON DELETE CASCADE` |
| title | TEXT |  | Không | `title TEXT NOT NULL DEFAULT 'Không có'` |
| content | TEXT |  | Không | `content TEXT NOT NULL DEFAULT 'Không có'` |
| path | ltree |  | Không | `path ltree NOT NULL` |
| parent_path | ltree |  | Có | `parent_path ltree` |
| eff_from | DATE |  | Có | `eff_from DATE` |
| eff_to | DATE |  | Có | `eff_to DATE` |
| eff_flag | TEXT |  | Có | `eff_flag TEXT` |
| status_flag | SMALLINT |  | Không | `status_flag SMALLINT NOT NULL DEFAULT 0` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### legal_chapters

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| id | BIGSERIAL | PK | Không | `id BIGSERIAL PRIMARY KEY` |
| part_id | BIGINT | FK | Không | `part_id BIGINT NOT NULL REFERENCES legal_parts(id) ON DELETE CASCADE` |
| title | TEXT |  | Không | `title TEXT NOT NULL DEFAULT 'Không có'` |
| content | TEXT |  | Không | `content TEXT NOT NULL DEFAULT 'Không có'` |
| path | ltree | UK | Không | `path ltree NOT NULL UNIQUE` |
| parent_path | ltree |  | Có | `parent_path ltree` |
| eff_from | DATE |  | Có | `eff_from DATE` |
| eff_to | DATE |  | Có | `eff_to DATE` |
| eff_flag | TEXT |  | Có | `eff_flag TEXT` |
| status_flag | SMALLINT |  | Không | `status_flag SMALLINT NOT NULL DEFAULT 0` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### legal_sections

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| id | BIGSERIAL | PK | Không | `id BIGSERIAL PRIMARY KEY` |
| chapter_id | BIGINT | FK | Không | `chapter_id BIGINT NOT NULL REFERENCES legal_chapters(id) ON DELETE CASCADE` |
| title | TEXT |  | Không | `title TEXT NOT NULL DEFAULT 'Không có'` |
| content | TEXT |  | Không | `content TEXT NOT NULL DEFAULT 'Không có'` |
| path | ltree | UK | Không | `path ltree NOT NULL UNIQUE` |
| parent_path | ltree |  | Có | `parent_path ltree` |
| eff_from | DATE |  | Có | `eff_from DATE` |
| eff_to | DATE |  | Có | `eff_to DATE` |
| eff_flag | TEXT |  | Có | `eff_flag TEXT` |
| status_flag | SMALLINT |  | Không | `status_flag SMALLINT NOT NULL DEFAULT 0` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### legal_sub_sections

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| id | BIGSERIAL | PK | Không | `id BIGSERIAL PRIMARY KEY` |
| section_id | BIGINT | FK | Không | `section_id BIGINT NOT NULL REFERENCES legal_sections(id) ON DELETE CASCADE` |
| title | TEXT |  | Không | `title TEXT NOT NULL DEFAULT 'Không có'` |
| content | TEXT |  | Không | `content TEXT NOT NULL DEFAULT 'Không có'` |
| path | ltree | UK | Không | `path ltree NOT NULL UNIQUE` |
| parent_path | ltree |  | Có | `parent_path ltree` |
| eff_from | DATE |  | Có | `eff_from DATE` |
| eff_to | DATE |  | Có | `eff_to DATE` |
| eff_flag | TEXT |  | Có | `eff_flag TEXT` |
| status_flag | SMALLINT |  | Không | `status_flag SMALLINT NOT NULL DEFAULT 0` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### legal_articles

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| id | BIGSERIAL | PK | Không | `id BIGSERIAL PRIMARY KEY` |
| sub_section_id | BIGINT | FK | Không | `sub_section_id BIGINT NOT NULL REFERENCES legal_sub_sections(id) ON DELETE CASCADE` |
| title | TEXT |  | Không | `title TEXT NOT NULL` |
| content | TEXT |  | Không | `content TEXT NOT NULL DEFAULT 'Không có'` |
| path | ltree | UK | Không | `path ltree NOT NULL UNIQUE` |
| parent_path | ltree |  | Có | `parent_path ltree` |
| eff_from | DATE |  | Có | `eff_from DATE` |
| eff_to | DATE |  | Có | `eff_to DATE` |
| eff_flag | TEXT |  | Có | `eff_flag TEXT` |
| status_flag | SMALLINT |  | Không | `status_flag SMALLINT NOT NULL DEFAULT 0` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### legal_clauses

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| id | BIGSERIAL | PK | Không | `id BIGSERIAL PRIMARY KEY` |
| article_id | BIGINT | FK | Không | `article_id BIGINT NOT NULL REFERENCES legal_articles(id) ON DELETE CASCADE` |
| title | TEXT |  | Không | `title TEXT NOT NULL` |
| content | TEXT |  | Không | `content TEXT NOT NULL DEFAULT 'Không có'` |
| path | ltree | UK | Không | `path ltree NOT NULL UNIQUE` |
| parent_path | ltree |  | Có | `parent_path ltree` |
| eff_from | DATE |  | Có | `eff_from DATE` |
| eff_to | DATE |  | Có | `eff_to DATE` |
| eff_flag | TEXT |  | Có | `eff_flag TEXT` |
| status_flag | SMALLINT |  | Không | `status_flag SMALLINT NOT NULL DEFAULT 0` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### legal_points

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| id | BIGSERIAL | PK | Không | `id BIGSERIAL PRIMARY KEY` |
| clause_id | BIGINT | FK | Không | `clause_id BIGINT NOT NULL REFERENCES legal_clauses(id) ON DELETE CASCADE` |
| symbol | VARCHAR(10) |  | Không | `symbol VARCHAR(10) NOT NULL` |
| title | TEXT |  | Không | `title TEXT NOT NULL DEFAULT 'Không có'` |
| content | TEXT |  | Không | `content TEXT NOT NULL DEFAULT 'Không có'` |
| path | ltree | UK | Không | `path ltree NOT NULL UNIQUE` |
| parent_path | ltree |  | Có | `parent_path ltree` |
| eff_from | DATE |  | Có | `eff_from DATE` |
| eff_to | DATE |  | Có | `eff_to DATE` |
| eff_flag | TEXT |  | Có | `eff_flag TEXT` |
| status_flag | SMALLINT |  | Không | `status_flag SMALLINT NOT NULL DEFAULT 0` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### legal_embeddings

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| id | BIGSERIAL | PK | Không | `id BIGSERIAL PRIMARY KEY` |
| doc_id | TEXT | FK | Không | `doc_id TEXT NOT NULL REFERENCES legal_documents(doc_id) ON DELETE CASCADE` |
| chunk_type | TEXT |  | Không | `chunk_type TEXT NOT NULL DEFAULT 'body' CHECK (chunk_type IN ( 'body', 'preamble', 'effectivity', 'appendix', 'signature', 'other' ))` |
| chunk_text | TEXT |  | Không | `chunk_text TEXT NOT NULL` |
| embedding | vector(1024) |  | Có | `embedding vector(1024)` |
| is_effective | BOOLEAN |  | Không | `is_effective BOOLEAN NOT NULL DEFAULT TRUE` |
| tsv | tsvector |  | Có | `tsv tsvector GENERATED ALWAYS AS ( to_tsvector('simple', coalesce(chunk_text, '')) ) STORED` |
| path | ltree | UK | Không | `path ltree NOT NULL UNIQUE` |
| root_path | ltree |  | Có | `root_path ltree` |
| source_element_id | TEXT |  | Có | `source_element_id TEXT` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### legal_document_relations

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| id | BIGSERIAL | PK | Không | `id BIGSERIAL PRIMARY KEY` |
| from_doc_id | TEXT | FK | Không | `from_doc_id TEXT NOT NULL REFERENCES legal_documents(doc_id) ON DELETE CASCADE` |
| to_doc_id | TEXT | FK | Không | `to_doc_id TEXT NOT NULL REFERENCES legal_documents(doc_id) ON DELETE CASCADE` |
| relation_type | TEXT |  | Không | `relation_type TEXT NOT NULL` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### legal_path_relations

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| id | BIGSERIAL | PK | Không | `id BIGSERIAL PRIMARY KEY` |
| source_path | ltree |  | Không | `source_path ltree NOT NULL` |
| target_path | ltree |  | Không | `target_path ltree NOT NULL` |
| ref_type | VARCHAR(50) |  | Không | `ref_type VARCHAR(50) NOT NULL DEFAULT 'dan_chieu'` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### contract_versions

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| version_id | TEXT | PK | Không | `version_id TEXT PRIMARY KEY` |
| contract_id | TEXT | FK | Không | `contract_id TEXT NOT NULL REFERENCES uploaded_contracts(contract_id) ON DELETE CASCADE` |
| parent_id | TEXT | FK | Có | `parent_id TEXT REFERENCES contract_versions(version_id)` |
| full_text | TEXT |  | Không | `full_text TEXT NOT NULL` |
| reason | TEXT |  | Không | `reason TEXT NOT NULL` |
| conversation_id | TEXT |  | Có | `conversation_id TEXT` |
| changes | JSONB |  | Không | `changes JSONB NOT NULL DEFAULT '[]'` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### contract_reports

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| report_id | TEXT | PK | Không | `report_id TEXT PRIMARY KEY` |
| contract_id | TEXT | FK | Không | `contract_id TEXT NOT NULL REFERENCES uploaded_contracts(contract_id) ON DELETE CASCADE` |
| version_id | TEXT | FK | Không | `version_id TEXT NOT NULL REFERENCES contract_versions(version_id)` |
| analysis | JSONB |  | Không | `analysis JSONB NOT NULL` |
| risks | JSONB |  | Không | `risks JSONB NOT NULL` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### contract_version_chunks

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| version_id | TEXT | PK, FK | Không | `version_id TEXT NOT NULL REFERENCES contract_versions(version_id) ON DELETE CASCADE` |
| contract_id | TEXT | FK | Không | `contract_id TEXT NOT NULL REFERENCES uploaded_contracts(contract_id) ON DELETE CASCADE` |
| chunk_index | INTEGER | PK | Không | `chunk_index INTEGER NOT NULL` |
| clause_number | TEXT |  | Không | `clause_number TEXT NOT NULL` |
| content | TEXT |  | Không | `content TEXT NOT NULL` |
| embedding | vector(1024) |  | Có | `embedding vector(1024)` |

### contract_conversations

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| conversation_id | TEXT | PK | Không | `conversation_id TEXT PRIMARY KEY` |
| contract_id | TEXT | FK | Không | `contract_id TEXT NOT NULL REFERENCES uploaded_contracts(contract_id) ON DELETE CASCADE` |
| thread_id | TEXT | UK | Không | `thread_id TEXT NOT NULL UNIQUE` |
| title | TEXT |  | Không | `title TEXT NOT NULL DEFAULT 'Cuộc trò chuyện mới'` |
| perspective | TEXT |  | Không | `perspective TEXT NOT NULL DEFAULT 'neutral' CHECK(perspective IN ('neutral','party_a','party_b'))` |
| version_id | TEXT | FK | Không | `version_id TEXT NOT NULL REFERENCES contract_versions(version_id)` |
| busy | BOOLEAN |  | Không | `busy BOOLEAN NOT NULL DEFAULT FALSE` |
| busy_token | TEXT |  | Có | `busy_token TEXT` |
| updated_at | TIMESTAMPTZ |  | Không | `updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### contract_proposals

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| proposal_id | TEXT | PK | Không | `proposal_id TEXT PRIMARY KEY` |
| contract_id | TEXT | FK | Không | `contract_id TEXT NOT NULL REFERENCES uploaded_contracts(contract_id) ON DELETE CASCADE` |
| conversation_id | TEXT | FK | Không | `conversation_id TEXT NOT NULL REFERENCES contract_conversations(conversation_id)` |
| version_id | TEXT | FK | Không | `version_id TEXT NOT NULL REFERENCES contract_versions(version_id)` |
| payload | JSONB |  | Không | `payload JSONB NOT NULL` |
| applied_version_id | TEXT | FK | Có | `applied_version_id TEXT REFERENCES contract_versions(version_id)` |
| created_at | TIMESTAMPTZ |  | Không | `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

### contract_applications

| Cột | Kiểu PostgreSQL | Khóa | Nullable | Khai báo trong schema |
|---|---|---|---|---|
| operation_id | TEXT | PK | Không | `operation_id TEXT PRIMARY KEY` |
| contract_id | TEXT | FK | Không | `contract_id TEXT NOT NULL REFERENCES uploaded_contracts(contract_id) ON DELETE CASCADE` |
| fingerprint | TEXT |  | Không | `fingerprint TEXT NOT NULL` |
| attempt_id | TEXT |  | Không | `attempt_id TEXT NOT NULL` |
| status | TEXT |  | Không | `status TEXT NOT NULL CHECK(status IN ('running','failed','complete'))` |
| result | JSONB |  | Có | `result JSONB` |
| updated_at | TIMESTAMPTZ |  | Không | `updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

Nguồn: [schema.sql](../../schema.sql). Tái tạo nguồn ERD: `node docs/erd/generate.cjs`. SQL gốc và DB không bị thay đổi.
