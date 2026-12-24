import copy
import json

import pytest
from langchain_core.documents import Document

from app.agents import risk_flagger as rf
from app.vectorstore.retriever import format_legal_context


def test_grouped_sources_preserve_all_paths_text_and_metadata_without_mutating_documents():
    shared = {'doc_id': 'law', 'doc_number': 'LAW-A', 'role': 'topic_anchor', 'eff_flag': 'Hiệu lực theo ngày',
              'doc_type': 'Luật', 'issue_date': '2025-01-01', 'note': 'Giới hạn áp dụng',
              'provision_relations': [{'ref_type': 'sua_doi', 'source_path': 'law.D1', 'target_path': 'new.D1'}]}
    docs = [Document(page_content='Lời dẫn chung và ngoại lệ riêng ' + str(i),
                     metadata={**shared, 'path': f'law.D1.K{i}'}) for i in range(1, 4)]
    docs.append(Document(page_content=docs[0].page_content, metadata={**shared, 'path': 'law.D1.K1.Pa'}))
    original = copy.deepcopy(docs)
    grouped = rf._group_source_context(docs)
    text = format_legal_context(grouped, max_chars=None)
    assert len(grouped) == 1 and docs == original
    for doc in docs:
        assert doc.metadata['path'] in text and doc.page_content in text
    assert text.count(docs[0].page_content) == 1
    assert text.count('Hiệu lực theo ngày') == 1
    assert 'Giới hạn áp dụng' in text and 'new.D1' in text and 'sua_doi' in text
    assert len(text) < len(format_legal_context(docs, max_chars=None))


@pytest.mark.parametrize('different', [
    {'doc_number': 'LAW-B'}, {'role': 'superseding'}, {'eff_flag': 'Chưa có hiệu lực'},
    {'doc_type': 'Nghị định'}, {'issue_date': '2026-01-01'}, {'note': 'Ngoại lệ khác'},
    {'provision_relations': [{'ref_type': 'bai_bo', 'source_path': 'old.D1', 'target_path': 'law.D1'}]},
    {'evidence_paths': ['law.D1.K2']}, {'path': ''}, {'role': None},
])
def test_source_headers_with_different_provenance_are_kept_separate(different):
    metadata = {'doc_id': 'law', 'doc_number': 'LAW-A', 'role': 'seed', 'eff_flag': 'Còn hiệu lực'}
    docs = [Document(page_content='Cùng câu chữ nhưng nguồn cần kiểm riêng.', metadata={**metadata, 'path': 'law.D1.K1'}),
            Document(page_content='Cùng câu chữ nhưng nguồn cần kiểm riêng.', metadata={**metadata, 'path': 'law.D1.K2', **different})]
    assert rf._group_source_context(docs) == docs


def test_unbounded_judge_context_keeps_the_last_source_after_long_relations():
    docs = [Document(page_content='Nguyên văn cuối cùng, ngoại lệ vẫn còn.', metadata={
        'role': 'seed', 'path': 'law.D1.K1', 'provision_relations': [
            {'ref_type': 'sua_doi', 'source_path': 'source-' + str(i), 'target_path': 'target-' + str(i)}
            for i in range(150)]})]
    assert format_legal_context(docs, max_chars=None).endswith(docs[0].page_content)


