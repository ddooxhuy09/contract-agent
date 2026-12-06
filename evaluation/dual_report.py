"""Rebuild both reports from immutable predictions; no inference or database writes."""
from __future__ import annotations

import csv
import html
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from evaluation.dual_benchmark import (
    ALQAC, CONTRACTS, DATE, DEFAULT_OUT, classification, digest, dump, rows,
)

OUTCOME = {'correct': 'Đúng', 'wrong': 'Sai', 'unresolved': 'Không kết luận'}
TEMPORAL = {'same': 'Giữ đáp án', 'changed': 'Đề xuất đổi đáp án',
            'ambiguous': 'Mơ hồ / cần phân xử', 'unverified': 'Chưa đủ chứng cứ'}
STAGES = {'general_qa': 'ALQAC · QA', 'contract_qa': 'Hợp đồng · QA', 'workflow': 'Hợp đồng · Phân tích'}


def workflow_label(row):
    """Negative means no target violation was flagged, not a legal certification."""
    analysis = row.get('analysis') or {}
    if row.get('status') != 'completed' or (analysis.get('coverage') or {}).get('chua_kiem', 0):
        return None
    if (analysis.get('legal_as_of') or {}).get('ngay_doi_chieu') != DATE:
        return None
    if '2' not in {str(c.get('clause_number')) for c in analysis.get('clauses', [])}:
        return None
    target = [r for r in row.get('risks', [])
              if re.fullmatch(r'(?:Điều\s*)?2', str(r.get('clause_ref', '')).strip(), re.I)]
    unknown = ('cannot_verify', 'insufficient_facts', 'no_grounding')
    for risk in target:
        title = risk.get('title', '').casefold()
        if risk.get('finding_type') in unknown or title.startswith((
            'thiếu căn cứ pháp luật để đối chiếu', 'căn cứ ngoài phạm vi đã đối chiếu')):
            return None
    return 'Sai' if any(r.get('severity') in ('critical', 'warning')
                       and r.get('finding_type') not in ('gop_y', 'khong_co') for r in target) else 'Đúng'


def outcome(prediction, correct):
    return 'unresolved' if prediction is None else 'correct' if correct else 'wrong'


def checked_map(path, expected):
    data = rows(path)
    result = {r.get('id', r.get('question_id')): r for r in data}
    assert len(data) == len(result) == len(expected), f'Incomplete or duplicate records: {path}'
    assert set(result) == set(expected), f'ID mismatch: {path}'
    return result


def contract_records(out):
    inputs = {r['id']: r for r in rows(CONTRACTS / 'inputs.jsonl')}
    gold = checked_map(CONTRACTS / 'gold.jsonl', inputs)
    result = []
    for stage in ['contract_qa', 'workflow']:
        predictions = checked_map(out / (stage + '.jsonl'), inputs)
        extraction = checked_map(out / 'contract_qa_extraction.jsonl', inputs) if stage == 'contract_qa' else {}
        judge = checked_map(out / 'contract_qa_judge.jsonl', inputs) if stage == 'contract_qa' else {}
        for uid, ref in gold.items():
            raw = predictions[uid]
            prediction = extraction[uid]['label'] if stage == 'contract_qa' else workflow_label(raw)
            correct = prediction == ref['label']
            result.append({'id': uid, 'stage': stage, 'topic': ref['topic'], 'pair_id': ref['pair_id'],
                'question': inputs[uid]['question'], 'text': inputs[uid]['text'], 'gold': ref['label'],
                'prediction': prediction, 'correct': correct, 'outcome': outcome(prediction, correct),
                'status': raw['status'], 'seconds': raw['seconds'], 'rationale': ref['rationale'],
                'legal_refs': ref['legal_refs'], 'changed_from': ref['changed_from'], 'changed_to': ref['changed_to'],
                'answer': raw.get('answer') if stage == 'contract_qa' else json.dumps(raw['risks'], ensure_ascii=False, indent=2),
                'extraction': extraction.get(uid), 'judge': judge.get(uid),
                'scope': 'Điều 2; Đúng trong phân tích = không gắn cờ vi phạm tại Điều 2'})
    return result


