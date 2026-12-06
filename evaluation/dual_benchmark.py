"""Real-system evaluation, frozen inputs, append-only predictions, offline reports.

The generator never loads gold. Run inside the isolated evaluation Docker worker.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import html
import json
import os
import re
import time
import uuid
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = ROOT / 'evaluation/contract_binary_48'
ALQAC = ROOT / 'evaluation/external/alqac2024'
DEFAULT_OUT = ROOT / 'outputs/defense_eval_20261206'
DATE = '2026-01-15'


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8-sig').splitlines() if line.strip()] if path.exists() else []


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf-8', newline='\n')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def append(path, value):
    with path.open('a', encoding='utf-8') as f:
        f.write(json.dumps(value, ensure_ascii=False, default=str) + '\n')
        f.flush()
        os.fsync(f.fileno())


def validate_contracts():
    inp, gold = rows(CONTRACTS / 'inputs.jsonl'), rows(CONTRACTS / 'gold.jsonl')
    assert len(inp) == len(gold) == len({r['id'] for r in inp}) == 48
    assert {r['id'] for r in inp} == {r['id'] for r in gold}
    assert Counter(r['label'] for r in gold) == {'Đúng': 24, 'Sai': 24}
    assert len({r['family'] for r in gold}) == 12
    assert all(set(r) == {'id', 'text', 'question', 'as_of_date'} for r in inp)
    pairs = defaultdict(list)
    for r in gold:
        pairs[r['pair_id']].append(r)
    assert len(pairs) == 24
    for pair in pairs.values():
        assert Counter(r['label'] for r in pair) == {'Đúng': 1, 'Sai': 1}
        good = next(r for r in pair if r['label'] == 'Đúng')
        bad = next(r for r in pair if r['label'] == 'Sai')
        assert good['clause'].replace(good['changed_from'], good['changed_to'], 1) == bad['clause']
    return inp, gold


def prepare_alqac():
    """Separate released question fields from references before any inference."""
    raw = ALQAC / 'raw'
    questions = json.loads((raw / 'private_test.json').read_text(encoding='utf-8-sig'))
    gold = json.loads((raw / 'private_test_GOLD.json').read_text(encoding='utf-8-sig'))
    assert isinstance(questions, list) and isinstance(gold, list)
    assert len(questions) == len(gold) == 100, 'Check official release: expected 100 questions, never pad with train'
    refs = {str(r['question_id']): r for r in gold}
    assert len(refs) == 100
    inputs = []
    for r in questions:
        uid = str(r['question_id'])
        assert uid in refs
        text = r['text']
        if r.get('choices'):
            text += '\n' + '\n'.join(f'{k}. {v}' for k, v in r['choices'].items())
        inputs.append({'id': uid, 'question': text, 'as_of_date': DATE,
                       'question_type': r.get('question_type', refs[uid].get('question_type'))})
    for name, data in [('inputs.jsonl', inputs), ('gold.jsonl', gold)]:
        path = ALQAC / name
        content = ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in data)
        if path.exists() and path.read_text(encoding='utf-8') != content:
            raise ValueError('Existing ALQAC input differs; use another version')
        path.write_text(content, encoding='utf-8', newline='\n')
    dump(ALQAC / 'MANIFEST.json', {'dataset': 'nguyenlab/ALQAC/ALQAC_2024', 'split': 'private_test',
         'source_url': 'https://huggingface.co/datasets/nguyenlab/ALQAC/tree/main/ALQAC_2024',
         'n': 100, 'as_of_date': DATE, 'files': {p.name: digest(p) for p in raw.iterdir() if p.is_file()},
         'note': 'Released gold retained; current-date overlay never replaces benchmark gold.'})
    return {'n': 100, 'types': dict(Counter(r['question_type'] for r in inputs))}


def guard(out):
    assert os.environ.get('CONTRACTLENS_EVAL_ISOLATED') == '1', 'Isolated Docker worker required'
    from app.core.settings import get_settings
    s = get_settings()
    assert s.llm_provider == 'groq'
    out.mkdir(parents=True, exist_ok=True)
    paths = sorted((ROOT / 'app').rglob('*.py')) + [Path(__file__)]
    config = {'provider': s.llm_provider, 'model': s.groq_model, 'embedding_model': s.embedding_model,
              'retrieval_mode': s.legal_retrieval_mode, 'red_flag_llm_verify': s.red_flag_llm_verify,
              'similarity_threshold': s.similarity_threshold,
              'code': {str(p.relative_to(ROOT)): digest(p) for p in paths},
              'inputs': {str(p.relative_to(ROOT)): digest(p) for p in
                         [CONTRACTS / 'inputs.jsonl', ALQAC / 'inputs.jsonl'] if p.exists()}}
    lock = out / 'RUN_LOCK.json'
    if lock.exists():
        assert json.loads(lock.read_text(encoding='utf-8')) == config, 'Code/config/inputs changed: do not mix runs'
    else:
        dump(lock, config)
    return s


def bind():
    from app.infrastructure.container import build_container
    from app.infrastructure.retrieval.context import bind_retrieval
    cont = build_container()
    bind_retrieval(cont.contract_search, cont.legal_search, legal_chunks=cont.legal_chunks, contract_chunks=cont.contract_chunks)
    return cont


async def index_contracts(cont, out):
    from app.document.chunker import chunk_by_clause
    from app.domain.entities.contract import Contract, ContractChunk
    user = cont.users.get_by_email('binary48-20261206@example.invalid') or cont.users.create(
        'binary48-20261206@example.invalid', 'disabled-evaluation-account')
    path = out / 'contract_map.json'
    mapping = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    # Read only neutral inputs. Never read labels while indexing or generating.
    for item in rows(CONTRACTS / 'inputs.jsonl'):
        if item['id'] in mapping:
            continue
        cid = str(uuid.uuid4())
        docs = chunk_by_clause(item['text'], cid)
        assert {'1', '2'} <= {str(d.metadata['clause_number']) for d in docs}, 'Parser lost the target clause'
        vectors = await asyncio.to_thread(cont.embedder.embed_documents, [d.page_content for d in docs])
        cont.contracts.upsert(Contract(contract_id=cid, user_id=user.id, filename=item['id'] + '.txt',
            file_type='.txt', storage_key='binary48/' + item['id'], full_text=item['text'],
            status='parsed', message='synthetic-clause-evaluation', chunk_count=len(docs)))
        cont.contract_chunks.replace_for_contract(cid, [ContractChunk(contract_id=cid,
            chunk_index=d.metadata['chunk_index'], clause_number=d.metadata['clause_number'],
            content=d.page_content, embedding=vectors[i]) for i, d in enumerate(docs)])
        mapping[item['id']] = cid
        dump(path, mapping)
        print('indexed', item['id'], flush=True)
    return mapping


async def generate(stage, out, limit=None):
    s = guard(out)
    if stage != 'general_qa':
        frozen = json.loads((CONTRACTS / 'FROZEN.json').read_text(encoding='utf-8'))
        assert all(digest(CONTRACTS / name) == value for name, value in frozen['files'].items())
    cont = bind()
    from app.agents import qa_agent as qa
    from app.infrastructure.agents.pipelines import LangGraphAnalyzePipeline
    from langgraph.checkpoint.memory import MemorySaver
    async def no_load(*a, **k):
        return ''
    async def no_save(*a, **k):
        return None
    qa.load_qa_memory, qa.save_qa_memory = no_load, no_save
    qa._compiled_graph = qa._graph_builder.compile(checkpointer=MemorySaver())
    mapping = await index_contracts(cont, out) if stage != 'general_qa' else {}
    source = ALQAC if stage == 'general_qa' else CONTRACTS
    items = rows(source / 'inputs.jsonl')
    path = out / (stage + '.jsonl')
    done = {r['id'] for r in rows(path)}
    # Failures are retained. Resume continues missing IDs instead of rerolling answers.
    pending = [r for r in items if r['id'] not in done]
    if limit is not None:
        pending = pending[:limit]
    for item in pending:
        guard(out)
        started = time.perf_counter()
        result = {'id': item['id'], 'stage': stage}
        try:
            cid = mapping.get(item['id'], 'evaluation-no-contract-' + uuid.uuid4().hex)
            if stage == 'workflow':
                analysis, risks = await asyncio.wait_for(LangGraphAnalyzePipeline().run(item['text'], cid, s.llm_provider), timeout=600)
                result.update(analysis=analysis.model_dump(), risks=[r.model_dump() for r in risks],
                              scope='target_clause_2_only; not whole-contract/OCR')
            else:
                state = await asyncio.wait_for(qa._compiled_graph.ainvoke(
                    qa._qa_input(item['question'], cid, s.llm_provider, item['as_of_date']),
                    config={'recursion_limit': 40, 'configurable': {'thread_id': str(uuid.uuid4())}}), timeout=600)
                result.update(answer=state['messages'][-1].content, legal_context=state.get('_legal_context', ''),
                    contract_context=state.get('_contract_context', ''), legal_evidence=state.get('_legal_evidence', []),
                    source_clauses=state.get('source_clauses', []), generation_valid=state.get('_parse_ok', False),
                    needs_clarification=state.get('needs_clarification', False))
            result['status'] = 'completed'
        except Exception as exc:
            result.update(status='failed', error_type=type(exc).__name__)
        result['seconds'] = round(time.perf_counter() - started, 3)
        append(path, result)
        print(stage, item['id'], result['status'], result['seconds'], flush=True)
        if result['status'] == 'failed':
            raise RuntimeError('Stopped after failure; record retained. Inspect before resuming.')


def binary_verdict(answer):
    """Only accept an explicit conclusion, never a stray correct/incorrect mention."""
    cleaned = re.sub(r'[*_`#]', '', str(answer)).strip()
    pattern = r'(?im)^\s*(?:(?:kết luận|nhận định|đáp án|trả lời)\s*[:：-]\s*)?(Đúng|Sai)\b'
    labels = set(re.findall(pattern, cleaned))
    return next(iter(labels)).capitalize() if len(labels) == 1 else None


def workflow_verdict(row):
    if row.get('status') != 'completed':
        return None
    analysis = row.get('analysis') or {}
    if (analysis.get('coverage') or {}).get('chua_kiem', 0):
        return None
    if '2' not in {str(c.get('clause_number')) for c in analysis.get('clauses', [])}:
        return None
    target = [r for r in row.get('risks', []) if re.fullmatch(r'(?:Điều\s*)?2', str(r.get('clause_ref', '')).strip(), re.I)]
    if any(r.get('severity') in ('critical', 'warning') and r.get('finding_type') in
           ('cannot_verify', 'insufficient_facts', 'no_grounding') for r in target):
        return None
    if any(r.get('severity') in ('critical', 'warning') for r in target):
        return 'Sai'
    return 'Đúng'


def classification(records):
    n = len(records)
    tp = sum(r['gold'] == r['prediction'] == 'Sai' for r in records)
    fp = sum(r['gold'] == 'Đúng' and r['prediction'] == 'Sai' for r in records)
    fn = sum(r['gold'] == 'Sai' and r['prediction'] != 'Sai' for r in records)
    tn = sum(r['gold'] == r['prediction'] == 'Đúng' for r in records)
    return {'expected': n, 'correct': tp + tn, 'accuracy': (tp + tn) / n if n else None,
            'explicit_verdicts': sum(r['prediction'] in ('Đúng', 'Sai') for r in records),
            'tp': tp, 'fp': fp, 'fn_including_unresolved': fn, 'tn': tn,
            'precision': tp / (tp + fp) if tp + fp else 0,
            'recall': tp / (tp + fn) if tp + fn else 0,
            'f1': 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0,
            'unresolved': sum(r['prediction'] not in ('Đúng', 'Sai') for r in records)}


def score_contracts(out):
    inputs, gold = validate_contracts()
    inp = {r['id']: r for r in inputs}
    results, metrics = [], {}
    for stage in ('contract_qa', 'workflow'):
        pred = {r['id']: r for r in rows(out / (stage + '.jsonl'))}
        group = []
        for ref in gold:
            r = pred.get(ref['id'], {})
            label = (binary_verdict(r.get('answer', '')) if stage == 'contract_qa' else workflow_verdict(r)) if r.get('status') == 'completed' else None
            record = {'id': ref['id'], 'stage': stage, 'topic': ref['topic'], 'pair_id': ref['pair_id'],
                'text': inp[ref['id']]['text'], 'question': inp[ref['id']]['question'], 'gold': ref['label'],
                'prediction': label, 'status': r.get('status', 'not_run'),
                'correct': label == ref['label'], 'rationale': ref['rationale'],
                'answer': r.get('answer', json.dumps(r.get('risks', []), ensure_ascii=False)),
                'legal_refs': ref['legal_refs'], 'seconds': r.get('seconds')}
            results.append(record)
            group.append(record)
        m = classification(group)
        m['completed'] = sum(r['status'] == 'completed' for r in group)
        m['failed'] = sum(r['status'] == 'failed' for r in group)
        m['not_run'] = sum(r['status'] == 'not_run' for r in group)
        m['final'] = m['completed'] == 48
        m['by_topic'] = {t: classification([r for r in group if r['topic'] == t]) for t in sorted({r['topic'] for r in group})}
        pairs = defaultdict(list)
        for r in group:
            pairs[r['pair_id']].append(r)
        m['pairs_both_correct'] = sum(all(r['correct'] for r in pair) for pair in pairs.values())
        metrics[stage] = m
    return results, metrics


def report(out):
    records, metrics = score_contracts(out)
    dump(out / 'contract_metrics.json', metrics)
    fields = ['id', 'stage', 'topic', 'gold', 'prediction', 'status', 'correct', 'text', 'question', 'answer', 'rationale', 'legal_refs', 'seconds']
    with (out / 'contract_per_case.csv').open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        for r in records:
            w.writerow({**r, 'legal_refs': json.dumps(r['legal_refs'], ensure_ascii=False)})
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    colors = ['#198575', '#d55649', '#c0c8d0']
    for ax, stage in zip(axes, ('contract_qa', 'workflow')):
        m = metrics[stage]
        completed_wrong = sum(r['stage'] == stage and r['status'] == 'completed' and not r['correct'] for r in records)
        vals = [m['correct'], completed_wrong, 48 - m['completed']]
        ax.bar(['Correct', 'Completed, incorrect/unresolved', 'Failed/not run'], vals, color=colors)
        ax.tick_params(axis='x', labelsize=8)
        ax.set_ylim(0, 50)
        ax.set_title(stage + (' — FINAL' if m['final'] else ' — INCOMPLETE'))
        ax.set_ylabel('Number of clauses (expected: 48)')
        for x, v in enumerate(vals):
            ax.text(x, v + .5, str(v), ha='center')
    fig.tight_layout()
    for suffix in ('png', 'svg'):
        fig.savefig(out / ('contract_outcomes.' + suffix), dpi=160)
    plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    for ax, stage in zip(axes, ('contract_qa', 'workflow')):
        group = [r for r in records if r['stage'] == stage]
        matrix = [[sum(r['gold'] == gold and r['prediction'] == prediction for r in group)
                   for prediction in ['Đúng', 'Sai', None]] for gold in ['Đúng', 'Sai']]
        ax.imshow(matrix, cmap='Blues', vmin=0, vmax=24)
        ax.set_xticks(range(3), ['Compliant', 'Violation', 'Unresolved'])
        ax.set_yticks(range(2), ['Compliant', 'Violation'])
        ax.set_xlabel('Predicted'); ax.set_ylabel('Reference')
        ax.set_title(stage)
        for y in range(2):
            for x in range(3):
                ax.text(x, y, str(matrix[y][x]), ha='center', va='center')
    fig.tight_layout()
    for suffix in ('png', 'svg'):
        fig.savefig(out / ('contract_confusion.' + suffix), dpi=160)
    plt.close(fig)
    e = lambda value: html.escape(str(value))
    body = ['<!doctype html><html lang="vi"><meta charset="utf-8"><title>Kết quả hợp đồng 48 câu</title>',
        '<style>body{font:16px system-ui;max-width:1200px;margin:32px auto;padding:0 20px;color:#182a36}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccd6dd;padding:10px;text-align:left}pre{white-space:pre-wrap;background:#f3f6f7;padding:16px}img{max-width:100%}summary{cursor:pointer;padding:12px}details{border-bottom:1px solid #ccd6dd}</style>',
        '<h1>48 điều khoản hợp đồng lao động — QA và phân tích</h1>',
        '<p>Mốc pháp luật 15/01/2026. Dữ liệu tổng hợp, nhãn AI kiểm nguồn; chưa có chuyên gia xác nhận. Chỉ đánh giá Điều 2, không đo OCR/toàn hợp đồng. Vi phạm là lớp dương. Mọi mẫu chưa chạy hoặc không rõ kết luận đều giữ trong mẫu số 48.</p>',
        '<table><tr><th>Luồng</th><th>Hoàn tất</th><th>Đúng</th><th>Sai/không rõ sau chạy</th><th>Chưa chạy/lỗi</th><th>Accuracy trên 48</th><th>Trạng thái</th></tr>']
    for stage, m in metrics.items():
        wrong = sum(r['stage'] == stage and r['status'] == 'completed' and not r['correct'] for r in records)
        body.append(f'<tr><td>{e(stage)}</td><td>{m["completed"]}/48</td><td>{m["correct"]}</td><td>{wrong}</td><td>{48-m["completed"]}</td><td>{m["accuracy"]:.1%}</td><td>{"Hoàn tất" if m["final"] else "CHƯA HOÀN TẤT — không phải điểm cuối"}</td></tr>')
    body += ['</table><img src="contract_outcomes.png" alt="Số kết quả đúng, sai và chưa chạy"><img src="contract_confusion.png" alt="Ma trận đúng/sai/không rõ">', '<h2>Toàn bộ kết quả từng câu</h2>']
    for r in records:
        body += [f'<details><summary>{e(r["stage"])} · {e(r["id"])} · {e(r["topic"])} · gold {e(r["gold"])} · dự đoán {e(r["prediction"])} · {e(r["status"])}</summary>',
            f'<pre>{e(r["text"])}</pre><p>{e(r["question"])}</p><h3>Đầu ra thực tế</h3><pre>{e(r["answer"])}</pre><p>{e(r["rationale"])}</p>',
            '<ul>' + ''.join(f'<li><a href="{e(ref["url"])}">{e(ref["document"])} Điều {e(ref["article"])} {e(ref["location"] or "")}</a></li>' for ref in r['legal_refs']) + '</ul></details>']
    body += ['</html>']
    (out / 'contract_report.html').write_text('\n'.join(body), encoding='utf-8')
    print(json.dumps(metrics, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage', choices=['prepare-alqac', 'check', 'general_qa', 'contract_qa', 'workflow', 'report'])
    p.add_argument('--out', type=Path, default=DEFAULT_OUT)
    p.add_argument('--limit', type=int)
    args = p.parse_args()
    if args.stage == 'prepare-alqac':
        print(prepare_alqac())
    elif args.stage == 'check':
        print({'contracts': len(validate_contracts()[0]), 'general': len(rows(ALQAC / 'inputs.jsonl'))})
    elif args.stage == 'report':
        report(args.out)
    else:
        asyncio.run(generate(args.stage, args.out, args.limit))


if __name__ == '__main__':
    main()
