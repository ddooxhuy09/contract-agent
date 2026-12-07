from evaluation.defense_evidence_audit import coverage


def test_coverage_checks_actual_context_and_instrument_identity():
    raw={'legal_context':'[45/2019/QH14 | labor.D26.K1 | topic_anchor] Article content',
         'legal_evidence':[{'doc_number':'45/2019/QH14','path':'labor.D26.K1'},
                           {'doc_number':'45/2019/QH14','path':'labor.D105.K1'}]}
    assert coverage(raw,[{'document':'45/2019/QH14','article':'26'}])['all_references_found']
    assert not coverage(raw,[{'document':'45/2019/QH14','article':'105'}])['any_reference_found']
    assert not coverage(raw,[{'document':'41/2024/QH15','article':'26'}])['any_reference_found']


def test_coverage_accepts_multiple_reference_articles_without_padding():
    raw={'legal_context':'first law.D35.K1 second law.D97.K4',
         'legal_evidence':[{'doc_number':'45/2019/QH14','path':'law.D35.K1','evidence_paths':['law.D97.K4']}]}
    refs=[{'document':'45/2019/QH14','article':'35'},{'document':'45/2019/QH14','article':'97'}]
    result=coverage(raw,refs)
    assert result['found_count']==result['reference_count']==2


def test_coverage_reads_production_source_headers_without_internal_paths():
    raw={'legal_context':'[L1] [45/2019/QH14 | topic_anchor] Điều 26. Tiền lương thử việc\nTiền lương do hai bên thỏa thuận nhưng không thấp hơn tỷ lệ luật quy định.',
         'legal_evidence':[]}
    assert coverage(raw,[{'document':'45/2019/QH14','article':'26'}])['all_references_found']
    assert not coverage(raw,[{'document':'41/2024/QH15','article':'26'}])['any_reference_found']


def test_refusal_with_null_context_is_counted_as_missing_evidence():
    result=coverage({'legal_context':None,'legal_evidence':None},[{'document':'45/2019/QH14','article':'26'}])
    assert result['reference_coverage']==0