@pytest.mark.parametrize('valid_quote', [True, False])
def test_findings_only_draft_is_rebuilt_and_still_requires_verified_original_quote(monkeypatch, valid_quote):
    body = 'Công ty giữ lương cho đến khi người lao động bàn giao xong.'
    law = 'Người sử dụng lao động phải trả lương trực tiếp, đầy đủ, đúng hạn cho người lao động.'
    finding = {'title': 'Giữ lương', 'reason': 'Giữ lương đến bàn giao trái yêu cầu trả đúng hạn.',
               'severity': 'critical', 'contract_quote': body if valid_quote else 'Câu không tồn tại trong hợp đồng.',
               'legal_citations': [{'title': 'Điều 94 Bộ luật Lao động', 'quote': law, 'evidence_path': 'law.D94.K1'}],
               'evidence_paths': ['law.D94.K1']}
    draft = {'severity': 'critical', 'loai': 'vi_pham', 'findings': [finding],
             'actions': ['Bỏ điều kiện giữ lương.'], 'impact': ['Rủi ro tranh chấp thanh toán.'],
             'revised_clause': None}
    prompts = []

    def chat(prompt, **kwargs):
        prompts.append(prompt)
        return json.dumps(draft, ensure_ascii=False)

    monkeypatch.setattr(rf, 'chat_completion', chat)
    docs = [Document(page_content='Điều 94. Nguyên tắc trả lương\n1. ' + law,
                     metadata={'path': 'law.D94.K1', 'doc_number': '45/2019/QH14', 'status_flag': 1})]
    if not valid_quote:
        with pytest.raises(rf.JudgeUnparsable):
            rf._judge('Khung output đầy đủ và nguồn.', 'configured', '2', verify_rule=True,
                      contract_text=body, clause_text=body, legal_docs=docs)
        return
    result = rf._judge('Khung output đầy đủ và nguồn.', 'configured', '2', verify_rule=True,
                       contract_text=body, clause_text=body, legal_docs=docs)
    assert len(prompts) == 2 and result['_semantic_review'] is True
    assert result['issue'] == finding['reason'] and result['title'] == finding['title']
    assert result['reasons'] == [finding['reason']] and result['legal_citations'] == finding['legal_citations']
    encoded = prompts[1].split('draft_to_verify:\n', 1)[1].split('>', 1)[1].rsplit('<', 1)[0]
    review = json.loads(encoded)
    assert review['findings'] == [{'draft_index': 0, **finding}]
    assert review['actions'] == draft['actions'] and review['impact'] == draft['impact']
    assert not {'issue', 'title', 'reasons', 'legal_citations', 'evidence_paths', 'contract_quote'} & set(review)


@pytest.mark.parametrize('valid_second_quote', [True, False])
def test_repair_uses_the_same_summary_instruction_and_verifies_findings(monkeypatch, valid_second_quote):
    body = 'Công ty giữ lương cho đến khi người lao động bàn giao xong.'
    law = 'Người sử dụng lao động phải trả lương trực tiếp, đầy đủ, đúng hạn cho người lao động.'
    finding = {'title': 'Giữ lương', 'reason': 'Giữ lương đến bàn giao trái yêu cầu trả đúng hạn.',
               'severity': 'critical', 'contract_quote': body,
               'legal_citations': [{'title': 'Điều 94 Bộ luật Lao động', 'quote': law, 'evidence_path': 'law.D94.K1'}],
               'evidence_paths': ['law.D94.K1']}
    verdict = {'severity': 'critical', 'loai': 'vi_pham', 'findings': [finding],
               'actions': ['Bỏ điều kiện giữ lương.'], 'impact': [], 'revised_clause': None}
    prompts = []

    def chat(prompt, **kwargs):
        prompts.append(prompt)
        reply = copy.deepcopy(verdict)
        if len(prompts) == 1 or not valid_second_quote:
            reply['findings'][0]['legal_citations'][0]['quote'] = 'Nguyên văn luật do model tự tạo không có trong nguồn.'
        return json.dumps(reply, ensure_ascii=False)

    monkeypatch.setattr(rf, 'chat_completion', chat)
    docs = [Document(page_content='Điều 94. Nguyên tắc trả lương\n1. ' + law,
                     metadata={'path': 'law.D94.K1', 'doc_number': '45/2019/QH14', 'status_flag': 1})]
    arguments = dict(verify_rule=True, contract_text=body, clause_text=body,
                     source_context=law, legal_text=law, legal_docs=docs)
    if valid_second_quote:
        result = rf._judge('Khung output đầy đủ và nguồn.', 'configured', '2', **arguments)
        assert result['_compact_retry'] is True
        assert result['issue'] == finding['reason']
        assert result['reasons'] == [finding['reason']]
        assert result['legal_citations'] == finding['legal_citations']
    else:
        with pytest.raises(rf.JudgeUnparsable):
            rf._judge('Khung output đầy đủ và nguồn.', 'configured', '2', **arguments)
    assert len(prompts) == 2
    for prompt in prompts:
        assert prompt.count('## Tránh chép lặp dữ liệu tổng hợp') == 1
        assert 'trong TỪNG finding' in prompt and 'CẤP NGOÀI do backend dựng lại' in prompt
    assert '## Lỗi cụ thể phải xử lý trước khi xuất JSON' in prompts[1]
    assert law in prompts[1] and 'law.D94.K1' in prompts[1]
