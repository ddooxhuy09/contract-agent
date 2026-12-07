"""Cost-aware development gate and one-pass report; never merge focused answers into final results."""
from __future__ import annotations

import argparse
import json

from evaluation import dual_report as report
from evaluation.compare_three_runs import compare_groups
from evaluation.defense_evidence_audit import coverage
from evaluation.defense_validation import DATASET, verify_frozen
from evaluation.dual_benchmark import ALQAC, CONTRACTS, ROOT, dump, rows
from evaluation.dual_judge import explicit_label

OUT=ROOT/'outputs/defense_eval_20261207_v6'
BASE=ROOT/'outputs/defense_eval_20261207_v5'
TARGETS={'C026','VG031','VG032','VG071','VG092','VG121','VG122'}


def gate():
    refs={r['id']:r['label'] for r in rows(DATASET/'general/gold.jsonl')}
    refs['C026']='Đúng'
    history=[];latest={}
    for path in sorted(OUT.glob('focus[0-9]*'),key=lambda p:int(p.name.removeprefix('focus'))):
        for subset,stage in [('original','workflow'),('supplementary','general_qa')]:
            for raw in rows(path/subset/(stage+'.jsonl')):
                assert raw['id'] in TARGETS
                extracted={r['id']:r for r in rows(path/subset/(stage+'_extraction.jsonl'))}
                prediction=report.workflow_label(raw) if stage=='workflow' else extracted.get(raw['id'],{}).get('label')
                if stage!='workflow' and raw['id'] not in extracted:
                    prediction=None if raw.get('needs_clarification') else explicit_label(raw.get('answer',''),'Đúng/Sai')
                record={'round':path.name,'id':raw['id'],'stage':stage,'prediction':prediction,
                    'gold':refs[raw['id']],'correct':raw['status']=='completed' and prediction==refs[raw['id']],
                    'raw_file':str((path/subset/(stage+'.jsonl')).relative_to(OUT))}
                history.append(record);latest[raw['id']]=record
    passed=set(latest)==TARGETS and all(r['correct'] for r in latest.values())
    result={'passed':passed,'history':history,'latest':latest,
        'different_development_versions':True,'final_answers_must_be_generated_fresh':True,
        'no_best_run_selection_in_final':True}
    dump(OUT/'FOCUS_GATE.json',result)
    print('Focused gate:',sum(r['correct'] for r in latest.values()),'/ 7; ready for full pass:',passed)
    return result


def records(path,subset):
    general=ALQAC if subset=='original' else DATASET/'general'
    contracts=CONTRACTS if subset=='original' else DATASET/'contracts'
    result=[]
    for stage in report.STAGES:
        folder=general if stage=='general_qa' else contracts
        neutral={r['id']:r for r in rows(folder/'inputs.jsonl')}
        gold=report.checked_map(folder/'gold.jsonl',neutral)
        source_map={}
        assembly_path=OUT/'STAGE_SOURCES.json'
        assembly=json.loads(assembly_path.read_text(encoding='utf-8')) if assembly_path.exists() else None
        if stage=='workflow' and assembly:
            predictions={}
            for relative in assembly['raw_sources'][subset]['workflow']:
                for raw in rows(OUT/relative):
                    assert raw['id'] in neutral
                    if raw['id'] in predictions:
                        assert report.workflow_label(predictions[raw['id']]) is None,'Never replace a passing/wrong completed verdict by selecting a better one'
                    predictions[raw['id']]=raw;source_map[raw['id']]=relative
            assert set(predictions)==set(neutral),'Incomplete continuation'
        else:
            predictions=report.checked_map(path/(stage+'.jsonl'),neutral)
            source_map={uid:str((path/(stage+'.jsonl')).relative_to(OUT)) for uid in predictions}
        extraction=report.checked_map(path/(stage+'_extraction.jsonl'),neutral) if stage!='workflow' else {}
        semantic={r['id']:r for r in rows(path/'general_qa_judge.jsonl')} if stage=='general_qa' and subset=='original' else {}
        for uid,ref in gold.items():
            raw=predictions[uid]
            label=report.workflow_label(raw) if stage=='workflow' else extraction[uid]['label']
            expected=ref.get('label',ref.get('answer'))
            free=stage=='general_qa' and ref.get('question_type')=='Tự luận'
            correct=label is not None and semantic[uid]['answer_matches_reference'] is True if free else label==expected
            result.append({'id':uid,'stage':stage,'subset':subset,'question':neutral[uid]['question'],
                'text':neutral[uid].get('text'),'gold':expected,'prediction':label,'correct':correct,
                'outcome':report.outcome(label,correct),'status':raw['status'],'seconds':raw['seconds'],
                'raw_source_file':source_map[uid],
                'question_type':ref.get('question_type','Đúng/Sai'),'pair_id':ref.get('pair_id'),
                'judge':None,'semantic_judge':semantic.get(uid),'citation_quality_rejudged':False,
                'legal_refs':ref.get('legal_refs',ref.get('relevant_articles')),
                'answer':raw.get('answer',json.dumps(raw.get('risks',[]),ensure_ascii=False)),
                'retrieval_coverage':coverage(raw,ref.get('legal_refs',ref.get('relevant_articles'))) if stage!='workflow' else None})
        if stage=='general_qa' and subset=='original':
            assert len(semantic)==sum(r.get('question_type')=='Tự luận' for r in gold.values())==9
    return result


