"""Provisional, source-backed temporal overlay. Never rewrites released gold."""
from __future__ import annotations

import re
import json

from evaluation.dual_benchmark import ALQAC, DEFAULT_OUT, append, digest, dump, rows
from evaluation.dual_judge import client_and_model, complete
from evaluation.fetch_eval_sources import SOURCES

SOURCE_MAP = {
    'Bộ luật dân sự': 'civil_gazette_pdf',
    'Hiến pháp': 'constitution_2025',
    'Luật Bảo vệ môi trường': 'environment_2026',
    'Luật Du lịch': 'tourism_gazette_pdf',
    'Luật Giáo dục': 'education_2026',
    'Luật Hôn nhân và gia đình': 'family_2025',
    'Luật Phòng, chống ma túy': 'drug_2025_pdf',
    'Luật Thanh niên': 'youth_2025',
    'Luật Tiếp cận thông tin': 'information_gazette_pdf',
    'Luật Trọng tài thương mại': 'arbitration_2025',
    'Luật Viên chức': 'public_employee_2019',
    'Luật Điện ảnh': 'cinema_2022',
}


def articles(text):
    matches = list(re.finditer(r'(?m)^\s*Điều\s+(\d+)(?:\s*\.|[ \t]*$)', text))
    result = {}
    for i, match in enumerate(matches):
        # Consolidations can quote amendment articles again in their endnotes.
        result.setdefault(match[1], text[match.start():matches[i + 1].start()
                          if i + 1 < len(matches) else match.end() + 5000])
    return result


def source_url(name):
    return SOURCES.get(name, SOURCES.get(name.removesuffix('_pdf')))


def payloads(out=DEFAULT_OUT):
    inputs = {r['id']: r for r in rows(ALQAC / 'inputs.jsonl')}
    evidence = out / 'evidence'
    laws = json.loads((ALQAC / 'raw/law.json').read_text(encoding='utf-8'))
    old = {(law['id'], str(a['id'])): a['text'] for law in laws for a in law['articles']}
    result = []
    for gold in rows(ALQAC / 'gold.jsonl'):
        uid = gold['question_id']
        source_rows, missing = [], []
        for ref in gold['relevant_articles']:
            name = SOURCE_MAP[ref['law_id']]
            path = evidence / (name + '.txt')
            text = path.read_text(encoding='utf-8') if path.exists() else ''
            part = articles(text).get(str(ref['article_id']))
            if not part:
                missing.append(ref)
            else:
                source_rows.append({'law': ref['law_id'], 'article': ref['article_id'],
                    'source': name, 'url': source_url(name), 'sha256_text': digest(path), 'text': part})
        if any(r['law_id'] == 'Luật Giáo dục' for r in gold['relevant_articles']):
            t = (evidence / 'teacher_2025.txt').read_text(encoding='utf-8')
            relevant = articles(t)
            excerpt = '\n'.join(relevant[k] for k in ['8', '9', '13', '28', '41'] if k in relevant)
            # The HTML omits the heading of Article 4 but retains its definition body.
            start = t.find('Trong Luật này, các từ ngữ dưới đây được hiểu như sau:')
            if start >= 0:
                excerpt += '\n' + t[start:start + 4500]
            source_rows.append({'source': 'teacher_2025', 'url': SOURCES['teacher_2025'], 'text': excerpt})
        result.append({'id': uid, 'question': inputs[uid]['question'], 'question_type': gold['question_type'],
            'original_answer': gold['answer'], 'original_refs': gold['relevant_articles'],
            'benchmark_old_articles': [old.get((r['law_id'], str(r['article_id'])), '') for r in gold['relevant_articles']],
            'official_source_excerpts': source_rows, 'missing_sources': missing,
            'as_of_date': '2026-01-15'})
    return result


