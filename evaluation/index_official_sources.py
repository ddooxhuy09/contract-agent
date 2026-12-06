"""Index complete official instruments into the isolated corpus, never benchmark answers.

The document list records source/version identity. No question IDs, labels or gold are read.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import os
import re

from evaluation.dual_benchmark import DEFAULT_OUT, dump
from evaluation.fetch_eval_sources import SOURCES

OUT = DEFAULT_OUT.with_name(DEFAULT_OUT.name + '_v2')
# name, statutory number, title, version effective from, known full expiry
DOCUMENTS = [
    ('family_2025', '52/2014/QH13', 'Luật Hôn nhân và gia đình', '2025-07-01', None),
    ('arbitration_2025', '54/2010/QH12', 'Luật Trọng tài thương mại', '2025-07-01', None),
    ('youth_2025', '57/2020/QH14', 'Luật Thanh niên', '2025-07-01', None),
    ('drug_2025_pdf', '73/2021/QH14', 'Luật Phòng, chống ma túy', '2025-07-01', '2026-07-01'),
    ('education_2026', '43/2019/QH14', 'Luật Giáo dục', '2026-01-01', None),
    ('environment_2026', '72/2020/QH14', 'Luật Bảo vệ môi trường', '2026-01-01', None),
    ('public_employee_2019', '58/2010/QH12', 'Luật Viên chức', '2020-07-01', '2026-07-01'),
    ('tourism_gazette_pdf', '09/2017/QH14', 'Luật Du lịch', '2018-01-01', None),
    ('constitution_2025', 'Hiến pháp 2013', 'Hiến pháp nước Cộng hòa xã hội chủ nghĩa Việt Nam', '2025-06-16', None),
    ('teacher_2025', '73/2025/QH15', 'Luật Nhà giáo', '2026-01-01', None),
]


def split_articles(text):
    headings = list(re.finditer(r'(?m)^\s*Điều\s+(\d+)(?:\s*\.|[ \t]*$)', text))
    result = {}
    for i, match in enumerate(headings):
        body = text[match.start():headings[i + 1].start() if i + 1 < len(headings) else len(text)].strip()
        if match[1] not in result and not re.search(r'được bãi bỏ', body[:90], re.I):
            result[match[1]] = body
    return result


def source_text(name):
    path = DEFAULT_OUT / 'evidence' / (name + '.pdf')
    if path.exists():
        import pdfplumber
        with pdfplumber.open(path) as document:
            sizes = Counter(round(c['size'], 1) for page in document.pages[:3]
                            for c in page.chars if c.get('upright'))
            main_size = sizes.most_common(1)[0][0]
            pages = [page.filter(lambda c: c.get('object_type') != 'char' or
                     (c.get('upright', True) and c['size'] >= main_size - .3)).extract_text() or ''
                     for page in document.pages]
        text = '\n\n'.join(pages)
        text = re.sub(r'(?m)^.*CÔNG BÁO/.*$', '', text)
        text = re.sub(r'(?m)^\s*\d{1,3}\s*$', '', text)
    else:
        path = DEFAULT_OUT / 'evidence' / (name + '.txt')
        text = path.read_text(encoding='utf-8')
        start = text.find('Điều 1. Phạm vi điều chỉnh')
        assert start >= 0
        end = text.find('Tham khảo thêm', start)
        text = text[start:end if end >= 0 else None]
        if name == 'teacher_2025':
            text = text.replace('Trong Luật này, các từ ngữ dưới đây được hiểu như sau:',
                                'Điều 4. Giải thích từ ngữ\nTrong Luật này, các từ ngữ dưới đây được hiểu như sau:', 1)
    return text, path


def main():
    assert os.environ.get('CONTRACTLENS_EVAL_ISOLATED') == '1'
    from app.infrastructure.container import build_container
    from app.application.use_cases.legal_ingest import IngestLegalDocument
    from app.infrastructure.db.connection import transaction
    cont = build_container()
    ingest = IngestLegalDocument(cont.legal_docs, cont.legal_chunks, cont.embedder)
    manifest_path = OUT / 'OFFICIAL_CORPUS_ADDITIONS.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.exists() else []
    for name, number, title, eff_from, eff_to in DOCUMENTS:
        if any(r['name'] == name for r in manifest):
            continue
        text, path = source_text(name)
        articles = split_articles(text)
        assert len(articles) >= 30, (name, len(articles))
        doc_id = 'official_version_' + name
        chunks = []
        for article, body in articles.items():
            # Bound embedding input while repeating the actual article heading for every segment.
            lines = body.splitlines(); heading = lines[0]; buf = []
            for line in lines[1:] + ['']:
                if buf and (sum(map(len, buf)) + len(line) > 1600 or line == ''):
                    idx = sum(c['path'].startswith(f'{doc_id}.D{article}.') for c in chunks) + 1
                    chunks.append({'path': f'{doc_id}.D{article}.K{idx}', 'root_path': f'{doc_id}.D{article}',
                        'chunk_text': title + '\n' + heading + '\n' + '\n'.join(buf), 'is_effective': True})
                    buf = []
                if line:
                    buf.append(line)
        # Only inserts dedicated source-version IDs; existing corpus content and flags stay unchanged.
        url = SOURCES.get(name, SOURCES.get(name.removesuffix('_pdf')))
        metadata = {'doc_id': doc_id, 'doc_num': number, 'title': title + ' — bản nguồn chính thức',
            'doc_type': 'Hiến pháp' if name == 'constitution_2025' else 'Luật', 'eff_from': eff_from,
            'eff_to': eff_to, 'status_flag': 1, 'source_url': url, 'full_text': text}
        print('indexing', name, len(articles), len(chunks), flush=True)
        with transaction():
            result = ingest.execute(metadata, chunks)
        manifest.append({'name': name, 'statutory_number': number, 'source_url': url,
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'version_effective_from': eff_from,
            'known_expiry': eff_to, 'source_file': str(path), **result})
        dump(manifest_path, manifest)
        print('indexed', name, result['chunk_count'], flush=True)


if __name__ == '__main__':
    main()
