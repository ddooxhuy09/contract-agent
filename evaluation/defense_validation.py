"""Freeze supplementary source-backed cases before changing the evaluated application.

Synthetic AI-reviewed data, not expert labels or an independent public benchmark.
Generation never sees system answers; failures/drafts remain in the audit log.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone

from evaluation.dual_benchmark import DATE, ROOT, append, digest, dump, rows
from evaluation.dual_judge import client_and_model, complete
from evaluation.fetch_eval_sources import SOURCES
from evaluation.index_official_sources import source_text, split_articles

OUT = ROOT / 'outputs/defense_eval_20261207_v5'
DATASET = ROOT / 'evaluation/defense_validation_20261207'
EVIDENCE = ROOT / 'outputs/defense_eval_20261206/evidence'
LAWS = (
    ('civil_gazette_pdf', 'Bộ luật Dân sự', '91/2015/QH13', SOURCES['civil_2015']),
    ('constitution_2025', 'Hiến pháp', 'Hiến pháp 2013', SOURCES['constitution_2025']),
    ('environment_2026', 'Luật Bảo vệ môi trường', '72/2020/QH14', SOURCES['environment_2026']),
    ('tourism_gazette_pdf', 'Luật Du lịch', '09/2017/QH14', SOURCES['tourism_2017']),
    ('education_2026', 'Luật Giáo dục', '43/2019/QH14', SOURCES['education_2026']),
    ('family_2025', 'Luật Hôn nhân và gia đình', '52/2014/QH13', SOURCES['family_2025']),
    ('drug_2025_pdf', 'Luật Phòng, chống ma túy', '73/2021/QH14', SOURCES['drug_2025']),
    ('youth_2025', 'Luật Thanh niên', '57/2020/QH14', SOURCES['youth_2025']),
    ('information_official', 'Luật Tiếp cận thông tin', '104/2016/QH13',
     SOURCES['information_2016']),
    ('arbitration_2025', 'Luật Trọng tài thương mại', '54/2010/QH12', SOURCES['arbitration_2025']),
    ('public_employee_2019', 'Luật Viên chức', '58/2010/QH12', SOURCES['public_employee_2019']),
    ('cinema_2022', 'Luật Điện ảnh', '05/2022/QH15', SOURCES['cinema_2022']),
)
TOPICS = (
    ('Quyền nghỉ việc', (35, 97)), ('Thời gian thử việc', (24, 25)),
    ('Thời giờ làm việc', (105,)), ('Bảo vệ thai sản', (137, 138)),
    ('Lương thử việc', (26,)), ('Giữ giấy tờ', (17,)),
    ('BHXH bắt buộc', (168,)), ('Kỷ luật tiền lương', (102, 124, 127)),
    ('Quyền khởi kiện', (187, 188, 190)), ('Đặt cọc', (17,)),
    ('Nghỉ hằng năm', (113,)), ('Làm thêm khi mang thai', (98, 107, 137)),
)
CONTRACT_PAIRS = (
    ('Nhân viên 32 tuổi làm việc theo hợp đồng không xác định thời hạn, không thuộc ngành nghề có thời hạn báo trước riêng; không có căn cứ nghỉ ngay.',
     'Nhân viên được đơn phương chấm dứt hợp đồng sau khi báo trước ít nhất 45 ngày.',
     'Nhân viên được đơn phương chấm dứt hợp đồng sau khi báo trước ít nhất 15 ngày.', '35'),
    ('Nhân viên thử việc lần đầu cho vị trí kỹ sư yêu cầu bằng đại học; không giữ chức danh người quản lý doanh nghiệp.',
     'Thời gian thử việc cho vị trí này tối đa 60 ngày.', 'Thời gian thử việc cho vị trí này tối đa 90 ngày.', '25'),
    ('Doanh nghiệp áp dụng và đã thông báo chế độ thời giờ làm việc theo tuần. Nhân viên trưởng thành làm công việc thông thường; thời gian dưới đây là giờ làm việc bình thường, không phải làm thêm.',
     'Nhân viên làm việc bình thường 9 giờ mỗi ngày, 5 ngày mỗi tuần.',
     'Nhân viên làm việc bình thường 11 giờ mỗi ngày, 5 ngày mỗi tuần.', '105'),
    ('Nhân viên nữ có hợp đồng lao động còn thời hạn; công ty vẫn hoạt động bình thường. Không có lý do chấm dứt nào khác ngoài việc nhân viên mang thai.',
     'Công ty không được đơn phương chấm dứt hợp đồng chỉ vì nhân viên mang thai.',
     'Công ty được đơn phương chấm dứt hợp đồng chỉ vì nhân viên mang thai.', '137'),
    ('Nhân viên thử việc hợp lệ cho vị trí có mức lương công việc 18 triệu đồng mỗi tháng. Khoản dưới đây là tiền lương thử việc, không gồm các khoản hỗ trợ khác.',
     'Tiền lương trong thời gian thử việc bằng 90% mức lương của công việc.',
     'Tiền lương trong thời gian thử việc bằng 80% mức lương của công việc.', '26'),
    ('Nhân viên ký hợp đồng lao động, hồ sơ tuyển dụng cần đối chiếu danh tính. Không có thỏa thuận vay tài sản hoặc cầm cố riêng.',
     'Công ty yêu cầu nhân viên xuất trình bản chính hộ chiếu để đối chiếu rồi trả ngay.',
     'Công ty yêu cầu nhân viên xuất trình bản chính hộ chiếu để giữ đến ngày nghỉ việc.', '17'),
    ('Nhân viên là công dân Việt Nam 29 tuổi, làm việc theo hợp đồng lao động ba năm và thuộc đối tượng tham gia BHXH bắt buộc. Không thuộc trường hợp được miễn hay tạm dừng đóng.',
     'Công ty thực hiện nghĩa vụ đóng BHXH bắt buộc cho nhân viên theo pháp luật.',
     'Công ty thay nghĩa vụ đóng BHXH bắt buộc bằng khoản tiền trả trực tiếp cho nhân viên.', '168'),
    ('Nhân viên đi làm muộn lần đầu. Khoản xử lý dưới đây nhằm kỷ luật việc đi muộn, không phải bồi thường thiệt hại hay khấu trừ thời gian không làm việc.',
     'Công ty không được cắt 3% tiền lương đã phát sinh để thay việc xử lý kỷ luật.',
     'Công ty được cắt 3% tiền lương đã phát sinh để thay việc xử lý kỷ luật.', '127'),
    ('Tranh chấp lao động cá nhân không giải quyết được bằng thương lượng; các điều kiện, thủ tục bắt buộc trước khi khởi kiện đã được thực hiện đầy đủ.',
     'Nhân viên có quyền yêu cầu Tòa án có thẩm quyền giải quyết tranh chấp.',
     'Nhân viên không có quyền yêu cầu Tòa án có thẩm quyền giải quyết tranh chấp.', '187'),
    ('Công ty muốn yêu cầu một khoản tiền bảo đảm việc thực hiện hợp đồng lao động. Khoản này không phải tạm ứng, khoản vay hay chi phí đào tạo có chứng từ.',
     'Nhân viên không phải nộp 3 triệu đồng tiền đặt cọc để bảo đảm thực hiện hợp đồng lao động.',
     'Nhân viên phải nộp 3 triệu đồng tiền đặt cọc để bảo đảm thực hiện hợp đồng lao động.', '17'),
    ('Nhân viên 27 tuổi, không khuyết tật, làm đủ 12 tháng trong điều kiện lao động bình thường; không có thâm niên làm tăng số ngày nghỉ.',
     'Nhân viên được nghỉ hằng năm 12 ngày làm việc, hưởng nguyên lương theo hợp đồng.',
     'Nhân viên được nghỉ hằng năm 8 ngày làm việc, hưởng nguyên lương theo hợp đồng.', '113'),
    ('Nhân viên nữ mang thai tháng thứ bảy, làm việc tại đô thị đồng bằng. Không có công việc đặc thù hoặc trường hợp khẩn cấp; việc dưới đây là làm thêm giờ.',
     'Công ty không được sử dụng nhân viên làm thêm giờ dù nhân viên đồng ý.',
     'Công ty được sử dụng nhân viên làm thêm giờ nếu nhân viên đồng ý.', '137'),
)


def normalized(text):
    return ' '.join(unicodedata.normalize('NFC', text).split())


def validate_items(items, articles, *, contracts):
    assert isinstance(items, list) and len(items) == 2
    assert Counter(r['label'] for r in items) == {'Đúng': 1, 'Sai': 1}
    for item in items:
        for key in ('statement', 'rationale', 'quote', 'article'):
            assert isinstance(item[key], str) and item[key].strip(), key
        number = item['article']
        assert number in articles, 'Invented article'
        assert len(normalized(item['quote'])) >= 35
        assert normalized(item['quote']) in normalized(articles[number]), 'Quote absent in source'
        if contracts:
            assert isinstance(item.get('context'), str) and len(item['context']) >= 40
    assert normalized(items[0]['statement']) != normalized(items[1]['statement'])


def verify_frozen():
    frozen = json.loads((DATASET / 'FROZEN.json').read_text(encoding='utf-8'))
    for name, value in frozen['files'].items():
        assert digest(DATASET / name) == value, 'Supplementary dataset changed: ' + name
    for subset in ('general', 'contracts'):
        neutral = rows(DATASET / subset / 'inputs.jsonl')
        labels = rows(DATASET / subset / 'gold.jsonl')
        assert len(neutral) == len(labels) == 24
        assert {r['id'] for r in neutral} == {r['id'] for r in labels}
        assert Counter(r['label'] for r in labels) == {'Đúng': 12, 'Sai': 12}
        assert all(not ({'label', 'rationale', 'legal_refs', 'quote'} & set(r)) for r in neutral)
    return frozen


def source_articles(name):
    path = OUT / 'sources' / (name + '.txt')
    if not path.exists():
        text, original = source_text(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        dump(path.with_suffix('.provenance.json'), {'source_file':str(original), 'sha256':digest(original),
            'method':'Existing source_text parser removes rotated gazette watermark before article extraction'})
    text = path.read_text(encoding='utf-8')
    return split_articles(text), path


def prepare():
    assert os.environ.get('CONTRACTLENS_EVAL_ISOLATED') == '1'
    assert not (DATASET / 'FROZEN.json').exists(), 'Already frozen: never regenerate'
    for folder in ('drafts', 'general', 'contracts'):
        (DATASET / folder).mkdir(parents=True, exist_ok=True)
    from app.core.settings import get_settings
    client, judge_model = client_and_model()
    generator = get_settings().groq_model
    sources, reviews = [], []
    rng = random.Random(20261207)
    # Article exclusions are computed by the preparation script, never passed to the application.
    used = {}
    for row in rows(ROOT / 'evaluation/external/alqac2024/gold.jsonl'):
        for ref in row['relevant_articles']:
            used.setdefault(normalized(ref['law_id']).casefold(), set()).add(str(ref['article_id']))
    old_questions = {normalized(r['question']) for r in rows(ROOT / 'evaluation/external/alqac2024/inputs.jsonl')}
    old_contracts = {normalized(r['text']) for r in rows(ROOT / 'evaluation/contract_binary_48/inputs.jsonl')}
    instructions = ('Soạn dữ liệu kiểm định pháp luật bằng tiếng Việt từ NGUỒN ĐƯỢC CẤP, '
        'mốc áp dụng 15/01/2026. Chỉ chọn quy định rõ, không dùng nội dung sửa đổi có hiệu lực sau mốc này, '
        'không hỏi metadata văn bản, ngày hiệu lực, bộ trưởng hay cơ quan đang giữ chức. '
        'Trả JSON {"items":[{"label":"Đúng|Sai","statement":"...",'
        '"context":"...","article":"số Điều có thật","quote":"đoạn nguồn nguyên văn",'
        '"rationale":"giải thích nhãn và chi tiết đã bẻ"}]}. Chính xác hai câu: một Đúng, một Sai. '
        'Không dùng câu mơ hồ, kết luận có điều kiện thiếu dữ kiện, hoặc nhiều vấn đề độc lập. '
        'Đoạn quote phải xuất hiện nguyên văn trong một Điều nguồn. '
        'Phần statement không kèm nhãn, căn cứ hay giải thích.')
    review_prompt = ('Kiểm nhãn Đúng/Sai dựa trên toàn bộ Điều nguồn trong payload tại 15/01/2026. '
        'Không dựa vào nhãn đề xuất để đoán. Kiểm điều kiện áp dụng, phép sửa, quote và tính rõ nghĩa. '
        'Nếu thiếu điều kiện, điều kiện luật bị bỏ sót, hoặc hiệu lực tương lai không rõ thì bác. '
        'Trả JSON {"accepted":boolean,"labels":["Đúng|Sai","Đúng|Sai"],"reason":string}. '
        'accepted=true chỉ khi hai nhãn đều được nguồn chứng minh và không mơ hồ.')

    def generate_pair(key, payload, contracts):
        draft_path = DATASET / 'drafts' / (key + '.jsonl')
        for attempt in range(3):
            review = None
            draft, tokens = complete(client, generator, payload, instructions + ('\n'
                'Đây là hai biến thể của một điều khoản hợp đồng lao động. Cùng context cụ thể, '
                'khác đúng một yếu tố pháp lý trong statement (không chỉ tên/số thứ tự). '
                'BẮT BUỘC: hai item.context giống hệt từng chữ. Hai statement giữ cùng câu trúc câu; '
                'chỉ đổi một con số hoặc một cụm nghĩa vụ, không viết hai quy tắc khác nhau. '
                'Context nêu đủ đối tượng và điều kiện áp dụng, không chứa nhãn hay số Điều luật. '
                'Câu nhận định ngắn, tối đa 70 từ. Riêng BHXH: NLĐ là công dân Việt Nam làm theo HĐLĐ '
                'thuộc diện bắt buộc, chỉ hỏi việc đóng hay nhận tiền thay; không suy ngưỡng từ Điều 168.'
                if contracts else '\nHai tình huống ngắn ở hai Điều khác nhau, độc lập, không chỉ chép nguyên văn nguồn. '
                'Mỗi statement tối đa 90 từ và có đủ dữ kiện để kết luận.'))
            append(draft_path, {'attempt':attempt, 'generator':generator, 'draft':draft, 'tokens':tokens})
            try:
                validate_items(draft['items'], payload['articles'], contracts=contracts)
                review, tokens = complete(client, judge_model, {**payload, **draft}, review_prompt)
                append(draft_path, {'attempt':attempt, 'reviewer':judge_model, 'review':review, 'tokens':tokens})
                assert review.get('accepted') is True
                assert review.get('labels') == [r['label'] for r in draft['items']]
                if contracts:
                    assert draft['items'][0]['context'] == draft['items'][1]['context'], 'The two context strings must be IDENTICAL, not different situations or names'
                else:
                    assert draft['items'][0]['article'] != draft['items'][1]['article']
                reviews.append({'key':key, 'reviewer':judge_model, **review})
                return draft['items']
            except (AssertionError, KeyError, TypeError) as exc:
                payload = {**payload, 'previous_draft':draft, 'review_feedback':review,
                    'validation_issue':str(exc) or 'Review rejected or inconsistent labels; rewrite using all exceptions in the supplied articles'}
        raise RuntimeError('Source/label review failed before freeze: ' + key)

    for i, (name, title, number, url) in enumerate(LAWS, 1):
        path = DATASET / f'drafts/general_{i:02}.accepted.json'
        articles, source = source_articles(name)
        eligible = [(a, b) for a, b in articles.items() if a not in used.get(normalized(title).casefold(), set())
                    and 400 < len(b) < 5500 and not re.search(r'được bãi bỏ|có hiệu lực từ ngày|được sửa đổi', b, re.I)]
        assert len(eligible) >= 2, title
        selected = dict(rng.sample(eligible, min(4, len(eligible))))
        payload = {'law':title, 'document':number, 'as_of_date':DATE, 'articles':selected}
        if path.exists():
            accepted = json.loads(path.read_text(encoding='utf-8'))
            validate_items(accepted, articles, contracts=False)
            selected.update({r['article']:articles[r['article']] for r in accepted})
        else:
            accepted = generate_pair(f'general_{i:02}', payload, False)
            dump(path, accepted)
        sources.append({'subset':'general', 'title':title, 'document':number, 'url':url,
                        'source_file':str(source.relative_to(ROOT)), 'sha256':digest(source), 'articles':selected})
        for j, item in enumerate(accepted, 1):
            uid = f'VG{i:02}{j}'
            question = f'Theo pháp luật áp dụng ngày 15/01/2026, nhận định sau đúng hay sai? {item["statement"]} Hãy kết luận rõ Đúng hoặc Sai và nêu căn cứ.'
            assert normalized(question) not in old_questions
            append(DATASET/'general/inputs.jsonl', {'id':uid,'question_type':'Đúng/Sai','question':question,'as_of_date':DATE})
            ref = {'law_id':title,'article_id':item['article']}
            append(DATASET/'general/gold.jsonl', {'id':uid,'label':item['label'],'answer':item['label'],
                'question_type':'Đúng/Sai','relevant_articles':[ref], 'rationale':item['rationale'],
                'source_quote':item['quote'],'document':number,'source_url':url})
        print('source_reviewed', 'general', i, flush=True)
    labor, labor_path = source_articles('labor_2025')
    for i, (topic, article_ids) in enumerate(TOPICS, 1):
        path = DATASET / f'drafts/contracts_curated_{i:02}.accepted.json'
        selected = {str(a):labor[str(a)] for a in article_ids}
        payload = {'law':'Bộ luật Lao động', 'document':'45/2019/QH14','topic':topic,'as_of_date':DATE,'articles':selected}
        context, positive, negative, article = CONTRACT_PAIRS[i-1]
        accepted = [{'label':label,'context':context,'statement':statement,'article':article,
                     'quote':selected[article], 'rationale':f'Đối chiếu toàn Điều {article}; hai biến thể đổi một giới hạn hoặc nghĩa vụ trong cùng bối cảnh.'}
                    for label,statement in [('Đúng',positive),('Sai',negative)]]
        validate_items(accepted, selected, contracts=True)
        if not path.exists():
            review, tokens = complete(client,judge_model,{**payload,'items':accepted},review_prompt)
            append(DATASET/f'drafts/contracts_curated_{i:02}.jsonl',{'author':'Codex source-derived minimal pair',
                'reviewer':judge_model,'tokens':tokens,'review':review})
            assert review.get('accepted') is True and review.get('labels')==['Đúng','Sai'], (topic,review)
        else:
            assert json.loads(path.read_text(encoding='utf-8'))==accepted
        validate_items(accepted, selected, contracts=True)
        dump(path, accepted)
        sources.append({'subset':'contracts','title':topic,'document':'45/2019/QH14',
                        'url':SOURCES['labor_2025'],'sha256':digest(labor_path),'articles':selected})
        for j, item in enumerate(accepted, 1):
            uid = f'VC{i:02}{j}'
            text = f'HỢP ĐỒNG LAO ĐỘNG - TRÍCH ĐOẠN GIẢ LẬP\nNgày giao kết: 15/01/2026.\nĐiều 1. Bối cảnh\n{item["context"]}\n\nĐiều 2. Thỏa thuận\n{item["statement"]}'
            assert normalized(text) not in old_contracts
            question = 'Theo pháp luật áp dụng ngày 15/01/2026 và bối cảnh Điều 1, nội dung Điều 2 đúng hay sai? Hãy kết luận rõ Đúng hoặc Sai và nêu căn cứ. Chỉ xét nội dung Điều 2, không suy diễn phần hợp đồng chưa được cung cấp.'
            append(DATASET/'contracts/inputs.jsonl',{'id':uid,'text':text,'question':question,'as_of_date':DATE})
            append(DATASET/'contracts/gold.jsonl',{'id':uid,'label':item['label'],'topic':topic,'pair_id':f'VP{i:02}',
                'clause':item['statement'],'rationale':item['rationale'],'source_quote':item['quote'],
                'legal_refs':[{'document':'45/2019/QH14','article':item['article'],'url':SOURCES['labor_2025']}],
                'changed_from':accepted[0]['statement'],'changed_to':accepted[1]['statement']})
        print('source_reviewed', 'contracts', i, flush=True)
    reviews = [r for p in sorted((DATASET/'drafts').glob('*.jsonl')) for r in rows(p) if r.get('review', {}).get('accepted') is True]
    dump(DATASET/'SOURCE_REVIEW.json',{'sources':sources,'reviews':reviews,'human_reviewed':False,
        'generator':generator,'reviewer':judge_model,'limitations':'AI-source review only; not expert calibrated. Future-effective consolidation clauses excluded when detected.'})
    files = [DATASET/s/f for s in ('general','contracts') for f in ('inputs.jsonl','gold.jsonl')]+[DATASET/'SOURCE_REVIEW.json']
    dump(DATASET/'FROZEN.json', {'created_at':datetime.now(timezone.utc).isoformat(),
        'files':{str(p.relative_to(DATASET)):digest(p) for p in files},'before_application_changes':True,
        'purpose':'Supplementary synthetic validation, never use outputs to tune this round; not a new ALQAC benchmark.'})
    for subset in ('general','contracts'):
        dump(DATASET/subset/'FROZEN.json',{'files':{f:digest(DATASET/subset/f) for f in ('inputs.jsonl','gold.jsonl')}})
    verify_frozen()
    print('FROZEN: 24 general + 24 contract questions; no system answers generated', flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['prepare','check'])
    action=p.parse_args().action
    if action=='prepare':
        # Resume draft review safely without duplicating any neutral/gold rows.
        for subset in ('general','contracts'):
            for filename in ('inputs.jsonl','gold.jsonl'):
                target=DATASET/subset/filename
                if not (DATASET/'FROZEN.json').exists() and target.exists():
                    target.unlink()
        prepare()
    else:
        verify_frozen()
        print('Frozen validation hashes and balance verified')


if __name__=='__main__':
    main()
