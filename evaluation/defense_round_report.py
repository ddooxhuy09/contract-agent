"""Report every retained round, supplementary case and regression without choosing runs."""
from __future__ import annotations

import hashlib
import json
import random
import statistics
from datetime import datetime, timezone
from pathlib import Path

from evaluation import dual_report as report
from evaluation.compare_three_runs import compare_groups
from evaluation.defense_evidence_audit import coverage
from evaluation.defense_validation import DATASET, OUT, verify_frozen
from evaluation.dual_benchmark import ROOT, digest, dump, rows

BASE = ROOT/'outputs/defense_eval_20261206_v4'
STAGES = report.STAGES


def supplementary_records(path):
    result=[]
    for stage in STAGES:
        subset='general' if stage=='general_qa' else 'contracts'
        inputs={r['id']:r for r in rows(DATASET/subset/'inputs.jsonl')}
        gold=report.checked_map(DATASET/subset/'gold.jsonl',inputs)
        raw=report.checked_map(path/(stage+'.jsonl'),inputs)
        extraction=report.checked_map(path/(stage+'_extraction.jsonl'),inputs) if stage!='workflow' else {}
        judges=report.checked_map(path/(stage+'_judge.jsonl'),inputs) if stage!='workflow' else {}
        for uid,ref in gold.items():
            prediction=report.workflow_label(raw[uid]) if stage=='workflow' else extraction[uid]['label']
            correct=prediction==ref['label']
            result.append({'id':uid,'stage':stage,'question':inputs[uid]['question'],
                'text':inputs[uid].get('text'),'question_type':'Đúng/Sai','gold':ref['label'],
                'prediction':prediction,'correct':correct,'outcome':report.outcome(prediction,correct),
                'status':raw[uid]['status'],'seconds':raw[uid]['seconds'],
                'topic':ref.get('topic',ref.get('document')),'pair_id':ref.get('pair_id'),
                'answer':raw[uid].get('answer',json.dumps(raw[uid].get('risks',[]),ensure_ascii=False)),
                'judge':judges.get(uid),'extraction':extraction.get(uid),
                'legal_refs':ref.get('legal_refs',ref.get('relevant_articles')),
                'rationale':ref['rationale']})
    return result


def stability(groups):
    assert len(groups)==3
    ids={r['id'] for r in groups[0]}
    assert all({r['id'] for r in g}==ids and len(g)==48 for g in groups)
    maps=[{r['id']:r for r in group} for group in groups]
    scores=[sum(r['correct'] for r in group)/48 for group in groups]
    return {'unique_cases':48,'runs':3,'accuracies':scores,'mean_accuracy':statistics.mean(scores),
        'min_accuracy':min(scores),'max_accuracy':max(scores),
        'cases_always_correct':sum(all(m[uid]['correct'] for m in maps) for uid in ids),
        'cases_prediction_changed':sum(len({m[uid]['prediction'] for m in maps})>1 for uid in ids)}


def paired_interval(before,after):
    """Bootstrap 24 minimal pairs, averaging the three runs within each fixed case."""
    b=[{r['id']:r for r in g} for g in before]
    a=[{r['id']:r for r in g} for g in after]
    pairs={r['pair_id'] for r in before[0]}
    differences=[]
    for pair in sorted(pairs):
        ids=[r['id'] for r in before[0] if r['pair_id']==pair]
        assert len(ids)==2
        differences.append(statistics.mean(float(m[uid]['correct']) for m in a for uid in ids)
                           -statistics.mean(float(m[uid]['correct']) for m in b for uid in ids))
    rng=random.Random(20261207)
    samples=sorted(statistics.mean(rng.choices(differences,k=len(differences))) for _ in range(1000))
    return {'mean_difference':statistics.mean(differences),'bootstrap_95_interval':[samples[24],samples[974]],
        'unit':'24 fixed minimal pairs; 3 repeated runs per case','seed':20261207,
        'limitation':'Conditional resampling of synthetic pairs; no population-level or expert-validated claim.'}