def main():
    verify_frozen()
    assert gate()['passed'],'Do not run/report a full pass before focused gate passes'
    original=records(OUT/'full/original','original')
    supplementary=records(OUT/'full/supplementary','supplementary')
    old_original=json.loads((BASE/'candidate_r1/per_case.json').read_text(encoding='utf-8'))
    old_supplementary=json.loads((BASE/'supplementary_per_case.json').read_text(encoding='utf-8'))
    metrics={name:{stage:report.summarize([r for r in group if r['stage']==stage]) for stage in report.STAGES}
             for name,group in [('v5_original',old_original),('v6_original',original),('v5_supplementary',old_supplementary),('v6_supplementary',supplementary)]}
    compared=[{**r,'subset':'original'} for r in compare_groups(old_original,original)]+[{**r,'subset':'supplementary'} for r in compare_groups(old_supplementary,supplementary)]
    report.write_csv(OUT/'per_case.csv',original+supplementary)
    dump(OUT/'per_case.json',original+supplementary)
    report.write_csv(OUT/'comparison.csv',compared)
    dump(OUT/'comparison.json',compared)
    continued=(OUT/'STAGE_SOURCES.json').exists()
    dump(OUT/'METRICS.json',{'results':metrics,'full_repetitions':1,'focused_answers_not_merged':True,
        'workflow_continued_across_versions':continued,'not_a_single_fresh_fixed_version_workflow_pass':continued,
        'supplementary_is_now_development':True,'citation_quality_not_rejudged':True,
        'judge_scope':'Only nine ALQAC free-text answers; same extractor for all closed labels',
        'corpus_changed':'Complete official cinema law added; cannot isolate code-only effect'})
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(12,4.5))
    for ax,subset,title in zip(axes,('original','supplementary'),('Bộ gốc · phân tích có tiếp tục','Tập bổ sung · đã dùng để phát triển')):
        for j,(version,color) in enumerate([('v5','#9baab3'),('v6','#117c70')]):
            for i,stage in enumerate(report.STAGES):
                score=metrics[version+'_'+subset][stage]['accuracy']*100
                x=i+(j-.5)*.3
                ax.bar(x,score,.29,color=color,label=version if i==0 else None)
                ax.text(x,score+1,f'{score:.1f}',ha='center',fontsize=9)
        ax.set_xticks(range(3),['Luật chung QA','Hợp đồng QA','Phân tích'])
        ax.set_ylim(0,110);ax.set_ylabel('Accuracy (%)');ax.set_title(title);ax.legend(frameon=False,loc='lower left')
    fig.tight_layout()
    fig.savefig(OUT/'comparison.png',dpi=170,bbox_inches='tight');fig.savefig(OUT/'comparison.svg',bbox_inches='tight');plt.close(fig)
    body=['<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        '<title>ContractLens · vòng sửa tiết kiệm chi phí</title>'+report.STYLE+'</head><body><main>',
        '<h1>Sửa C026 và sáu câu luật chung · chạy chọn lọc và tiếp tục phần còn thiếu</h1>',
        '<nav><a href="per_case.csv">268 kết quả theo từng ca</a><a href="comparison.csv">So sánh từng câu</a><a href="METRICS.json">Số liệu</a><a href="FOCUS_GATE.json">Các lượt chọn lọc</a><a href="VALIDATION.json">Kiểm chứng</a></nav>',
        '<p class="note">Giữ nguyên đề và gold. Tập bổ sung đã được dùng để sửa nên là tập phát triển, không còn kiểm định độc lập. QA được chạy đầy đủ một lượt, không dùng đáp án chọn lọc. Phân tích bị dừng vì tôi tích hợp phần kiểm tra ngoài phạm vi chưa đầy đủ; để tiết kiệm, giữ ca đã đạt và chỉ chạy lại ca chưa kiểm cùng phần chưa chạy sau khi thu hẹp snapshot về đúng sửa C026. C026 được sửa thêm cách đọc chủ thể/hành vi rồi chạy riêng sau khi còn chưa kết luận. Kết quả phân tích bên dưới tổng hợp qua nhiều phiên bản, KHÔNG phải một lượt mới cùng snapshot. STAGE_SOURCES.json và cột raw_source_file truy vết từng ca; chỉ thay ca chưa kiểm, không chọn kết quả tốt nhất và không lặp ba lượt. Không chấm lại căn cứ hàng loạt: không công bố điểm trích dẫn mới; chỉ chín câu tự luận ALQAC dùng cùng bộ chấm ngữ nghĩa độc lập. Nhãn AI chưa có chuyên gia duyệt.</p>',
        '<h2>Kết quả trước–sau</h2><table><tr><th>Tập</th><th>Luồng</th><th>v5</th><th>v6 · một lượt</th><th>Sai / chưa kết luận</th></tr>']
    for subset in ('original','supplementary'):
        for stage in report.STAGES:
            b,a=metrics['v5_'+subset][stage],metrics['v6_'+subset][stage]
            name='ALQAC · QA' if subset=='original' and stage=='general_qa' else 'Luật chung tổng hợp · QA' if stage=='general_qa' else report.STAGES[stage]
            body.append(f'<tr><td>{subset}</td><td>{report.e(name)}</td><td>{b["correct"]}/{b["n"]}</td><td>{a["correct"]}/{a["n"]} · {a["accuracy"]:.2%}</td><td>{a["wrong"]} / {a["unresolved"]}</td></tr>')
    body+=['</table><img src="comparison.png" alt="So sánh trước sau trên bộ gốc và tập bổ sung đã dùng phát triển">',
        '<h2>Nguyên nhân và sửa chung</h2><ul><li>C026: model bỏ điều kiện trả ngay sau đối chiếu và tự thêm hành vi giữ giấy tờ. Validator đọc nguyên văn yêu cầu sửa nhận xét trong hai lượt thử hiện có; vẫn sai thì chưa kiểm, không tự gán hợp lệ.</li><li>VG031: truy vấn rút gọn làm mất nghĩa vụ giảm thiểu; giữ nguyên câu hỏi cùng truy vấn để lấy đủ căn cứ.</li><li>VG032: nhầm xây dựng/trình/tổ chức thực hiện với thẩm quyền ban hành. Prompt yêu cầu tách chủ thể và từng hành vi.</li><li>VG071: gợi ý tên luật chính không tồn tại hoặc luật phụ có tên nhưng không có nội dung. Tra tên bỏ khác biệt dấu phẩy/khoảng trắng; nếu nguồn chính không xác minh hoặc truy xuất rỗng thì tìm lại theo đúng loại văn bản, tránh thông tư hướng dẫn thay luật gốc.</li><li>VG092: Điều người dùng nêu bị bỏ qua; bổ sung tra đúng Điều trong văn bản kho đã xác minh, không dùng Điều gold hay số Điều do model đoán.</li><li>VG121/VG122: corpus có danh tính nhưng thiếu chunk Luật Điện ảnh. Nạp toàn bộ luật từ PDF chính thức, không nạp đề/nhãn; giữ manifest/hash. Vì corpus và mã cùng đổi, không gán toàn bộ mức tăng cho riêng prompt.</li></ul>',
        '<h2>Bảy ca mục tiêu sau khi chạy và tiếp tục</h2>']
    for r in original+supplementary:
        if (r['subset']=='original' and r['stage']=='workflow' and r['id']=='C026') or (r['subset']=='supplementary' and r['stage']=='general_qa' and r['id'] in TARGETS):
            body.append(f'<p>{r["id"]}: gold {r["gold"]} · dự đoán {report.e(r["prediction"])} · {report.e(r["outcome"])}</p>')
    body+=['<h2>Mọi kết quả theo ca, kể cả hồi quy</h2>']
    old={(subset,r['stage'],r['id']):r for subset,g in [('original',old_original),('supplementary',old_supplementary)] for r in g}
    for r in original+supplementary:
        before=old[(r['subset'],r['stage'],r['id'])]
        change='fixed' if not before['correct'] and r['correct'] else 'regressed' if before['correct'] and not r['correct'] else 'unchanged'
        body+=[f'<details><summary>{r["subset"]} · {r["stage"]} · {r["id"]} · {r["outcome"]} · {change}</summary>',
            '<pre>'+report.e(r['text'] or r['question'])+'</pre>',
            f'<p>Gold {report.e(r["gold"])} · trước {report.e(before["prediction"])} · sau {report.e(r["prediction"])}</p>',
            '<h3>Trước</h3><pre>'+report.e(before['answer'])+'</pre><h3>Sau</h3><pre>'+report.e(r['answer'])+'</pre></details>']
    body+=['<p>Không triển khai sản phẩm, không commit/push. Điểm phân tích chỉ quy đổi phát hiện ở Điều 2, không chứng nhận toàn hợp đồng. Không có lượt lặp hay suy luận ý nghĩa thống kê mới. Các giới hạn chấm nhãn/hiệu lực của bộ gốc vẫn giữ nguyên.</p></main></body></html>']
    (OUT/'index.html').write_text('\n'.join(body),encoding='utf-8')
    print(json.dumps({key:{s:group[s]['correct'] for s in report.STAGES} for key,group in metrics.items()}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['gate','report']);args=parser.parse_args()
    if args.action=='gate':
        if not gate()['passed']:raise SystemExit(2)
    else:main()
