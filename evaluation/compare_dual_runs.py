"""Same-input before/after comparison, including an explicit measurement correction."""
from __future__ import annotations

from collections import Counter
import csv
import html
import json
import shutil

from evaluation.dual_benchmark import ALQAC, DEFAULT_OUT, digest, dump, rows
from evaluation.dual_judge import explicit_label, normalized_quote
from evaluation.dual_report import contract_records, general_records, report, summarize, STAGES, STYLE

AFTER = DEFAULT_OUT.with_name(DEFAULT_OUT.name + '_v2')
BEFORE_COMMON = AFTER / 'baseline_common_scoring'
LAW_NUMBERS = {'Bộ luật dân sự': '91/2015/QH13', 'Luật Giáo dục': '43/2019/QH14',
    'Luật Hôn nhân và gia đình': '52/2014/QH13', 'Luật Viên chức': '58/2010/QH12',
    'Luật Phòng, chống ma túy': '73/2021/QH14', 'Luật Thanh niên': '57/2020/QH14',
    'Luật Điện ảnh': '05/2022/QH15', 'Luật Du lịch': '09/2017/QH14',
    'Luật Trọng tài thương mại': '54/2010/QH12', 'Luật Tiếp cận thông tin': '104/2016/QH13',
    'Luật Bảo vệ môi trường': '72/2020/QH14'}


def prepare_before():
    BEFORE_COMMON.mkdir(exist_ok=True)
    for name in ['general_qa.jsonl', 'contract_qa.jsonl', 'workflow.jsonl',
                 'general_qa_judge.jsonl', 'contract_qa_judge.jsonl',
                 'temporal_audit.jsonl', 'temporal_source_completion.jsonl']:
        shutil.copy2(DEFAULT_OUT / name, BEFORE_COMMON / name)
    for stage in ['general_qa', 'contract_qa']:
        source = ALQAC if stage == 'general_qa' else DEFAULT_OUT.parents[1] / 'evaluation/contract_binary_48'
        inputs = {r['id']: r for r in rows(source / 'inputs.jsonl')}
        original = {r['id']: r for r in rows(DEFAULT_OUT / (stage + '_extraction.jsonl'))}
        output = []
        for raw in rows(DEFAULT_OUT / (stage + '.jsonl')):
            item = inputs[raw['id']]
            extracted = original[raw['id']]
            direct = explicit_label(raw.get('answer', ''), item.get('question_type', 'Đúng/Sai'))
            result = {**extracted, 'old_label': extracted['label'], 'measurement_changed': False}
            if direct is not None:
                result.update(label=direct, method='explicit_prefix', quote=direct,
                    reason='Leading conclusion extracted from the unchanged original answer')
            elif result['label'] is not None and normalized_quote(result.get('quote')) not in normalized_quote(raw.get('answer')):
                result.update(label=None, method='invalid_quote')
            result['measurement_changed'] = result['label'] != extracted['label']
            output.append(result)
        path = BEFORE_COMMON / (stage + '_extraction.jsonl')
        path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in output), encoding='utf-8')
    for name in ['temporal_audit.jsonl', 'temporal_source_completion.jsonl']:
        destination = AFTER / name
        if destination.exists():
            assert digest(destination) == digest(DEFAULT_OUT / name)
        else:
            shutil.copy2(DEFAULT_OUT / name, destination)
    (AFTER / 'evidence').mkdir(exist_ok=True)
    dump(AFTER / 'evidence/REUSED_SOURCE_EVIDENCE.json', {'directory': str(DEFAULT_OUT / 'evidence'),
        'manifest_sha256': digest(DEFAULT_OUT / 'evidence/manifest.json'),
        'note': 'Same frozen temporal overlay and original benchmark gold; not a new temporal adjudication.'})