def general_records(out):
    inputs = {r['id']: r for r in rows(ALQAC / 'inputs.jsonl')}
    gold = checked_map(ALQAC / 'gold.jsonl', inputs)
    predictions = checked_map(out / 'general_qa.jsonl', inputs)
    extraction = checked_map(out / 'general_qa_extraction.jsonl', inputs)
    judge = checked_map(out / 'general_qa_judge.jsonl', inputs)
    temporal = checked_map(out / 'temporal_audit.jsonl', inputs)
    for reviewed in rows(out / 'temporal_source_completion.jsonl'):
        assert reviewed['id'] in temporal
        temporal[reviewed['id']] = reviewed
    notes_path = ALQAC / 'TEMPORAL_REVIEW_NOTES.json'
    notes = json.loads(notes_path.read_text(encoding='utf-8'))
    for uid, correction in notes['overrides'].items():
        assert uid in temporal
        temporal[uid] = {**temporal[uid], **correction, 'source_reviewed_by': notes['reviewer'],
                         'review_notes_sha256': digest(notes_path)}
    dump(out / 'temporal_reviewed.json', list(temporal.values()))
    result = []
    for uid, ref in gold.items():
        raw, extracted, reviewed = predictions[uid], extraction[uid], temporal[uid]
        prediction = extracted['label']
        # shortcut: nine free-text answers use an uncalibrated semantic judge; expert review before publication.
        correct = (prediction is not None and judge[uid]['answer_matches_reference'] is True) if ref['question_type'] == 'Tự luận' else prediction == ref['answer']
        result.append({'id': uid, 'stage': 'general_qa', 'topic': ' / '.join(sorted({r['law_id'] for r in ref['relevant_articles']})),
            'question_type': ref['question_type'], 'question': inputs[uid]['question'],
            'gold': ref['answer'], 'prediction': prediction, 'correct': correct,
            'outcome': outcome(prediction, correct), 'status': raw['status'], 'seconds': raw['seconds'],
            'answer': raw['answer'], 'legal_refs': ref['relevant_articles'], 'extraction': extracted,
            'judge': judge[uid], 'temporal': reviewed})
    return result