def main(supplement=False):
    out = DEFAULT_OUT
    client, model = client_and_model()
    path = out / ('temporal_source_completion.jsonl' if supplement else 'temporal_audit.jsonl')
    done = {r['id'] for r in rows(path)}
    prompt = ('Rà soát nhãn gốc ALQAC bằng ĐÚNG các đoạn nguồn chính thức trong payload, tại 15/01/2026. '
        'Không được dùng kiến thức tự nhớ hoặc coi việc luật sửa đổi là bằng chứng đáp án đổi. '
        'Các VBHN giáo dục 72/2026 và môi trường 98/2026 tuy ban hành sau mốc nhưng mọi luật sửa đổi '
        'liệt kê đã có hiệu lực không muộn hơn 01/01/2026. Luật Viên chức 129/2025 chỉ có hiệu lực '
        '01/07/2026 nên KHÔNG áp dụng ở mốc này. Luật Nhà giáo 73/2025 hiệu lực 01/01/2026. '
        'Điều 67,69,70,72 Luật Giáo dục bị bãi bỏ: dùng Luật Nhà giáo khi phù hợp, '
        'không mặc định rằng đáp án trắc nghiệm đã đổi. Nếu nhiều phương án đúng/sai, '
        'đề thiếu điều kiện, hoặc luật mới có ngoại lệ làm đáp án tuyệt đối không chắc, đánh ambiguous. '
        'Với tình huống có ngày xảy ra trong quá khứ, nêu cần xét luật tại sự kiện, không áp dụng hồi tố. '
        'Phân biệt lỗi nhãn gốc với thay đổi do luật mới bằng benchmark_old_articles. '
        'Không độc thoại hay cân nhắc trong reason: chỉ ghi kết luận và căn cứ, tối đa 100 từ. '
        'Trả JSON {"status":"same|changed|ambiguous|unverified", "current_answer":string|null, '
        '"change_cause":"law_change|gold_dispute|none|unknown", '
        '"basis_changed":boolean, "reason":string, "current_refs": [string]}. '
        'current_answer là Đúng/Sai hoặc A/B/C/D hoặc đáp án ngắn theo loại câu; same phải giữ original_answer. '
        'changed chỉ khi các nguồn thực sự chứng minh đáp án khác, không chỉ điều dẫn thay đổi. '
        'Nếu chứng cứ không đủ thì unverified. Đây là rà soát AI sơ bộ, không có chuyên gia xác nhận.')
    for item in payloads(out):
        if supplement and item['id'] not in {r['id'] for r in rows(out / 'temporal_audit.jsonl') if r.get('missing_sources')}:
            continue
        if item['id'] in done:
            continue
        if item['missing_sources']:
            result = {'status': 'unverified', 'current_answer': None, 'basis_changed': False,
                'change_cause': 'unknown',
                'reason': 'Chưa trích được toàn văn điều từ nguồn chính thức; không suy đoán nhãn hiện hành.',
                'current_refs': []}
            tokens = None
        else:
            try:
                result, tokens = complete(client, model, item, prompt)
            except Exception as exc:
                if type(exc).__name__ != 'BadRequestError':
                    raise
                result, tokens = {'status': 'unverified', 'current_answer': None, 'basis_changed': False,
                    'change_cause': 'unknown', 'current_refs': [],
                    'reason': 'Bộ rà soát không trả JSON hợp lệ; giữ chưa xác minh thay vì suy đoán.'}, None
            assert result['status'] in ['same', 'changed', 'ambiguous', 'unverified']
            assert type(result['basis_changed']) is bool
            if result['status'] == 'same':
                assert result['current_answer'] == item['original_answer']
        append(path, {'id': item['id'], 'model': model, 'tokens': tokens, 'human_verified': False,
            'original_answer': item['original_answer'], 'as_of_date': item['as_of_date'],
            'audit_version': 2, 'prompt_sha256': __import__('hashlib').sha256(prompt.encode()).hexdigest(),
            'source_urls': sorted({r['url'] for r in item['official_source_excerpts'] if r.get('url')}),
            'missing_sources': item['missing_sources'], **result})
        print(item['id'], result['status'], flush=True)
    dump(out / 'TEMPORAL_METHOD.json', {'date': '2026-01-15', 'human_verified': False,
        'method': 'Separate source-excerpt audit; original gold immutable; ambiguous and missing evidence retained.',
        'scope': 'Referenced provisions only, not an exhaustive legal-opinion or all implementing decrees.',
        'code_sha256': digest(__import__('pathlib').Path(__file__))})


if __name__ == '__main__':
    import sys
    main(supplement='--supplement' in sys.argv)