def main():
    verify_frozen()
    protocol=json.loads((OUT/'PROTOCOL.json').read_text(encoding='utf-8'))
    for name,expected in {**protocol['original_inputs'],**protocol['original_gold']}.items():
        assert digest(ROOT/name)==expected,'Original input or gold changed'
    lock=json.loads((OUT/'candidate_r1/RUN_LOCK.json').read_text(encoding='utf-8'))
    for name,expected in lock['code'].items():
        assert digest(OUT/'runtime'/name if name.startswith('app/') else ROOT/name)==expected,name
    changed=[str(p.relative_to(OUT/'runtime')).replace('\\','/') for p in (OUT/'runtime/app').rglob('*.py')
             if digest(p)!=digest(BASE/'runtime'/p.relative_to(OUT/'runtime'))]
    dump(OUT/'CONTROLLED_SCOPE.json',{'baseline':'v4','changed_app_files':changed,
        'no_original_gold_changes':True,'no_corpus_additions_in_this_round':True,
        'unrelated_workspace_changes_excluded':True,'api_schema_graph_retry_unchanged':True})
    # Original scorer and temporal audit are reused, never re-labeling historical questions.
    report.report(OUT/'candidate_r1')
    before=report.general_records(BASE)+report.contract_records(BASE)
    after=report.general_records(OUT/'candidate_r1')+report.contract_records(OUT/'candidate_r1')
    compared=compare_groups(before,after)
    report.write_csv(OUT/'comparison_per_case.csv',compared)
    dump(OUT/'comparison_per_case.json',compared)
    repeated={version:[] for version in ('baseline','candidate')}
    repeated['baseline'].append(report.contract_records(BASE))
    repeated['candidate'].append([r for r in after if r['stage']!='general_qa'])
    for version in repeated:
        for n in (2,3):
            repeated[version].append(report.contract_records(OUT/f'{version}_r{n}'))
    stable={}; intervals={}
    for stage in ('contract_qa','workflow'):
        selected={v:[[r for r in g if r['stage']==stage] for g in groups] for v,groups in repeated.items()}
        stable[stage]={v:stability(g) for v,g in selected.items()}
        intervals[stage]=paired_interval(selected['baseline'],selected['candidate'])
    supp=supplementary_records(OUT/'supplementary')
    report.write_csv(OUT/'supplementary_per_case.csv',supp)
    dump(OUT/'supplementary_per_case.json',supp)
    metrics={key:{s:report.summarize([r for r in group if r['stage']==s]) for s in STAGES}
             for key,group in [('v4',before),('candidate_r1',after),('supplementary',supp)]}
    audits=[]
    for version,path,group in [('v4',BASE,before),('candidate',OUT/'candidate_r1',after),('supplementary',OUT/'supplementary',supp)]:
        for stage in ('general_qa','contract_qa'):
            predictions={r['id']:r for r in rows(path/(stage+'.jsonl'))}
            for record in group:
                if record['stage']!=stage:
                    continue
                detail=coverage(predictions[record['id']],record['legal_refs'])
                category=('correct' if record['correct'] else
                    'reference_context_missing' if not detail['any_reference_found'] else 'reasoning_or_label_review')
                audits.append({'version':version,'stage':stage,'id':record['id'],
                    'outcome':record['outcome'],'category':category,**detail})
    dump(OUT/'evidence_audit.json',audits)
    report.write_csv(OUT/'evidence_audit.csv',audits)
    evidence_metrics={}
    for version in ('v4','candidate','supplementary'):
        evidence_metrics[version]={}
        for stage in ('general_qa','contract_qa'):
            group=[r for r in audits if r['version']==version and r['stage']==stage]
            evidence_metrics[version][stage]={'n':len(group),
                'any_gold_article_in_actual_context':sum(r['any_reference_found'] for r in group),
                'all_gold_articles_in_actual_context':sum(r['all_references_found'] for r in group),
                'mean_reference_coverage':statistics.mean(r['reference_coverage'] for r in group)}
    totals={s:{kind:sum(r['stage']==s and r['change']==kind for r in compared)
               for kind in ('fixed','regressed','unchanged')} for s in STAGES}
    result={'created_at':datetime.now(timezone.utc).isoformat(),'metrics':metrics,'stability':stable,
        'paired_bootstrap':intervals,'v4_to_candidate_r1':totals,'evidence_metrics':evidence_metrics,
        'supplementary_synthetic_AI_labels_not_expert_reviewed':True,
        'new_test_not_used_to_tune':True,'original_inputs_gold_unchanged':True}
    dump(OUT/'FINAL_METRICS.json',result)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(13,5))
    for j,(key,label,color) in enumerate([('v4','v4','#9baab3'),('candidate_r1','Bản sửa · lượt 1','#117c70')]):
        for i,s in enumerate(STAGES):
            value=metrics[key][s]['accuracy']*100
            x=i+(j-.5)*.32
            axes[0].bar(x,value,.31,label=label if i==0 else None,color=color)
            axes[0].text(x,value+1,f'{value:.1f}',ha='center',fontsize=9)
    axes[0].set_xticks(range(3),['ALQAC QA','Hợp đồng QA','Phân tích'])
    axes[0].set_title('Cùng đề, nhãn, model · lượt 1')
    axes[0].legend(frameon=False,loc='upper left',bbox_to_anchor=(0,-.13),ncol=2)
    for j,(version,color) in enumerate([('baseline','#9baab3'),('candidate','#117c70')]):
        for i,s in enumerate(('contract_qa','workflow')):
            m=stable[s][version]; x=i+(j-.5)*.32; mean=m['mean_accuracy']*100
            axes[1].bar(x,mean,.31,color=color)
            axes[1].errorbar(x,mean,yerr=[[mean-m['min_accuracy']*100],[m['max_accuracy']*100-mean]],fmt='none',color='#183140',capsize=4)
            axes[1].text(x,mean+3,f'{mean:.1f}',ha='center',fontsize=9)
    axes[1].set_xticks(range(2),['Hợp đồng QA','Phân tích'])
    axes[1].set_title('48 câu × 3 lượt · trung bình và min–max')
    for ax in axes:
        ax.set_ylim(0,110); ax.set_ylabel('Accuracy (%)')
    fig.tight_layout()
    for ext in ('png','svg'):fig.savefig(OUT/f'comparison.{ext}',dpi=170,bbox_inches='tight')
    plt.close(fig)
    fig,ax=plt.subplots(figsize=(8,4))
    values=[metrics['supplementary'][s]['accuracy']*100 for s in STAGES]
    bars=ax.bar(['Luật chung tổng hợp · QA','Hợp đồng · QA','Hợp đồng · Phân tích'],values,color=['#508fa5','#117c70','#81589b'])
    ax.bar_label(bars,labels=[f'{v:.1f}%' for v in values],padding=4)
    ax.set_ylim(0,110);ax.set_title('Kiểm định bổ sung · nhãn AI, chưa có chuyên gia duyệt');ax.set_ylabel('Accuracy (%)')
    fig.tight_layout();fig.savefig(OUT/'supplementary.png',dpi=170,bbox_inches='tight');plt.close(fig)
    body=['<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        '<title>ContractLens · kết quả cải thiện và kiểm định bổ sung</title>'+report.STYLE+'</head><body><main>',
        '<h1>ContractLens · cải thiện, độ ổn định và kiểm định bổ sung</h1>',
        '<nav><a href="comparison_per_case.csv">196 cặp trước–sau</a><a href="supplementary_per_case.csv">Tập mới</a><a href="FINAL_METRICS.json">Số liệu</a><a href="candidate_r1/index.html">Chi tiết hai bộ gốc</a><a href="DEFENSE_BRIEF.txt">Dàn ý và phản biện</a><a href="VALIDATION.json">Kiểm chứng</a></nav>',
        '<p class="note">ALQAC là phép đo ứng dụng QA trên private test được cấp quyền, không phải leaderboard chính thức. Bộ hợp đồng chỉ gồm điều khoản lao động. Hai bộ gốc đã được dùng để phát triển; tập bổ sung khóa trước khi sửa và chỉ chạy sau khi chốt mã, nhưng do AI tạo/kiểm nhãn, không phải test chuyên gia độc lập. Không có bảo đảm thay thế thẩm định pháp lý.</p>',
        '<h2>Kết quả lượt 1 · đủ mẫu</h2><table><tr><th>Luồng</th><th>v4</th><th>Bản sửa</th><th>Sai / chưa kết luận</th><th>Đúng mới / hồi quy</th></tr>']
    for s in STAGES:
        b,a=metrics['v4'][s],metrics['candidate_r1'][s]
        body.append(f'<tr><td>{report.e(STAGES[s])}</td><td>{b["correct"]}/{b["n"]} · {b["accuracy"]:.2%}</td><td>{a["correct"]}/{a["n"]} · {a["accuracy"]:.2%}</td><td>{a["wrong"]} / {a["unresolved"]}</td><td>{totals[s]["fixed"]} / {totals[s]["regressed"]}</td></tr>')
    body+=['</table><img src="comparison.png" alt="So sánh lượt đầu và độ dao động qua ba lượt">',
        '<h2>Ba lượt trên cùng 48 câu · không coi là 144 câu độc lập</h2><table><tr><th>Luồng</th><th>Phiên bản</th><th>Từng lượt</th><th>Trung bình</th><th>Luôn đúng / đổi dự đoán</th></tr>']
    for s in stable:
        for v,m in stable[s].items():
            scores=' · '.join(f'{x:.2%}' for x in m['accuracies'])
            body.append(f'<tr><td>{report.e(STAGES[s])}</td><td>{v}</td><td>{scores}</td><td>{m["mean_accuracy"]:.2%}</td><td>{m["cases_always_correct"]} / {m["cases_prediction_changed"]}</td></tr>')
    interval_text='; '.join(f'{STAGES[s]}: [{v["bootstrap_95_interval"][0]:.2%}, {v["bootstrap_95_interval"][1]:.2%}]' for s,v in intervals.items())
    body+=['</table><p>Bootstrap theo 24 cặp chỉ là phân tích độ nhạy trên dữ liệu tổng hợp cố định; không suy thành khoảng tin cậy cho mọi hợp đồng thực tế. Khoảng 95% của chênh lệch: '+report.e(interval_text)+'. Các khoảng chạm hoặc chứa 0, nên không tuyên bố cải thiện có ý nghĩa thống kê. Chi tiết trong FINAL_METRICS.json.</p>',
        '<h2>Căn cứ thực hệ thống đã thấy</h2><p>Đối chiếu định danh văn bản–Điều gold với path có trong context thật, không chèn gold sau inference. Đây là độ phủ căn cứ tham chiếu, chưa đánh giá tương đương của luật sửa đổi hoặc mọi căn cứ hợp lệ khác. Chưa có căn cứ gold không tự chứng minh corpus thiếu.</p>',
        '<table><tr><th>Luồng</th><th>v4: thấy ít nhất một căn cứ</th><th>Bản sửa</th><th>Đúng kèm căn cứ đúng · chấm AI</th></tr>']
    for s in ('general_qa','contract_qa'):
        b=evidence_metrics['v4'][s];a=evidence_metrics['candidate'][s]
        body.append(f'<tr><td>{report.e(STAGES[s])}</td><td>{b["any_gold_article_in_actual_context"]}/{b["n"]}</td><td>{a["any_gold_article_in_actual_context"]}/{a["n"]}</td><td>{metrics["candidate_r1"][s].get("correct_and_citation_correct","—")}</td></tr>')
    body+=['</table><h2>Tập kiểm định bổ sung · báo riêng</h2><img src="supplementary.png" alt="Điểm tập kiểm định bổ sung">',
        '<p>24 câu luật chung ở 12 luật; 24 điều khoản lao động ở 12 cặp, cân bằng nhãn. Câu luật chung dùng Điều ngoài các Điều tham chiếu ALQAC khi đủ nguồn. Một nguồn scan được AI chép từ ảnh Công báo, có hash ảnh/PDF. Nguồn hợp nhất có thể ban hành sau ngày đối chiếu; bước kiểm nhãn đã yêu cầu loại nội dung có hiệu lực tương lai nhưng chưa có chuyên gia xác nhận.</p>',
        '<h2>Các ca từng cần sửa</h2>']
    for r in compared:
        if r['stage']=='workflow' and r['id'] in ('C010','C021','C041','C048','C015','C026','C028','C037'):
            body.append(f'<p>{r["id"]}: {report.e(r["before_prediction"])} → {report.e(r["after_prediction"])}; gold {report.e(r["gold"])}; {report.e(r["change"])}</p>')
    body+=['<h2>Mọi ca thay đổi và lỗi còn lại · lượt 1</h2>']
    for row in compared:
        if row['change']=='unchanged' and row['after_outcome']=='correct':continue
        body+=[f'<details><summary>{report.e(STAGES[row["stage"]])} · {row["id"]} · {report.e(row["change"])} · {report.e(row["after_outcome"])}</summary>',
            '<pre>'+report.e(row['contract_text'] or row['question'])+'</pre>',
            f'<p>Gold: {report.e(row["gold"])} · trước: {report.e(row["before_prediction"])} · sau: {report.e(row["after_prediction"])}</p>',
            '<h3>Trước</h3><pre>'+report.e(row['before_answer'])+'</pre><h3>Sau</h3><pre>'+report.e(row['after_answer'])+'</pre></details>']
    body+=['<h2>Toàn bộ tập mới</h2>']
    for r in supp:
        label='Luật chung tổng hợp · QA' if r['stage']=='general_qa' else STAGES[r['stage']]
        body+=[f'<details><summary>{report.e(label)} · {r["id"]} · {report.e(r["outcome"])}</summary>',
            '<pre>'+report.e(r['text'] or r['question'])+'</pre>',
            f'<p>Gold {report.e(r["gold"])} · dự đoán {report.e(r["prediction"])}</p><pre>{report.e(r["answer"])}</pre></details>']
    body+=['<h2>Giới hạn cần trình bày</h2><p>Không sửa nhãn để tăng điểm, không loại câu chưa kết luận, không chọn lượt tốt nhất. Không đổi model/embedding hoặc thêm corpus trong lượt này. Không triển khai sản phẩm. Câu tự luận, chất lượng căn cứ và nhãn tập mới đều chưa được chuyên gia hiệu chuẩn. Đúng trong phân tích chỉ nghĩa không gắn cờ vi phạm tại Điều 2; không chứng nhận toàn hợp đồng hợp pháp. Dữ liệu ALQAC giữ riêng theo quyền truy cập đã cấp.</p></main></body></html>']
    (OUT/'index.html').write_text('\n'.join(body),encoding='utf-8')
    print(json.dumps({key:{s:m['correct'] for s,m in group.items()} for key,group in metrics.items()}))
    print('Three-run stability:',json.dumps(stable))


def manifest():
    paths=[p for p in OUT.rglob('*') if p.is_file() and p.suffix in ('.json','.jsonl','.csv','.html','.png','.svg','.txt')
           and 'before_changes' not in p.parts and 'runtime' not in p.parts and p.name!='FINAL_MANIFEST.json']
    dump(OUT/'FINAL_MANIFEST.json',{'created_at':datetime.now(timezone.utc).isoformat(),
        'files':{str(p.relative_to(OUT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        'report_code_sha256':digest(Path(__file__))})


if __name__=='__main__':
    main()
    manifest()