def summarize(group):
    n = len(group)
    counts = Counter(r['outcome'] for r in group)
    result = {'n': n, 'completed': sum(r['status'] == 'completed' for r in group),
        'correct': counts['correct'], 'wrong': counts['wrong'], 'unresolved': counts['unresolved'],
        'accuracy': counts['correct'] / n, 'mean_seconds': sum(r['seconds'] for r in group) / n,
        'median_seconds': sorted(r['seconds'] for r in group)[n // 2]}
    judged = [r for r in group if r['judge'] is not None]
    if judged:
        result['correct_and_citation_correct'] = sum(r['correct'] and r['judge']['citation_correct'] is True for r in judged)
        result['correct_and_supported_by_context'] = sum(r['correct'] and r['judge']['supported_by_actual_context'] is True for r in judged)
    if group[0]['stage'] != 'general_qa':
        result['classification'] = classification(group)
        pairs = defaultdict(list)
        for r in group:
            pairs[r['pair_id']].append(r)
        result['pairs_both_correct'] = sum(len(p) == 2 and all(r['correct'] for r in p) for p in pairs.values())
        result['pair_count'] = len(pairs)
    return result


def write_csv(path, records):
    fields = list(dict.fromkeys(key for record in records for key in record))
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for record in records:
            # Spreadsheet formulas must remain data when opening the exported answers.
            safe = {}
            for key, value in record.items():
                value = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
                safe[key] = "'" + value if isinstance(value, str) and value.startswith(('=', '+', '-', '@')) else value
            writer.writerow(safe)


def charts(out, records, metrics):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11})
    def save(fig, name):
        fig.tight_layout()
        for ext in ['png', 'svg']:
            fig.savefig(out / (name + '.' + ext), dpi=170, bbox_inches='tight')
        plt.close(fig)
    fig, ax = plt.subplots(figsize=(11, 5))
    for i, stage in enumerate(STAGES):
        m = metrics[stage]
        left = 0
        for key, color in [('correct', '#117c70'), ('wrong', '#d85848'), ('unresolved', '#aebac4')]:
            percent = m[key] / m['n'] * 100
            ax.barh(i, percent, left=left, color=color, label=OUTCOME[key] if i == 0 else None)
            if m[key]:
                ax.text(left + percent / 2, i, f"{m[key]}/{m['n']}\n{percent:.1f}%", ha='center', va='center', fontsize=10)
            left += percent
    ax.set_yticks(range(3), STAGES.values()); ax.invert_yaxis(); ax.set_xlim(0, 100)
    ax.set_xlabel('Tỷ lệ trên toàn bộ mẫu (%)'); ax.set_title('Kết quả thực nghiệm · mốc đối chiếu 15/01/2026')
    ax.legend(loc='upper center', bbox_to_anchor=(.5, -.16), ncol=3, frameon=False)
    save(fig, 'overview')
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    for ax, stage in zip(axes, ['contract_qa', 'workflow']):
        group = [r for r in records if r['stage'] == stage]
        matrix = [[sum(r['gold'] == gold and r['prediction'] == predicted for r in group)
                   for predicted in ['Đúng', 'Sai', None]] for gold in ['Đúng', 'Sai']]
        ax.imshow(matrix, cmap='Blues', vmin=0, vmax=24)
        ax.set_xticks(range(3), ['Đúng', 'Sai', 'Không kết luận']); ax.set_yticks(range(2), ['Đúng', 'Sai'])
        ax.set_xlabel('Dự đoán'); ax.set_ylabel('Nhãn chuẩn'); ax.set_title(STAGES[stage])
        for y in range(2):
            for x in range(3):
                ax.text(x, y, str(matrix[y][x]), ha='center', va='center', color='#132c3a')
    save(fig, 'contract_confusion')
    group = [r for r in records if r['stage'] == 'general_qa']
    topics = sorted({r['topic'] for r in group})
    fig, ax = plt.subplots(figsize=(11, 7))
    for i, topic in enumerate(topics):
        selected = [r for r in group if r['topic'] == topic]; n = len(selected); c = sum(r['correct'] for r in selected)
        ax.barh(i, c / n * 100, color='#117c70'); ax.text(c / n * 100 + 1, i, f'{c}/{n}', va='center')
    ax.set_yticks(range(len(topics)), topics); ax.invert_yaxis(); ax.set_xlim(0, 115)
    ax.set_xlabel('Đúng theo nhãn gốc (%)'); ax.set_title('ALQAC 2024 · kết quả theo lĩnh vực')
    save(fig, 'general_by_law')
    counts = Counter(r['temporal']['status'] for r in group)
    fig, ax = plt.subplots(figsize=(10, 4))
    vals = [counts[k] for k in TEMPORAL]
    bars = ax.bar(list(TEMPORAL.values()), vals, color=['#117c70', '#d85848', '#d7a446', '#aebac4'])
    ax.bar_label(bars); ax.set_ylim(0, 100); ax.set_ylabel('Số câu / 100')
    ax.set_title('Rà soát hiệu lực bằng nguồn chính thức · AI sơ bộ, chưa có chuyên gia')
    save(fig, 'temporal_status')


STYLE = '''<style>body{margin:0;background:#f3f5f7;color:#183140;font:16px/1.6 system-ui,sans-serif}main{max-width:1180px;margin:auto;padding:36px 24px}h1{font-size:34px;line-height:1.2}h2{margin-top:40px}.note{padding:18px;background:#fff3d9;border-left:4px solid #bd8a24}a{color:#087969}table{border-collapse:collapse;width:100%;background:white}td,th{border-bottom:1px solid #dde4e8;padding:12px;text-align:left}th{background:#e4eded}img{max-width:100%;background:white;margin:14px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.6 ui-monospace,monospace;background:#f5f7f8;padding:18px}details{background:white;border:1px solid #dbe2e5;border-radius:8px;margin:12px 0;padding:0 18px 12px}summary{cursor:pointer;padding:16px 0;font-weight:600}.correct{color:#087969}.wrong{color:#b43629}.unresolved{color:#687581}button,input,select{font:inherit;padding:8px;margin:5px}nav{display:flex;gap:20px;flex-wrap:wrap}small{color:#526573}.cards{display:flex;gap:16px;flex-wrap:wrap}.card{flex:1;min-width:220px;background:white;padding:20px;border-top:4px solid #117c70}.card strong{font-size:30px;display:block}.case[hidden]{display:none}@media(max-width:700px){h1{font-size:26px}td,th{padding:6px;font-size:13px}}</style>'''