def diagnose():
    refs = {r['question_id']: r for r in rows(ALQAC / 'gold.jsonl')}
    inputs = {r['id']: r for r in rows(ALQAC / 'inputs.jsonl')}
    raw = {r['id']: r for r in rows(DEFAULT_OUT / 'general_qa.jsonl')}
    original = json.loads((DEFAULT_OUT / 'per_case.json').read_text(encoding='utf-8'))
    extracted = {r['id']: r for r in rows(DEFAULT_OUT / 'general_qa_extraction.jsonl')}
    records = []
    for case in original:
        if case['stage'] != 'general_qa' or case['correct']:
            continue
        uid = case['id']; actual = raw[uid]
        expected = {LAW_NUMBERS[a['law_id']] for a in refs[uid]['relevant_articles'] if a['law_id'] in LAW_NUMBERS}
        seen = sorted({d.get('doc_number') for d in actual.get('legal_evidence', []) if d.get('doc_number')})
        error = 'Extractor returned a quote not present verbatim' in extracted[uid].get('reason', '')
        if error:
            category = 'Bộ trích nhãn loại kết luận vì định dạng'
        elif not actual.get('legal_context'):
            category = 'Không có ngữ cảnh luật sau truy xuất'
        elif seen and not expected.intersection(seen):
            category = 'Truy xuất sai văn bản / phiên bản luật'
        else:
            category = 'Điều luật, suy luận hoặc đề mơ hồ cần rà soát'
        records.append({'id': uid, 'old_outcome': case['outcome'], 'primary_observation': category,
            'question': inputs[uid]['question'], 'gold': refs[uid]['answer'], 'old_prediction': case['prediction'],
            'retrieved_document_numbers': seen, 'expected_document_numbers_diagnostic_only': sorted(expected),
            'temporal_review': case['temporal']['status'], 'answer': actual['answer'],
            'extraction_reason': extracted[uid]['reason']})
    dump(AFTER / 'baseline_54_failure_analysis.json', records)
    return records


