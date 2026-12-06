"""Reproducible comparison of the same frozen cases across three saved runs."""
from __future__ import annotations

import json
from pathlib import Path, PureWindowsPath

from evaluation.dual_benchmark import ALQAC, CONTRACTS, DEFAULT_OUT, ROOT, digest, dump
from evaluation.dual_report import (
    STAGES, STYLE, contract_records, e, general_records, report, summarize, write_csv,
)

V2 = DEFAULT_OUT.with_name(DEFAULT_OUT.name + '_v2')
V3 = DEFAULT_OUT.with_name(DEFAULT_OUT.name + '_v4')
RUNS = {'baseline_common': V2 / 'baseline_common_scoring', 'v2': V2, 'v4': V3}


def manifest_path(name):
    path = Path(name)
    if path.exists():
        return path
    # The original baseline manifest was serialized on Windows.
    saved = PureWindowsPath(name)
    if saved.is_absolute():
        return ROOT.joinpath(*saved.relative_to('D:/contract-agent').parts)
    return path


def compare_groups(before, after):
    previous = {(r['stage'], r['id']): r for r in before}
    assert len(previous) == len(before) == len(after), 'Missing or duplicate cases'
    assert set(previous) == {(r['stage'], r['id']) for r in after}, 'Different case IDs'
    result = []
    for row in after:
        old = previous[(row['stage'], row['id'])]
        assert old['question'] == row['question'] and old['gold'] == row['gold'] and old.get('text') == row.get('text'), 'Question, contract text or gold changed'
        result.append({'stage': row['stage'], 'id': row['id'], 'question': row['question'], 'gold': row['gold'],
            'contract_text': row.get('text'),
            'before_prediction': old['prediction'], 'after_prediction': row['prediction'],
            'before_outcome': old['outcome'], 'after_outcome': row['outcome'],
            'before_answer': old['answer'], 'after_answer': row['answer'],
            'change': 'fixed' if not old['correct'] and row['correct'] else
                      'regressed' if old['correct'] and not row['correct'] else 'unchanged'})
    return result


