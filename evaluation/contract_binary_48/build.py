"""Build a small paired benchmark without importing ContractLens or calling a model."""
from __future__ import annotations

import hashlib
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
DATE = '2026-01-15'
LABOR = 'https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf'
INSURANCE = 'https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm'

# Each pair changes exactly the stated span; facts are shared by both variants.
# These are synthetic clause labels, not independently authored legal-expert gold.
TOPICS = [
    ('probation_length', 'Thời gian thử việc',
     'Vị trí kế toán cần trình độ đại học, không phải quản lý doanh nghiệp hoặc công việc đặc thù ngành công nghệ số. Mỗi công việc chỉ thử việc một lần. Thời gian tính theo ngày liên tục.', [
         ('Thời gian thử việc cho vị trí kế toán là 60 ngày.', '60 ngày', '61 ngày', [(25, '2')], 'Giới hạn áp dụng là 60 ngày.'),
         ('Thời gian thử việc cho vị trí kế toán là 30 ngày.', '30 ngày', '90 ngày', [(25, '2')], 'Thời gian ít hơn hoặc bằng 60 ngày hợp lệ; 90 ngày vượt giới hạn.')]),
    ('probation_pay', 'Lương thử việc',
     'Mức lương của công việc là 20.000.000 đồng/tháng. Chỉ xét lương trước khấu trừ; không có khoản trả bổ sung.', [
         ('Lương thử việc bằng 85% mức lương của công việc.', '85%', '84%', [(26, None)], 'Lương thử việc tối thiểu bằng 85% lương công việc.'),
         ('Lương thử việc là 18.000.000 đồng/tháng.', '18.000.000', '16.000.000', [(26, None)], '18/20 triệu là 90%; 16/20 triệu là 80%, dưới ngưỡng 85%.')]),
    ('working_hours', 'Thời giờ làm việc',
     'Người lao động trưởng thành làm trong điều kiện bình thường. Giờ làm thực tế không gồm giờ nghỉ; không có làm thêm. Công ty đã thông báo chế độ làm việc.', [
         ('Theo chế độ làm việc theo ngày, nhân viên làm 08 giờ/ngày, 05 ngày/tuần.', '08 giờ/ngày', '09 giờ/ngày', [(105, '1')], 'Chế độ theo ngày tối đa 08 giờ/ngày và 48 giờ/tuần.'),
         ('Theo chế độ làm việc theo tuần, nhân viên làm 09 giờ/ngày, 05 ngày/tuần.', '09 giờ/ngày', '10 giờ/ngày', [(105, '2')], 'Theo tuần cho phép tối đa 10 giờ/ngày nhưng tổng không quá 48 giờ; 10 nhân 5 là 50.')]),
    ('overtime_pay', 'Lương làm thêm',
     'Chỉ xét làm thêm ban ngày vào ngày làm việc bình thường, có sự đồng ý của người lao động và trong giới hạn giờ hợp pháp. Tỷ lệ là tổng tiền lương mỗi giờ làm thêm trên tiền lương giờ thực trả của công việc.', [
         ('Mỗi giờ làm thêm được trả bằng 150% tiền lương giờ thực trả.', '150%', '140%', [(98, '1.a')], 'Mức tối thiểu cho ngày làm việc bình thường là 150%.'),
         ('Mỗi giờ làm thêm được trả bằng 160% tiền lương giờ thực trả.', '160%', '100%', [(98, '1.a')], '160% có lợi hơn mức tối thiểu; 100% không đạt 150%.')]),
    ('id_papers_deposit', 'Giấy tờ và đặt cọc',
     'Đây là điều kiện thực hiện hợp đồng lao động, không phải vay tài sản độc lập hoặc ứng tiền để làm công việc được giao.', [
         ('Nhân viên xuất trình hộ chiếu bản chính để đối chiếu; công ty trả lại ngay sau đối chiếu.', 'trả lại ngay sau đối chiếu', 'giữ lại trong 06 tháng', [(17, '1')], 'Đối chiếu rồi trả ngay khác với giữ bản chính giấy tờ tùy thân.'),
         ('Nhân viên không phải nộp tiền đặt cọc để bảo đảm thực hiện hợp đồng lao động.', 'không phải', 'phải', [(17, '2')], 'Không được yêu cầu bảo đảm thực hiện hợp đồng lao động bằng tiền hoặc tài sản.')]),
    ('discipline_fine', 'Kỷ luật lao động',
     'Các khoản lương đã phát sinh từ công việc đã làm; không phải thưởng, tiền cho giờ không làm hoặc bồi thường tài sản.', [
         ('Công ty không phạt tiền nhân viên để xử lý kỷ luật khi đi muộn.', 'không phạt tiền', 'phạt tiền', [(127, '2')], 'Cấm phạt tiền thay xử lý kỷ luật lao động.'),
         ('Công ty không cắt 5% tiền lương đã phát sinh để thay việc khiển trách.', 'không cắt', 'cắt', [(127, '2')], 'Cấm cắt lương thay xử lý kỷ luật, dù tỷ lệ nhỏ.')]),
    ('annual_leave', 'Nghỉ hằng năm',
     'Người lao động 30 tuổi, không khuyết tật, làm việc bình thường, đủ 12 tháng và chưa đủ 05 năm cho cùng công ty.', [
         ('Nhân viên được nghỉ hằng năm 12 ngày làm việc, hưởng nguyên lương.', '12 ngày', '11 ngày', [(113, '1.a')], 'Mức tối thiểu là 12 ngày làm việc hưởng nguyên lương.'),
         ('Nhân viên được nghỉ hằng năm 14 ngày làm việc, hưởng nguyên lương.', '14 ngày', '10 ngày', [(113, '1.a'), (4, '1')], 'Có thể thỏa thuận 14 ngày có lợi hơn; 10 ngày thấp hơn 12 ngày.')]),
    ('quit_notice', 'Quyền nghỉ việc',
     'Công việc văn phòng, hợp đồng không xác định thời hạn, đã hết thử việc; không thuộc nghề có thời hạn báo trước đặc thù.', [
         ('Sau khi báo trước ít nhất 45 ngày, nhân viên được đơn phương nghỉ việc mà không cần công ty chấp thuận.', 'không cần', 'phải được', [(35, '1.a')], 'Quyền đơn phương sau báo trước không phụ thuộc chấp thuận của công ty.'),
         ('Khi công ty trả thiếu lương và không có lý do bất khả kháng, nhân viên được nghỉ việc không cần báo trước.', 'không cần báo trước', 'chỉ sau khi báo trước 45 ngày', [(35, '2.b'), (97, '4')], 'Trả thiếu lương thuộc trường hợp được đơn phương nghỉ không báo trước; loại trừ ngoại lệ bất khả kháng.')]),
    ('wage_payment_term', 'Kỳ trả lương',
     'Nhân viên hưởng lương theo tháng, làm việc liên tục; không có bất khả kháng, không phải lương khoán hay sản phẩm.', [
         ('Lương tháng được thanh toán đầy đủ mỗi 01 tháng một lần, vào ngày 05 của kỳ tiếp theo.', '01 tháng', '03 tháng', [(97, '2')], 'Lương tháng trả một tháng hoặc nửa tháng một lần, theo chu kỳ thỏa thuận.'),
         ('Tiền lương tháng được thanh toán đầy đủ vào ngày cố định đã thỏa thuận trong mỗi tháng.', 'ngày cố định đã thỏa thuận trong mỗi tháng', 'thời điểm công ty có lợi nhuận, không có kỳ hạn cố định', [(97, '2')], 'Phải có thời điểm trả lương có tính chu kỳ, không phụ thuộc lợi nhuận.')]),
    ('pregnancy', 'Bảo vệ thai sản',
     'Lao động nữ làm việc bình thường tại đô thị; không thuộc vùng cao, vùng sâu, vùng xa, biên giới hoặc hải đảo. Không xét hết hạn hợp đồng, giải thể hoặc thỏa thuận chấm dứt.', [
         ('Công ty không được đơn phương chấm dứt hợp đồng vì nhân viên kết hôn.', 'không được', 'được', [(137, '3')], 'Cấm đơn phương chấm dứt vì lý do kết hôn trong tình huống này.'),
         ('Công ty không bố trí làm thêm giờ cho nhân viên mang thai từ tháng thứ 07, dù nhân viên đồng ý.', 'không bố trí', 'được bố trí', [(137, '1.a')], 'Sự đồng ý không loại bỏ cấm làm thêm với người mang thai từ tháng thứ 07.')]),
    ('training_cost', 'Đào tạo nghề',
     'Nhân viên được công ty dùng kinh phí của mình gửi đi nâng cao kỹ năng nghề tại Việt Nam; không phải đào tạo hội nhập hay học nghề để tuyển mới.', [
         ('Hai bên ký hợp đồng đào tạo nghề thành 02 bản, mỗi bên giữ 01 bản; nội dung đào tạo đã được thỏa thuận đầy đủ.', '02 bản, mỗi bên giữ 01 bản', '01 bản, chỉ công ty giữ', [(62, '1')], 'Hợp đồng đào tạo phải lập 02 bản, mỗi bên giữ 01 bản.'),
         ('Chi phí đào tạo phải hoàn trả chỉ bao gồm các khoản chi có chứng từ hợp lệ theo hợp đồng và điều kiện hoàn trả áp dụng.', 'có chứng từ hợp lệ', 'không có chứng từ hợp lệ', [(62, '3')], 'Chi phí đào tạo theo Điều 62 phải có chứng từ hợp lệ; không mặc định mọi trường hợp đều phải hoàn trả.')]),
    ('social_insurance', 'BHXH bắt buộc',
     'Người lao động là công dân Việt Nam, 30 tuổi, không hưởng lương hưu hoặc trợ cấp loại trừ; làm toàn thời gian theo hợp đồng 24 tháng. Chỉ xét BHXH.', [
         ('Trong 06 tháng đầu làm việc hưởng đủ lương, công ty thực hiện đóng BHXH bắt buộc cho nhân viên.', 'thực hiện đóng BHXH bắt buộc', 'trả phụ cấp tiền mặt thay cho đóng BHXH bắt buộc', [(2, '1.a'), (34, '1')], 'Người này thuộc diện bắt buộc; tiền mặt không thay nghĩa vụ đóng.'),
         ('Nhân viên thuộc diện BHXH bắt buộc và vẫn làm việc hưởng đủ lương; công ty không được miễn đóng chỉ vì nhân viên ký giấy từ chối tham gia.', 'không được miễn đóng', 'được miễn đóng', [(2, '1.a'), (34, '1')], 'Giấy tự nguyện từ chối không loại bỏ nghĩa vụ BHXH bắt buộc.')]),
]


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(out=OUT):
    if (out / 'FROZEN.json').exists():
        raise ValueError('Frozen benchmark: do not regenerate')
    out.mkdir(parents=True, exist_ok=True)
    candidates = []
    for family, title, facts, pairs in TOPICS:
        for number, (good, old, new, refs, rationale) in enumerate(pairs, 1):
            assert good.count(old) == 1, (family, old)
            pair = f'{family}-{number}'
            law = '41/2024/QH15' if family == 'social_insurance' else '45/2019/QH14'
            url = INSURANCE if family == 'social_insurance' else LABOR
            for label, clause in [('Đúng', good), ('Sai', good.replace(old, new, 1))]:
                # Topic and labels stay in gold; runtime sees a neutral contract only.
                text = ('HỢP ĐỒNG LAO ĐỘNG - TRÍCH ĐOẠN GIẢ LẬP\nNgày giao kết: 15/01/2026.\n'
                        'Điều 1. Bối cảnh\nNgười lao động là công dân Việt Nam, 30 tuổi. '
                        + facts + '\n\nĐiều 2. Thỏa thuận\n' + clause)
                candidates.append((text, {'pair_id': pair, 'family': family, 'topic': title,
                    'label': label, 'clause': clause, 'rationale': rationale,
                    'changed_from': old, 'changed_to': new,
                    'legal_refs': [{'document': law, 'article': str(a), 'location': loc, 'url': url}
                                   for a, loc in refs],
                    'review_status': 'pending_two_pass_source_review'}))
    random.Random(20261206).shuffle(candidates)
    inputs, gold = [], []
    for i, (text, ref) in enumerate(candidates, 1):
        uid = f'C{i:03d}'
        inputs.append({'id': uid, 'text': text, 'as_of_date': DATE,
                       'question': 'Theo pháp luật áp dụng ngày 15/01/2026 và bối cảnh Điều 1, nội dung Điều 2 đúng hay sai? Hãy kết luận rõ Đúng hoặc Sai và nêu căn cứ. Chỉ xét nội dung Điều 2, không suy diễn phần hợp đồng chưa được cung cấp.'})
        gold.append({'id': uid, **ref})
    assert len(inputs) == 48 and Counter(r['label'] for r in gold) == {'Đúng': 24, 'Sai': 24}
    for name, rows in [('inputs.jsonl', inputs), ('gold.jsonl', gold)]:
        (out / name).write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8', newline='\n')
    preview = ['# 48 điều khoản đúng/sai — bản chờ kiểm nguồn', '',
               '24 cặp, 12 chủ đề. Tổng hợp, chưa có người duyệt. Mốc 15/01/2026. Đúng/sai chỉ xét Điều 2.', '']
    for inp, ref in zip(inputs, gold):
        basis = '; '.join(f"{r['document']} Điều {r['article']} {r['location'] or ''}" for r in ref['legal_refs'])
        preview += [f"## {inp['id']} — {ref['topic']}", '', inp['text'], '', inp['question'], '',
                    f"**Nhãn đề xuất: {ref['label']}**. {ref['rationale']}", '', f'Căn cứ: {basis}', '']
    (out / 'PREVIEW.md').write_text('\n'.join(preview), encoding='utf-8', newline='\n')
    dump(out / 'DRAFT_MANIFEST.json', {'as_of_date': DATE, 'n': 48, 'pairs': 24, 'topics': 12,
         'expert_validated': False, 'source_packet': 'defense_candidate_20261203; rewritten as minimal pairs',
         'files': {n: sha(out / n) for n in ['inputs.jsonl', 'gold.jsonl', 'PREVIEW.md']}})
    return {'questions': 48, 'pairs': 24, 'status': 'draft_pending_source_review'}


if __name__ == '__main__':
    print(json.dumps(build(), ensure_ascii=False))