def make_report():
    prepare_before()
    failures = diagnose()
    report(AFTER)
    before = general_records(BEFORE_COMMON) + contract_records(BEFORE_COMMON)
    after = general_records(AFTER) + contract_records(AFTER)
    original = json.loads((DEFAULT_OUT / 'metrics.json').read_text(encoding='utf-8'))
    result = {}
    comparisons = []
    for stage in STAGES:
        old_group = [r for r in before if r['stage'] == stage]
        new_group = [r for r in after if r['stage'] == stage]
        old = {r['id']: r for r in old_group}
        assert set(old) == {r['id'] for r in new_group}
        old_m, new_m = summarize(old_group), summarize(new_group)
        transitions = Counter((old[r['id']]['outcome'], r['outcome']) for r in new_group)
        result[stage] = {'original_reported_accuracy': original[stage]['accuracy'],
            'before_common_scoring': old_m, 'after_common_scoring': new_m,
            'accuracy_delta': new_m['accuracy'] - old_m['accuracy'],
            'fixed': sum(not old[r['id']]['correct'] and r['correct'] for r in new_group),
            'regressed': sum(old[r['id']]['correct'] and not r['correct'] for r in new_group),
            'transitions': [{'before': a, 'after': b, 'n': n} for (a, b), n in transitions.items()]}
        for row in new_group:
            previous = old[row['id']]
            assert previous['question'] == row['question'] and previous['gold'] == row['gold']
            comparisons.append({'id': row['id'], 'stage': stage, 'question': row['question'], 'gold': row['gold'],
                'before_prediction': previous['prediction'], 'after_prediction': row['prediction'],
                'before_outcome': previous['outcome'], 'after_outcome': row['outcome'],
                'before_answer': previous['answer'], 'after_answer': row['answer'],
                'change': 'fixed' if not previous['correct'] and row['correct'] else
                          'regressed' if previous['correct'] and not row['correct'] else 'unchanged'})
    assert len(comparisons) == 196
    assert all(digest(BEFORE_COMMON / (stage + '.jsonl')) == digest(DEFAULT_OUT / (stage + '.jsonl')) for stage in STAGES)
    dump(AFTER / 'comparison_metrics.json', result)
    dump(AFTER / 'comparison_per_case.json', comparisons)
    with (AFTER / 'comparison_per_case.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(comparisons[0]));writer.writeheader();writer.writerows(comparisons)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(11, 5))
    for i, stage in enumerate(STAGES):
        m = result[stage]
        vals = [m['before_common_scoring']['accuracy'] * 100, m['after_common_scoring']['accuracy'] * 100]
        ax.bar(i - .18, vals[0], .35, color='#9baebb', label='Trước · chấm cùng cách' if i == 0 else None)
        ax.bar(i + .18, vals[1], .35, color='#117c70', label='Sau' if i == 0 else None)
        for x, val in zip([i - .18, i + .18], vals):
            ax.text(x, val + 1, f'{val:.1f}%', ha='center')
    ax.set_xticks(range(3), STAGES.values());ax.set_ylim(0, 108);ax.set_ylabel('Accuracy trên toàn bộ mẫu (%)')
    ax.set_title('So sánh trước–sau · giữ nguyên đề và nhãn');ax.legend()
    fig.tight_layout()
    for ext in ['png', 'svg']:
        fig.savefig(AFTER / ('before_after.' + ext), dpi=170)
    plt.close(fig)
    e = lambda text: html.escape(str(text))
    body = ['<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        '<title>Phân tích và so sánh trước–sau</title>' + STYLE + '<body><main>',
        '<h1>ALQAC và hợp đồng: phân tích lỗi, sửa và chạy lại</h1>',
        '<p><a href="index.html">Báo cáo lượt mới</a> · <a href="comparison_per_case.csv">CSV trước–sau</a> · <a href="comparison_metrics.json">Số liệu JSON</a> · <a href="baseline_54_failure_analysis.json">54 câu ban đầu cần phân tích</a></p>',
        '<p class="note">Đây là lượt cải thiện sau khi đã xem test, không phải một phép kiểm định giữ kín mới. Đề và nhãn không đổi. Có thêm nguồn luật chính thức trong corpus đánh giá, vì vậy mức tăng là kết quả của cả mã và dữ liệu; không quy toàn bộ cho prompt. Bốn tệp app đã khác baseline trước khi bắt đầu yêu cầu này, ghi trong PREEXISTING_CHANGES.json. Chưa có ablation tách từng thay đổi hay khoảng tin cậy qua nhiều lần chạy.</p>',
        '<h2>So sánh bằng cùng cách chấm</h2><table><tr><th>Luồng</th><th>Điểm công bố cũ</th><th>Trước, trích nhãn đã sửa</th><th>Sau</th><th>Cải thiện / hồi quy</th></tr>']
    for stage, m in result.items():
        a, b = m['before_common_scoring'], m['after_common_scoring']
        body.append(f'<tr><td>{STAGES[stage]}</td><td>{m["original_reported_accuracy"]:.2%}</td><td>{a["correct"]}/{a["n"]} · {a["accuracy"]:.2%}</td><td>{b["correct"]}/{b["n"]} · {b["accuracy"]:.2%}</td><td>+{m["fixed"]} / −{m["regressed"]}</td></tr>')
    body += ['</table><img src="before_after.png" alt="So sánh trước và sau">',
        '<h2>Vì sao điểm cũ thấp?</h2><ul><li>6 luật hết hiệu lực một phần có toàn bộ đoạn bị cache is_effective=false; luật Viên chức cũ chỉ có 1 đoạn và Luật Du lịch không có trong corpus. Xem corpus_probe.txt.</li><li>Vector tìm trên toàn kho lấy nhầm ngành; ví dụ câu thu hồi giấy phép lữ hành nhận luật vận tải, câu về tài sản vợ chồng nhận quy tắc thừa kế.</li><li>Ngày áp dụng chỉ ở state, chưa nhắc rõ trong prompt; bộ lọc có thể đưa văn bản tương lai vào khi không có lựa chọn thay thế.</li><li>7 kết luận bị bộ trích nhãn loại vì Unicode/Markdown. Kết quả cũ được chấm lại từ đúng bản trả lời đã lưu, không sinh lại và không sửa gold.</li><li>Một phần câu có nhãn/điều dẫn cần phân xử; vẫn chấm theo gold gốc, không sửa để tăng điểm.</li></ul>',
        '<h2>Đã sửa gì?</h2><p>QA độc lập lập truy vấn nội dung và tên luật, xác minh tên trong repository rồi tìm trong các văn bản đó. Không nhận số Điều do mô hình đoán. Bộ lọc ngày chặn luật chưa hiệu lực và cho phép văn bản đã hết hiệu lực hôm nay nếu còn trong cửa sổ lịch sử đã biết. Prompt không coi việc đoạn luật không nhắc tới là bằng chứng mệnh đề sai. Các nguồn luật chính thức được tách chú thích nhỏ, nạp toàn văn, không đọc câu hỏi/nhãn để chọn Điều. Giữ nguyên các văn bản cũ và cache cũ, chỉ thêm ID phiên bản nguồn riêng.</p>',
        '<h2>54 câu sai/không kết luận trong báo cáo ban đầu</h2>']
    counts = Counter(r['primary_observation'] for r in failures)
    body.append('<pre>' + e(json.dumps(counts, ensure_ascii=False, indent=2)) + '</pre>')
    by_id = {r['id']: r for r in failures}
    for row in comparisons:
        if row['stage'] == 'general_qa' and row['id'] in by_id:
            observation = by_id[row['id']]
            body += [f'<details><summary>{e(row["id"])} · {e(row["change"])} · {e(observation["primary_observation"])}</summary>',
                f'<pre>{e(row["question"])}</pre><p>Gold: {e(row["gold"])} · Trước: {e(row["before_prediction"])} · Sau: {e(row["after_prediction"])}</p>',
                '<h3>Trước</h3><pre>' + e(row['before_answer']) + '</pre><h3>Sau</h3><pre>' + e(row['after_answer']) + '</pre></details>']
    body += ['<h2>Các câu hồi quy trong cả hai bộ</h2>']
    body += ['<p>Luồng phân tích giảm 41 xuống 39/48: sửa được 2 ca cũ và có 4 ca từ đúng thành sai. C010 bị tính thiếu nội dung thử việc thành rủi ro Điều 2; C021 bỏ sót mức lương 20 triệu trong Điều 1; C041 mở rộng giả định sang mọi nhóm nhân viên thay vì nhóm đề đã nêu; C048 cảnh báo thiếu căn cứ bảo vệ thai phụ. Đây là các lỗi còn lại của luồng phân tích, chưa được sửa bằng lượt cải thiện QA này. Nhãn Đúng ở luồng này chỉ là không gắn cờ vi phạm, nên không được diễn giải như kết luận pháp lý đã xác minh.</p>']
    for row in comparisons:
        if row['change'] == 'regressed':
            body += [f'<details><summary>{e(row["stage"])} · {e(row["id"])}</summary><pre>{e(row["question"])}</pre>',
                f'<p>Gold: {e(row["gold"])} · Trước: {e(row["before_prediction"])} · Sau: {e(row["after_prediction"])}</p>',
                '<h3>Trước</h3><pre>' + e(row['before_answer']) + '</pre><h3>Sau</h3><pre>' + e(row['after_answer']) + '</pre></details>']
    body += ['<p>Nhãn hợp đồng, tự luận và kiểm căn cứ dùng AI, chưa có chuyên gia hiệu chuẩn. Nguồn mới chỉ nạp vào DB đánh giá, chưa nạp DB sản phẩm. Hai bộ hiện đã được dùng để phát triển; cần tập giữ kín mới nếu dùng để khẳng định khả năng tổng quát hóa.</p></main></body></html>']
    (AFTER / 'comparison.html').write_text('\n'.join(body), encoding='utf-8')
    dump(AFTER / 'comparison_artifact_manifest.json', {
        'files': {p.name: digest(p) for p in AFTER.iterdir()
                  if p.is_file() and p.suffix in ['.json', '.jsonl', '.html', '.csv', '.png', '.svg']
                  and p.name != 'comparison_artifact_manifest.json'},
        'raw_baseline': {stage: digest(DEFAULT_OUT / (stage + '.jsonl')) for stage in STAGES},
        'baseline_answers_regenerated': False, 'questions_and_labels_equal_per_case': True,
        'comparison_code_sha256': digest(__import__('pathlib').Path(__file__))})
    print(json.dumps({s: {'before': r['before_common_scoring']['correct'], 'after': r['after_common_scoring']['correct'],
                         'fixed': r['fixed'], 'regressed': r['regressed']} for s, r in result.items()}))


if __name__ == '__main__':
    import sys
    if '--prepare' in sys.argv:
        prepare_before();diagnose()
    else:
        make_report()
