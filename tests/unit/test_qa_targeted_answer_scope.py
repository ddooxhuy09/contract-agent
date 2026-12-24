from types import SimpleNamespace

from app.agents import qa_agent as qa
from app.vectorstore import retriever


def test_closed_wage_claim_does_not_inject_employee_handover_advice():
    note = qa._focused_answer_note('Công ty được giữ lương sau khi chấm dứt hợp đồng đến khi xong bàn giao. Nhận định này đúng hay sai?')
    assert 'phối hợp bàn giao' not in note
    assert 'đúng mệnh đề' in note
    situation = qa._focused_answer_note('Tôi nghỉ việc sau khi báo trước, công ty đòi bàn giao sau ngày nghỉ. Tôi có thể yêu cầu gì?')
    assert 'phối hợp bàn giao' in situation


def test_civil_agreement_with_intervening_facts_keeps_verified_counting_provisions(monkeypatch):
    row = ('civil', '91/2015/QH13', 'Bộ luật Dân sự', 'Bộ luật', 1, None, '2017-01-01', None, '2015-11-24', None)
    requests = []
    monkeypatch.setattr(retriever, 'get_legal_docs', lambda: SimpleNamespace(find_rows_by_title=lambda *a: [row]))
    monkeypatch.setattr(retriever, 'get_legal_search', lambda: SimpleNamespace(search=lambda *a, **k: []))

    def chunks(doc_id, pattern, limit, **kwargs):
        requests.append((doc_id, pattern, kwargs))
        return [('Quy tắc tính thời hạn đầy đủ.', 'civil' + pattern.replace('\\', ''))]

    monkeypatch.setattr(retriever, 'get_legal_chunks', lambda: SimpleNamespace(find_article_chunks=chunks))
    result = retriever.retrieve_general_legal('Thỏa thuận giữa hai bên bắt đầu đầu tháng và có thời hạn một ngày?', ['Bộ luật Dân sự'], '2026-01-15')
    assert {doc.metadata['article'] for doc in result} == {145, 147, 148}
    assert all(doc.metadata['role'] == 'time_calculation' for doc in result)
    assert all(request[2].get('as_of_date') for request in requests)


def test_length_note_shortens_lookups_but_not_scenarios_or_requested_detail():
    lookup = 'Khi tài sản chung không thể chia được bằng hiện vật thì sẽ chia theo tiêu chí gì?'
    assert 'MỘT cụm' in qa._answer_length_note(lookup)
    scenario = 'Tôi hưởng lương tháng, công ty muốn trả gộp ba tháng. Tôi cần yêu cầu sửa việc gì?'
    assert 'Mỗi ý được hỏi' in qa._answer_length_note(scenario)
    assert 'đủ từng ý' in qa._answer_length_note('Hãy giải thích chi tiết tiêu chí chia tài sản là gì?')
    assert 'Kết luận: Sai' in qa._answer_length_note('Nhà trường có quyền gì cũng được, đúng hay sai?')
    assert 'MỘT cụm' in qa._answer_length_note('Bộ trưởng quy định chi tiết về nội dung gì?')
    choice = 'Quyền nào đúng?\nA. Một\nB. Hai\nC. Ba\nD. Bốn'
    assert 'chữ cái' in qa._answer_length_note(choice)


def test_civil_time_rules_do_not_leak_into_labour_deadlines(monkeypatch):
    monkeypatch.setattr(retriever, 'get_legal_docs', lambda: SimpleNamespace(find_rows_by_title=lambda *a: [('civil', '91/2015/QH13', 'Bộ luật Dân sự', 'Bộ luật', 1, None, '2017-01-01', None, '2015-11-24', None)]))
    monkeypatch.setattr(retriever, 'get_legal_search', lambda: SimpleNamespace(search=lambda *a, **k: []))
    monkeypatch.setattr(retriever, 'get_legal_chunks', lambda: SimpleNamespace(find_article_chunks=lambda doc, *a, **k: [('Nguồn', doc + '.D147')]))
    question = 'Thỏa thuận chấm dứt hợp đồng lao động có thời hạn nộp hồ sơ bao lâu?'
    assert retriever.retrieve_general_legal(question, ['Bộ luật Dân sự'], '2026-01-15') == []


def test_generator_and_checker_share_handover_and_working_time_checks():
    handover = '\n'.join(qa._question_checks('Tôi nghỉ việc, công ty đòi bàn giao thêm sau ngày nghỉ. Tôi yêu cầu gì?'))
    assert 'không được đơn phương kéo dài' in handover
    hours = '\n'.join(qa._question_checks('Lịch ghi 8 giờ/ngày, 26 công/tháng. Cần kiểm tra thêm gì?'))
    assert 'giờ làm thêm tách riêng' in hours
    assert 'giờ làm thêm tách riêng' not in '\n'.join(qa._question_checks('Làm 8 giờ/ngày đúng hay sai?'))
