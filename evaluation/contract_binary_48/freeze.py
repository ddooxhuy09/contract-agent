"""Freeze the manually source-reviewed synthetic packet before inference."""
import json

from evaluation.contract_binary_48.build import OUT, dump, sha
from evaluation.dual_benchmark import validate_contracts


def main():
    target = OUT / 'FROZEN.json'
    if target.exists():
        frozen = json.loads(target.read_text(encoding='utf-8'))
        assert all(sha(OUT / n) == h for n, h in frozen['files'].items())
        print('Already frozen; hashes verified')
        return
    _, gold = validate_contracts()
    assert (OUT / 'SOURCE_REVIEW.md').exists()
    for r in gold:
        r['review_status'] = 'ai_source_checked_two_passes_same_session_not_independent'
        r['review_notes'] = 'SOURCE_REVIEW.md; no human/expert validation'
    (OUT / 'gold.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in gold), encoding='utf-8', newline='\n')
    preview = OUT / 'PREVIEW.md'
    text = preview.read_text(encoding='utf-8').replace('bản chờ kiểm nguồn', 'đã kiểm nguồn bằng AI, chưa có chuyên gia duyệt')
    preview.write_text(text, encoding='utf-8', newline='\n')
    names = ['inputs.jsonl', 'gold.jsonl', 'PREVIEW.md', 'SOURCE_REVIEW.md']
    dump(target, {'status': 'frozen_synthetic_ai_reviewed_not_expert_gold', 'as_of_date': '2026-01-15',
                  'n': 48, 'pairs': 24, 'expert_validated': False,
                  'files': {n: sha(OUT / n) for n in names}})
    print('Frozen 48 questions / 24 pairs; source review retained')


if __name__ == '__main__':
    main()