def e(value):
    return html.escape('Không kết luận' if value is None else str(value))


def shell(title):
    return ['<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
            f'<title>{e(title)}</title>{STYLE}</head><body><main><nav><a href="index.html">Tổng quan</a><a href="general_report.html">100 câu ALQAC</a><a href="contract_report.html">48 câu hợp đồng</a></nav>', f'<h1>{e(title)}</h1>']


def table(metrics):
    result = ['<table><tr><th>Luồng</th><th>Đã chạy</th><th>Đúng</th><th>Sai</th><th>Không kết luận</th><th>Accuracy</th></tr>']
    for stage, m in metrics.items():
        result.append(f'<tr><td>{e(STAGES[stage])}</td><td>{m["completed"]}/{m["n"]}</td><td>{m["correct"]}</td><td>{m["wrong"]}</td><td>{m["unresolved"]}</td><td>{m["accuracy"]:.2%}</td></tr>')
    return '\n'.join(result + ['</table>'])


def cases(records):
    result = ['<h2>Toàn bộ kết quả từng câu</h2><label>Tìm câu <input id="search" placeholder="Mã, chủ đề hoặc nội dung"></label>',
        '<label>Kết quả <select id="outcome"><option value="">Tất cả</option><option value="correct">Đúng</option><option value="wrong">Sai</option><option value="unresolved">Không kết luận</option></select></label><p id="visible"></p>']
    for r in records:
        result.append(f'<details class="case" data-outcome="{r["outcome"]}" data-temporal="{r.get("temporal", {}).get("status", "")}"><summary><span class="{r["outcome"]}">{OUTCOME[r["outcome"]]}</span> · {e(r["id"])} · {e(STAGES[r["stage"]])} · {e(r["topic"])}</summary>')
        result += [f'<p><b>Nhãn gốc:</b> {e(r["gold"])} · <b>Dự đoán:</b> {e(r["prediction"])} · {r["seconds"]:.2f} giây</p>',
            f'<pre>{e(r.get("text", r["question"]))}</pre>']
        if r.get('text'):
            result.append(f'<p>{e(r["question"])}</p><p>Phép biến đổi trong cặp: <b>{e(r["changed_from"])}</b> → <b>{e(r["changed_to"])}</b></p><p>{e(r["rationale"])}</p>')
        result += ['<h3>Căn cứ nhãn chuẩn</h3><pre>' + e(json.dumps(r['legal_refs'], ensure_ascii=False, indent=2)) + '</pre>',
            '<h3>Đầu ra hệ thống nguyên gốc</h3><pre>' + e(r['answer']) + '</pre>']
        if r['extraction']:
            result.append(f'<p>Trích kết luận: {e(r["extraction"].get("quote"))}</p><small>{e(r["extraction"].get("reason"))}</small>')
        if r['judge']:
            result.append('<details><summary>Chấm căn cứ bằng Qwen · sơ bộ</summary><pre>' + e(json.dumps(r['judge'], ensure_ascii=False, indent=2)) + '</pre></details>')
        if r.get('temporal'):
            audit = r['temporal']
            result += [f'<h3>Hiệu lực tại 15/01/2026: {e(TEMPORAL[audit["status"]])}</h3>',
                f'<p>Đáp án sau rà soát AI: {e(audit["current_answer"])} · Thay đổi căn cứ: {"Có" if audit["basis_changed"] else "Chưa phát hiện / chưa xác minh"}</p><p>{e(audit["reason"])}</p>',
                '<p>' + ' · '.join(f'<a href="{e(url)}" target="_blank" rel="noreferrer">Nguồn chính thức {i+1}</a>' for i, url in enumerate(audit['source_urls'])) + '</p>']
        result.append('</details>')
    result.append('''<script>const list=[...document.querySelectorAll('.case')];function filter(){let q=document.querySelector('#search').value.toLocaleLowerCase('vi');let o=document.querySelector('#outcome').value;let n=0;for(let r of list){r.hidden=!!((o&&r.dataset.outcome!==o)||!r.textContent.toLocaleLowerCase('vi').includes(q));if(!r.hidden)n++;}document.querySelector('#visible').textContent=n+' kết quả đang hiển thị';}document.querySelector('#search').addEventListener('input',filter);document.querySelector('#outcome').addEventListener('change',filter);filter();</script>''')
    return result


