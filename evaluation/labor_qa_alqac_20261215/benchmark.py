"""Build/check/freeze and score the self-authored ALQAC-format labour QA suite."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata

from evaluation.dual_judge import explicit_label

DATASET = Path(__file__).resolve().parent
DATE = '2026-12-15'
KINDS = {'Đúng/Sai': 48, 'Trắc nghiệm': 43, 'Tự luận': 9}
TOPICS = {
    'Giao kết, loại hợp đồng, phụ lục, giấy tờ': (6, 5, 1),
    'Thử việc': (4, 3, 1),
    'Tiền lương, khấu trừ, chậm trả': (7, 6, 1),
    'Giờ làm, làm thêm, nghỉ giữa giờ': (6, 5, 1),
    'Nghỉ phép, nghỉ lễ, nghỉ việc riêng': (5, 4, 1),
    'Nghỉ việc, báo trước, thanh toán và bàn giao': (6, 5, 1),
    'Kỷ luật, bồi thường, đào tạo nghề': (4, 3, 1),
    'BHXH: tham gia, ốm đau, thai sản': (4, 5, 1),
    'BHYT: tham gia và quyền lợi thường gặp': (3, 3, 0),
    'BHTN và trợ cấp thất nghiệp': (3, 4, 1),
}
LAWS = {
    'labor': ('Bộ luật Lao động số 45/2019/QH14 (đã sửa đổi)', '18/VBHN-VPQH ngày 12/02/2026'),
    'social': ('Luật Bảo hiểm xã hội số 41/2024/QH15 (đã sửa đổi)', '19/VBHN-VPQH ngày 12/02/2026'),
    'health': ('Luật Bảo hiểm y tế số 25/2008/QH12 (đã sửa đổi)', '40/VBHN-VPQH ngày 16/03/2026'),
    'employment': ('Luật Việc làm số 74/2025/QH15', 'Luật gốc, hiệu lực 01/01/2026'),
}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def rows(path):
    return [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines() if x.strip()]


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def write_rows(path, value):
    path.write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in value), encoding='utf-8')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def to_input(question):
    """Only released question fields reach the production QA runner."""
    text = question['text']
    if question.get('choices'):
        text += '\n' + '\n'.join(f'{k}. {question["choices"][k]}' for k in 'ABCD')
    return {'id': question['question_id'], 'question_type': question['question_type'],
            'question': text, 'as_of_date': DATE}


def source_articles(key):
    text = (DATASET / 'sources' / (key + '.txt')).read_text(encoding='utf-8')
    # The signed PDFs repeat page headers; preserve the untouched PDF/text alongside these excerpts.
    text = re.sub(r'(?m)^\s*CÔNG BÁO/[^\n]*\n\s*\d+\s*\n', '\n', text)
    matches = list(re.finditer(r'(?m)^\s*Điều\s+(\d+)\.', text))
    articles = {}
    for i, match in enumerate(matches):
        number = match[1]
        excerpt = text[match.start():matches[i + 1].start() if i + 1 < len(matches) else len(text)].strip()
        articles.setdefault(number, excerpt)
    return articles


def build():
    if (DATASET / 'FROZEN.json').exists():
        raise ValueError('Dataset frozen; create a new version instead of overwriting it')
    from .authoring import CASES

    sources = {s['key']: s for s in read(DATASET / 'sources/MANIFEST.json')}
    articles = {key: source_articles(key) for key in LAWS}
    counters = Counter()
    questions, gold, details, rubrics = [], [], [], []
    prefixes = {'Đúng/Sai': 'DS', 'Trắc nghiệm': 'TN', 'Tự luận': 'TL'}
    for case in CASES:
        kind = case['kind']
        counters[kind] += 1
        uid = f'LD-{prefixes[kind]}-{counters[kind]:02d}'
        q = {'question_id': uid, 'question_type': kind, 'text': case['text']}
        if kind == 'Trắc nghiệm':
            q['choices'] = case['choices']
        refs, evidence = [], []
        for ref in case['refs']:
            key, number = ref.split(':')
            assert number in articles[key], ref
            refs.append({'law_id': LAWS[key][0], 'article_id': number})
            evidence.append({'law_id': LAWS[key][0], 'article_id': number,
                             'source_key': key, 'source_url': sources[key]['url'],
                             'consolidated_version': LAWS[key][1],
                             'quote': articles[key][number], 'as_of_date': DATE})
        questions.append(q)
        gold.append({**q, 'relevant_articles': refs, 'answer': case['answer']})
        details.append({'id': uid, 'topic': case['topic'], 'as_of_date': DATE,
                        'rationale': case['explanation'], 'evidence': evidence,
                        'origin_ids': case['origins'],
                        'origin_kind': 'adapted_prior_scenario' if case['origins'] else 'new_authored',
                        'review_status': 'AI_checked_official_sources_not_expert_gold',
                        'independent_holdout': False})
        if kind == 'Tự luận':
            rubrics.append({'id': uid, 'required_points': case['required_points'],
                            'policy': 'All required points must be covered without a material contradiction; semantic grading, not keyword matching.'})
    dump(DATASET / 'private_test.json', questions)
    dump(DATASET / 'private_test_GOLD.json', gold)
    write_rows(DATASET / 'inputs.jsonl', [to_input(q) for q in questions])
    write_rows(DATASET / 'gold.jsonl', gold)
    write_rows(DATASET / 'review.jsonl', details)
    write_rows(DATASET / 'rubrics.jsonl', rubrics)
    # This file supplies references only to the post-inference judge, never to retrieval/QA.
    (DATASET / 'raw').mkdir(exist_ok=True)
    used = {(e['source_key'], e['article_id']) for d in details for e in d['evidence']}
    dump(DATASET / 'raw/law.json', [
        {'id': LAWS[key][0], 'articles': [{'id': n, 'text': articles[key][n]}
         for n in sorted({n for k, n in used if k == key}, key=int)]} for key in LAWS])
    preview = ['# 100 câu lao động–bảo hiểm theo định dạng ALQAC',
               f'Mốc pháp luật: {DATE}. Tự xây, không phải ALQAC chính thức. Không chứa đáp án.']
    answers = ['# Đáp án và nguồn — tách khỏi đề', 'Nhãn AI kiểm nguồn, chưa được chuyên gia duyệt.']
    for q, g, d in zip(questions, gold, details):
        preview += [f'## {q["question_id"]} — {q["question_type"]} — {d["topic"]}', q['text']]
        if q.get('choices'):
            preview += [f'{k}. {v}' for k, v in q['choices'].items()]
        answers += [f'## {q["question_id"]}', f'**Đáp án:** {g["answer"]}', d['rationale'],
                    *[f'- [{e["law_id"]}, Điều {e["article_id"]}]({e["source_url"]})' for e in d['evidence']]]
    (DATASET / 'PREVIEW.md').write_text('\n\n'.join(preview) + '\n', encoding='utf-8')
    (DATASET / 'ANSWER_KEY.md').write_text('\n\n'.join(answers) + '\n', encoding='utf-8')
    check(require_frozen=False)


def check(*, require_frozen=True):
    questions = read(DATASET / 'private_test.json')
    refs, inputs, details = rows(DATASET / 'gold.jsonl'), rows(DATASET / 'inputs.jsonl'), rows(DATASET / 'review.jsonl')
    assert len(questions) == len(refs) == len(inputs) == len(details) == 100
    assert refs == read(DATASET / 'private_test_GOLD.json')
    assert len({q['question_id'] for q in questions}) == 100
    assert Counter(q['question_type'] for q in questions) == KINDS
    assert Counter(g['answer'] for g in refs if g['question_type'] == 'Đúng/Sai') == {'Đúng': 24, 'Sai': 24}
    assert len({unicodedata.normalize('NFC', q['text']).casefold() for q in questions}) == 100
    assert {d['topic'] for d in details} == set(TOPICS)
    for topic, counts in TOPICS.items():
        actual = Counter(q['question_type'] for q, d in zip(questions, details) if d['topic'] == topic)
        assert tuple(actual[k] for k in KINDS) == counts, (topic, actual)
    for q, g, inp, d in zip(questions, refs, inputs, details):
        expected = {'question_id', 'question_type', 'text'} | ({'choices'} if q['question_type'] == 'Trắc nghiệm' else set())
        assert set(q) == expected
        assert g == {**q, 'relevant_articles': g['relevant_articles'], 'answer': g['answer']}
        assert q['question_id'] == d['id'] == inp['id']
        assert inp == to_input(q)
        assert 'Điều 2 đúng hay sai' not in q['text'] and 'chỉ xét' not in q['text'].casefold()
        if q['question_type'] == 'Trắc nghiệm':
            assert set(q['choices']) == set('ABCD') and g['answer'] in tuple('ABCD')
            assert len(set(q['choices'].values())) == 4
        assert g['relevant_articles'] and d['evidence']
        assert d['as_of_date'] == DATE
        for e in d['evidence']:
            assert e['quote'] == source_articles(e['source_key'])[e['article_id']]
    rubrics = rows(DATASET / 'rubrics.jsonl')
    assert {r['id'] for r in rubrics} == {q['question_id'] for q in questions if q['question_type'] == 'Tự luận'}
    assert all(len(r['required_points']) >= 2 for r in rubrics)
    if require_frozen:
        lock = read(DATASET / 'FROZEN.json')
        assert lock['as_of_date'] == DATE
        current = {str(p.relative_to(DATASET)).replace('\\', '/'): digest(p)
                   for p in frozen_paths()}
        assert current == lock['files'], 'Frozen files changed/added/removed: use another dataset version'
    for name, sha in read(DATASET / 'DEPENDENCY_HASHES.json').items():
        assert digest(Path(__file__).resolve().parents[2] / name) == sha, ('Evaluation dependency changed', name)
    for name, sha in read(DATASET / 'LEGACY_HASHES.json').items():
        assert digest(Path(__file__).resolve().parents[2] / name) == sha, ('Legacy dataset changed', name)
    return {'questions': 100, 'types': KINDS, 'as_of_date': DATE,
            'official_ALQAC': False, 'expert_gold': False, 'inference_ran': False}


def frozen_paths():
    return sorted(p for p in DATASET.rglob('*') if p.is_file() and
                  p.name != 'FROZEN.json' and '__pycache__' not in p.parts and
                  p.suffix in {'.json', '.jsonl', '.py', '.md', '.txt', '.pdf', '.html'})


def freeze():
    if (DATASET / 'FROZEN.json').exists():
        return check()
    check(require_frozen=False)
    audit = read(DATASET / 'SOURCE_REVIEW.json')
    assert audit['all_100_reviewed'] is True and audit['unresolved_items'] == []
    dump(DATASET / 'FROZEN.json', {'as_of_date': DATE, 'official_ALQAC': False,
         'expert_gold': False, 'used_for_product_tuning': False,
         'files': {str(p.relative_to(DATASET)).replace('\\', '/'): digest(p) for p in frozen_paths()}})
    return check()


def score(predictions, *, extractions=(), judgements=()):
    """Exact labels for DS/TN; frozen semantic rubric for TL. No answers are generated."""
    refs = rows(DATASET / 'gold.jsonl')
    details = {r['id']: r for r in rows(DATASET / 'review.jsonl')}

    def indexed(items):
        result = {}
        for r in items:
            assert r['id'] not in result, 'Duplicate prediction/audit ID'
            result[r['id']] = r
        assert set(result) <= {r['question_id'] for r in refs}, 'Unknown ID'
        return result

    pred, ext, judge = indexed(predictions), indexed(extractions), indexed(judgements)
    results = []
    for ref in refs:
        uid, kind = ref['question_id'], ref['question_type']
        raw = pred.get(uid, {})
        completed = raw.get('status') == 'completed'
        answer = raw.get('answer', '')
        label = explicit_label(answer, kind) if completed else None
        audit = ext.get(uid, {})
        if label is None and completed and audit.get('label') is not None:
            from evaluation.dual_judge import normalized_quote
            quote = normalized_quote(audit.get('quote', ''))
            if quote and quote in normalized_quote(answer):
                candidate = audit['label']
                if candidate in (('Đúng', 'Sai') if kind == 'Đúng/Sai' else tuple('ABCD') if kind == 'Trắc nghiệm' else ()):
                    label = candidate
        j = judge.get(uid, {})
        if kind == 'Tự luận':
            # Empty/refused answers must not earn points from a stray judge record.
            correct = completed and bool(answer.strip()) and j.get('answer_matches_reference') is True and not j.get('reference_disputed', False)
            decided = completed and bool(answer.strip()) and type(j.get('answer_matches_reference')) is bool
        else:
            correct, decided = label == ref['answer'], label is not None
        results.append({'id': uid, 'question_type': kind, 'topic': details[uid]['topic'],
                        'status': raw.get('status', 'not_run'), 'prediction': label,
                        'correct': bool(correct), 'decided': bool(decided),
                        'citation_correct': j.get('citation_correct'),
                        'supported_by_actual_context': j.get('supported_by_actual_context'),
                        'reference_disputed': j.get('reference_disputed', False)})

    def aggregate(group):
        return {'n': len(group), 'correct': sum(x['correct'] for x in group),
                'accuracy': sum(x['correct'] for x in group) / len(group),
                'completed': sum(x['status'] == 'completed' for x in group),
                'failed': sum(x['status'] == 'failed' for x in group),
                'not_run': sum(x['status'] == 'not_run' for x in group),
                'undecided': sum(not x['decided'] for x in group),
                'citation_correct': sum(x['citation_correct'] is True for x in group),
                'citation_incorrect': sum(x['citation_correct'] is False for x in group),
                'citation_unreviewed': sum(x['citation_correct'] is None for x in group)}

    return {'status': 'AI_reference_not_expert_gold', 'as_of_date': DATE,
            'final': all(r['status'] in {'completed', 'failed'} for r in results) and
                     all(r['decided'] for r in results if r['question_type'] == 'Tự luận' and r['status'] == 'completed'),
            'overall': aggregate(results),
            'by_type': {k: aggregate([r for r in results if r['question_type'] == k]) for k in KINDS},
            'by_topic': {k: aggregate([r for r in results if r['topic'] == k]) for k in TOPICS},
            'results': results, 'note': 'Missing, failed and undecided answers remain in denominators; citation quality is separate. Never select best answers across runs.'}


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['build', 'check', 'freeze', 'score'])
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.action == 'build':
        build()
        print(check(require_frozen=False))
    elif args.action == 'freeze':
        print(freeze())
    elif args.action == 'check':
        print(check())
    else:
        check()
        if args.out is None:
            parser.error('score requires --out with saved general_qa.jsonl')
        optional = lambda name: rows(args.out / name) if (args.out / name).exists() else []
        result = score(rows(args.out / 'general_qa.jsonl'),
                       extractions=optional('general_qa_extraction.jsonl'),
                       judgements=optional('general_qa_judge.jsonl'))
        dump(args.out / 'labor_qa_scores.json', result)
        print(result['overall'])


if __name__ == '__main__':
    main()