def main():
    assert digest(V2 / 'OFFICIAL_CORPUS_ADDITIONS.json') == digest(V3 / 'OFFICIAL_CORPUS_ADDITIONS.json')
    original_manifest = json.loads((DEFAULT_OUT / 'artifact_manifest.json').read_text(encoding='utf-8'))
    for name, expected in original_manifest['input_files'].items():
        assert digest(manifest_path(name)) == expected, 'Frozen input/gold modified'
    report(V3)
    records = {key: general_records(path) + contract_records(path) for key, path in RUNS.items()}
    assert all(len(group) == 196 for group in records.values())
    metrics = {key: {stage: summarize([r for r in group if r['stage'] == stage])
                     for stage in STAGES} for key, group in records.items()}
    comparisons = compare_groups(records['v2'], records['v4'])
    # Original baseline raw answers are retained in the common-scoring directory, never regenerated.
    for stage in STAGES:
        assert digest(RUNS['baseline_common'] / (stage + '.jsonl')) == digest(DEFAULT_OUT / (stage + '.jsonl'))
    previous_regressions = {r['id'] for r in json.loads((V2 / 'comparison_per_case.json').read_text(encoding='utf-8'))
                            if r['stage'] == 'workflow' and r['change'] == 'regressed'}
    focused = [r for r in comparisons if r['stage'] == 'workflow' and r['id'] in previous_regressions]
    assert len(focused) == len(previous_regressions) == 4
    totals = {stage: {change: sum(r['stage'] == stage and r['change'] == change for r in comparisons)
                     for change in ['fixed', 'regressed', 'unchanged']} for stage in STAGES}
    dump(V3 / 'three_run_metrics.json', {'runs': metrics, 'v2_to_v4': totals,
        'previous_workflow_regressions': focused, 'same_questions_gold': True,
        'same_corpus_as_v2': True, 'same_scoring_as_v2': True})
    dump(V3 / 'comparison_per_case.json', comparisons)
    write_csv(V3 / 'comparison_per_case.csv', comparisons)
    write_csv(V3 / 'four_regressions.csv', focused)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(12, 5))
    labels = {'baseline_common': 'Ban đầu · chấm cùng cách', 'v2': 'Sau sửa QA', 'v4': 'Sau sửa phân tích'}
    for j, (key, color) in enumerate(zip(RUNS, ['#b5c0c8', '#508fa5', '#117c70'])):
        for i, stage in enumerate(STAGES):
            value = metrics[key][stage]['accuracy'] * 100
            x = i + (j - 1) * .25
            ax.bar(x, value, .24, color=color, label=labels[key] if i == 0 else None)
            ax.text(x, value + 1, f'{value:.1f}%', ha='center', fontsize=10)
    ax.set_xticks(range(3), STAGES.values());ax.set_ylim(0, 110)
    ax.set_ylabel('Accuracy trên toàn bộ mẫu (%)');ax.set_title('Ba lượt đánh giá · đề, nhãn và cách chấm giữ nguyên')
    ax.legend(loc='upper left', bbox_to_anchor=(0, -.15), ncol=3, frameon=False)
    fig.tight_layout()
    for ext in ['png', 'svg']:
        fig.savefig(V3 / ('three_runs.' + ext), dpi=170, bbox_inches='tight')
    plt.close(fig)
    body = ['<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        '<title>Sửa hồi quy và so sánh ba lượt</title>' + STYLE + '</head><body><main>',
        '<h1>Sửa hồi quy phân tích hợp đồng · so sánh ba lượt</h1>',
        '<nav><a href="index.html">Lượt chạy mới</a><a href="comparison_per_case.csv">CSV 196 cặp trước–sau</a><a href="four_regressions.csv">Bốn ca hồi quy</a><a href="three_run_metrics.json">Số liệu JSON</a></nav>',
        '<p class="note">Giữ nguyên 100 đề/gold ALQAC và 48 đề/gold hợp đồng. Corpus và cách chấm giữ nguyên từ lượt v2. Bản cuối lấy mã v2 và chỉ sửa bốn tệp đã ghi trong EXPERIMENT_SCOPE.json; không đưa WIP QA khác vào phép đo. Baseline đã được chấm lại từ câu trả lời cũ với cùng bộ trích nhãn: 52/100 và 36/48, thay cho 46/100 và 33/48 công bố lúc đầu. Không sinh lại baseline hoặc thay gold. Lượt v3 trung gian bị dừng vì mẫu JSON chưa khai báo trường phân loại, giữ riêng để chẩn đoán; không dùng chọn đáp án hay thay kết quả lượt cuối.</p>',
        '<h2>Kết quả trên toàn bộ mẫu</h2><table><tr><th>Luồng</th><th>Ban đầu · chấm cùng cách</th><th>Sau sửa QA</th><th>Sau sửa phân tích</th><th>Đúng mới / hồi quy so với v2</th></tr>']
    for stage in STAGES:
        cells = ''.join(f'<td>{metrics[key][stage]["correct"]}/{metrics[key][stage]["n"]} · {metrics[key][stage]["accuracy"]:.2%}</td>' for key in RUNS)
        body.append(f'<tr><td>{e(STAGES[stage])}</td>{cells}<td>+{totals[stage]["fixed"]} / −{totals[stage]["regressed"]}</td></tr>')
    body += ['</table><img src="three_runs.png" alt="Kết quả ba lượt trên cùng đề và nhãn">',
        '<h2>Sửa nguyên nhân trong mã chung</h2><ul><li>Bối cảnh: nhận cả tiêu đề “Bối cảnh” và “Điều kiện áp dụng”, giữ mức lương, độ tuổi, thời gian làm việc và phạm vi đối tượng đã nêu; không nuốt nội dung Điều tiếp theo.</li><li>Đánh giá: truy xuất theo nguyên văn Điều thay vì chỉ tóm tắt; dữ kiện công việc dùng để kiểm phạm vi, không thay thế chủ đề mục tiêu. Prompt không mở rộng thỏa thuận riêng thành mọi nhóm nhân viên hay mọi giai đoạn.</li><li>Căn cứ: làm thêm khi mang thai lấy Điều 137/138 trước Điều 98/107; lấy nguồn cho cả nội dung tuân thủ và vi phạm, không tự gán nhãn.</li><li>Phân loại: khi đã yêu cầu nhãn, thiếu/không nhất quán loai phải dùng cơ chế thử lại có sẵn; không giữ như vi phạm. Chấp nhận info cho thiếu nội dung/góp ý. Đầu ra vẫn không dùng được thì đánh dấu chưa kiểm, không coi hợp lệ.</li></ul>',
        '<p>Các node/cạnh, giới hạn retry, schema API, checkpointer và cơ chế xác minh căn cứ giữ nguyên. Chưa triển khai vào dịch vụ sản phẩm. Kiểm tra, giới hạn và hash tệp ở VALIDATION.json và comparison_artifact_manifest.json.</p>',
        '<h2>Bốn ca từng hồi quy ở luồng phân tích</h2>']
    for r in focused:
        body += [f'<details open><summary>{e(r["id"])} · {e(r["change"])} · nhãn {e(r["gold"])} · v2 {e(r["before_prediction"])} → cuối {e(r["after_prediction"])}</summary>',
            '<pre>' + e(r['contract_text'] or r['question']) + '</pre><details><summary>Đầu ra v2</summary><pre>' + e(r['before_answer']) + '</pre></details>',
            '<details><summary>Đầu ra cuối</summary><pre>' + e(r['after_answer']) + '</pre></details></details>']
    body += ['<h2>Mọi ca thay đổi ở cả hai bộ</h2>']
    for r in comparisons:
        if r['change'] == 'unchanged':
            continue
        body += [f'<details><summary>{e(STAGES[r["stage"]])} · {e(r["id"])} · {e(r["change"])}</summary><pre>{e(r["question"])}</pre>',
            f'<p>Nhãn: {e(r["gold"])} · v2: {e(r["before_prediction"])} · cuối: {e(r["after_prediction"])}</p>',
            '<h3>v2</h3><pre>' + e(r['before_answer']) + '</pre><h3>Cuối</h3><pre>' + e(r['after_answer']) + '</pre></details>']
    body += ['<p>Đây là phép đo phát triển trên test đã xem, một lượt mỗi phiên bản. Không có ablation hay khoảng tin cậy qua nhiều lượt; biến thiên QA độc lập không chứng minh tác động riêng của sửa luồng phân tích. Nhãn hợp đồng và chấm tự luận/căn cứ bằng AI chưa được chuyên gia hiệu chuẩn. Phân tích chỉ quy đổi việc gắn cờ tại Điều 2; không xác nhận toàn hợp đồng hợp pháp.</p></main></body></html>']
    (V3 / 'comparison.html').write_text('\n'.join(body), encoding='utf-8')
    # Refresh after every chart is rendered; SVG metadata changes between renders.
    artifact = json.loads((V3 / 'artifact_manifest.json').read_text(encoding='utf-8'))
    artifact['files'] = {p.name: digest(p) for p in V3.iterdir()
        if p.is_file() and p.suffix in ['.json', '.jsonl', '.csv', '.html', '.png', '.svg']
        and p.name not in ('artifact_manifest.json', 'comparison_artifact_manifest.json')}
    dump(V3 / 'artifact_manifest.json', artifact)
    dump(V3 / 'comparison_artifact_manifest.json', {'files': {p.name:digest(p) for p in V3.iterdir()
        if p.is_file() and p.suffix in ['.json','.jsonl','.csv','.html','.png','.svg'] and p.name!='comparison_artifact_manifest.json'},
        'frozen_inputs':{str(p):digest(p) for p in [ALQAC/'inputs.jsonl',ALQAC/'gold.jsonl',CONTRACTS/'inputs.jsonl',CONTRACTS/'gold.jsonl']},
        'report_code_sha256':digest(Path(__file__))})
    print(json.dumps({key:{stage:metrics[key][stage]['correct'] for stage in STAGES} for key in RUNS}))
    print('Previous regressions:', [(r['id'],r['change']) for r in focused])


if __name__ == '__main__':
    main()