def report(out=DEFAULT_OUT):
    added_sources = out / 'OFFICIAL_CORPUS_ADDITIONS.json'
    corpus_note = ('Đã bổ sung toàn văn nguồn chính thức vào corpus đánh giá; danh sách, phiên bản và hash '
                  'ở OFFICIAL_CORPUS_ADDITIONS.json. Không nạp đề, gold hoặc law.json benchmark vào hệ thống.'
                  if added_sources.exists() else
                  'QA dùng corpus có sẵn; dữ liệu nguồn kiểm chứng giữ riêng, không nạp vào retrieval.')
    date_note = ('Prompt đã nhắc ngày đối chiếu; tìm theo tên luật giới hạn cửa sổ hiệu lực trong SQL.'
                 if added_sources.exists() else
                 'Ngày đối chiếu đã truyền vào state; prompt QA tổng quát chưa nhắc lại ngày rõ ràng. Có đầu ra dùng Luật Viên chức 129/2025 trước ngày hiệu lực.')
    records = general_records(out) + contract_records(out)
    metrics = {stage: summarize([r for r in records if r['stage'] == stage]) for stage in STAGES}
    general = [r for r in records if r['stage'] == 'general_qa']
    metrics['general_qa']['by_type'] = {kind: summarize([r for r in general if r['question_type'] == kind]) for kind in sorted({r['question_type'] for r in general})}
    metrics['general_qa']['by_law'] = {kind: summarize([r for r in general if r['topic'] == kind]) for kind in sorted({r['topic'] for r in general})}
    metrics['general_qa']['temporal'] = dict(Counter(r['temporal']['status'] for r in general))
    metrics['general_qa']['basis_changed'] = sum(r['temporal']['basis_changed'] for r in general)
    metrics['general_qa']['unique_answer_changes_due_to_law'] = sum(r['temporal']['status'] == 'changed' and r['temporal'].get('change_cause') == 'law_change' for r in general)
    retained = [r for r in general if r['temporal']['status'] == 'same']
    metrics['general_qa']['current_reviewed_subset'] = {'n': len(retained),
        'correct': sum(r['correct'] for r in retained), 'coverage_of_100': len(retained) / 100,
        'accuracy_on_reviewed_subset': sum(r['correct'] for r in retained) / len(retained),
        'note': 'AI reviewed unchanged answers only; not a corrected official benchmark score.'}
    for stage in ['contract_qa', 'workflow']:
        group = [r for r in records if r['stage'] == stage]
        metrics[stage]['by_topic'] = {topic: summarize([r for r in group if r['topic'] == topic]) for topic in sorted({r['topic'] for r in group})}
    dump(out / 'metrics.json', metrics)
    dump(out / 'per_case.json', records)
    for name, selected in [('general', general), ('contract', [r for r in records if r['stage'] != 'general_qa'])]:
        write_csv(out / (name + '_per_case.csv'), selected)
    charts(out, records, metrics)
    note = '<p class="note">Kết quả thực nghiệm nội bộ của một phiên chạy, không phải điểm xếp hạng chính thức ALQAC. Nhãn hợp đồng và rà soát hiệu lực do AI kiểm nguồn; chưa được chuyên gia pháp lý xác nhận. Qwen trích nhãn và chấm căn cứ chưa được hiệu chuẩn bằng người.</p>'
    body = shell('Kết quả đánh giá ContractLens · 06/12/2026') + [note, table(metrics), '<img src="overview.png" alt="Kết quả ba luồng đánh giá">',
        '<h2>Phạm vi và cách đọc</h2><p>100 câu private test ALQAC 2024: 48 Đúng/Sai, 43 trắc nghiệm, 9 tự luận; tham chiếu 12 luật. Bộ tổng hợp: 48 điều khoản hợp đồng lao động, 24 cặp đối ứng, 12 chủ đề, 24 Đúng và 24 Sai. Bộ hợp đồng chưa đại diện mọi loại hợp đồng.</p>',
        '<p>Mốc pháp luật yêu cầu: 15/01/2026. Lượt chạy: 06/12/2026. Mô hình hệ thống: Groq openai/gpt-oss-120b; mô hình chấm riêng: qwen/qwen3.8-27b. ' + corpus_note + ' Bộ nhớ dài hạn tắt và mỗi câu có thread mới. Mã app đã chụp cố định trong runtime/app; RUN_LOCK.json lưu cấu hình và hàm băm.</p>',
        '<p>Accuracy giữ mọi câu trong mẫu số, kể cả từ chối. Đúng/Sai và trắc nghiệm so nhãn trích xuất với gold; tự luận so ngữ nghĩa bằng Qwen. Phân tích hợp đồng: chỉ xét Điều 2; “Đúng” là không gắn cờ vi phạm tại Điều 2, không có nghĩa chứng nhận toàn hợp đồng hợp lệ. Cảnh báo thiếu nội dung toàn văn không tính là vi phạm Điều 2.</p>',
        '<p>ALQAC được chạy qua sản phẩm QA; điểm phản ánh năng lực ứng dụng trên bài kiểm tra chuyển miền, không phải tái lập leaderboard. ' + date_note + ' Chi tiết đầu ra giữ nguyên để kiểm tra.</p>',
        '<h2>Tệp bàn giao</h2><ul><li><a href="general_report.html">100 câu ALQAC: đầu ra, đúng/sai, căn cứ và hiệu lực</a> · <a href="general_per_case.csv">CSV</a></li><li><a href="contract_report.html">48 câu hợp đồng: hai luồng và căn cứ</a> · <a href="contract_per_case.csv">CSV</a></li><li><a href="metrics.json">Số liệu JSON</a> · <a href="per_case.json">Toàn bộ kết quả JSON</a> · <a href="artifact_manifest.json">Hàm băm</a></li></ul>',
        '<p>Dữ liệu ALQAC lấy qua phiên Hugging Face đã được cấp quyền. JSON được đọc từ giao diện raw rồi tuần tự hóa lại; không khẳng định byte giống bản tải xuống. Gold giữ nguyên trong evaluation/external/alqac2024; xem RAW_PROVENANCE.json và MANIFEST.json. Quyền truy cập không đồng nghĩa quyền tái phân phối: giữ bộ raw và gold trong dự án riêng.</p>']
    (out / 'index.html').write_text('\n'.join(body + ['</main></body></html>']), encoding='utf-8')
    for stage_name, selected, title in [('general', general, 'ALQAC 2024 · 100 câu'),
        ('contract', [r for r in records if r['stage'] != 'general_qa'], 'Hợp đồng lao động · 48 câu × 2 luồng')]:
        stages = {r['stage'] for r in selected}
        body = shell(title) + [note, table({s: m for s, m in metrics.items() if s in stages})]
        if stage_name == 'general':
            body += ['<h2>Theo loại câu hỏi</h2><table><tr><th>Loại</th><th>Đúng</th><th>Sai</th><th>Không kết luận</th><th>Accuracy</th></tr>']
            for kind, m in metrics['general_qa']['by_type'].items():
                body.append(f'<tr><td>{e(kind)}</td><td>{m["correct"]}/{m["n"]}</td><td>{m["wrong"]}</td><td>{m["unresolved"]}</td><td>{m["accuracy"]:.2%}</td></tr>')
            body += ['</table><img src="general_by_law.png" alt="Kết quả ALQAC theo luật"><h2>Rà soát hiệu lực riêng với nhãn gốc</h2>',
                '<p>Không thay gold gốc khi chấm benchmark. Các trạng thái dưới đây là rà soát AI theo điều luật được dẫn; “giữ đáp án” không chứng nhận mọi văn bản hướng dẫn đều đã được kiểm. Câu chưa có đủ nguồn hoặc có nhiều cách hiểu được giữ nguyên cờ, không gán thành lỗi do luật mới. Không công bố một điểm “đã sửa luật” trên 100 câu khi còn mẫu chưa phân xử. Các câu tự luận sau rà soát chưa được chấm lại theo gold mới.</p>',
                '<p>Qwen đã có đề xuất đổi nhãn không được nguồn chứng minh (ví dụ gọi sai VBHN là luật mới). Các trường hợp này được rà soát lại bằng Codex và ghi trong TEMPORAL_REVIEW_NOTES.json; cả hai lượt vẫn là AI, không phải chuyên gia độc lập. Giữ các lượt thô để truy vết. Mọi đề xuất đổi đáp án phải có nguồn so sánh cũ/mới; không tăng điểm hệ thống bằng cách sửa gold.</p>',
                '<img src="temporal_status.png" alt="Tình trạng rà soát hiệu lực luật"><pre>' + e(json.dumps(metrics['general_qa']['temporal'], ensure_ascii=False, indent=2)) + '</pre>',
                f'<p>{metrics["general_qa"]["basis_changed"]} câu có điều dẫn/nội dung điều dẫn thay đổi; {metrics["general_qa"]["unique_answer_changes_due_to_law"]} câu đã xác định được một đáp án mới duy nhất do thay đổi luật. TN-32 cần phân xử vì phương án còn ghi cấp huyện. TL-3 chưa đủ căn cứ về thời hạn thông báo nghỉ hưu từ các điều benchmark dẫn.</p>']
        else:
            body += ['<img src="contract_confusion.png" alt="Ma trận nhầm lẫn hợp đồng"><p>Vi phạm (Sai) là lớp dương. Không kết luận với mẫu Sai được tính vào FN để giữ mẫu số recall; mẫu Đúng không kết luận được giữ riêng, không gán FP. Các cặp chỉ tính đạt khi cả hai nhãn được dự đoán đúng.</p>',
                '<table><tr><th>Luồng</th><th>Precision</th><th>Recall</th><th>F1</th><th>Cặp đúng cả hai</th></tr>']
            for s in ['contract_qa', 'workflow']:
                m = metrics[s]; c = m['classification']
                body.append(f'<tr><td>{STAGES[s]}</td><td>{c["precision"]:.2%}</td><td>{c["recall"]:.2%}</td><td>{c["f1"]:.2%}</td><td>{m["pairs_both_correct"]}/24</td></tr>')
            body += ['</table><p>Bộ nhãn kiểm hai lượt trong cùng phiên AI với nguồn chính thức: Bộ luật Lao động hợp nhất 125/VBHN-VPQH và Luật BHXH 41/2024, hợp nhất 58/VBHN-VPQH. Xem SOURCE_REVIEW.md, FROZEN.json trong evaluation/contract_binary_48. Hai lượt không phải hai chuyên gia độc lập.</p>']
        body += cases(selected)
        (out / (stage_name + '_report.html')).write_text('\n'.join(body + ['</main></body></html>']), encoding='utf-8')
    files = [p for p in out.iterdir() if p.suffix in ('.json', '.jsonl', '.csv', '.png', '.svg', '.html') and p.name != 'artifact_manifest.json']
    dump(out / 'artifact_manifest.json', {'files': {p.name: digest(p) for p in files},
        'input_files': {str(p): digest(p) for p in [ALQAC / 'inputs.jsonl', ALQAC / 'gold.jsonl', ALQAC / 'TEMPORAL_REVIEW_NOTES.json', CONTRACTS / 'inputs.jsonl', CONTRACTS / 'gold.jsonl']},
        'source_evidence': {str(p.relative_to(out)): digest(p) for p in (out / 'evidence').iterdir() if p.is_file()},
        'report_code_sha256': digest(Path(__file__)), 'raw_predictions_unchanged': True})
    print(json.dumps({s: {k: m[k] for k in ['n', 'correct', 'wrong', 'unresolved', 'accuracy']} for s, m in metrics.items()}))


if __name__ == '__main__':
    report()
