"""Probe output classification on a separate synthetic clause; never alters scored answers."""
import json
import os
import sys


def main():
    assert os.environ.get('CONTRACTLENS_EVAL_ISOLATED') == '1'
    from app.agents import risk_flagger as rf
    from app.agents.qa_evidence import augment_legal_evidence
    from app.schemas.contract import Clause
    from app.core.settings import get_settings
    wage = '30.000.000' if '--negative' in sys.argv else '40.000.000'
    body = f'Lương thử việc là {wage} đồng/tháng.'
    docs = augment_legal_evidence([], 'Thử việc\n' + body,
        '2026-01-15', contract_context='Hợp đồng lao động')
    rf._retrieve_legal = lambda *a, **k: (docs, rf.format_legal_context(docs, max_chars=7000))
    real = rf.chat_completion
    def capture(*args, **kwargs):
        result = real(*args, **kwargs)
        parsed = rf.parse_json_object(result)
        print('RESPONSE', json.dumps(parsed, ensure_ascii=False), flush=True)
        return result
    rf.chat_completion = capture
    result = rf.evaluate_clause(Clause(clause_number='9', title='Thử việc', summary=body),
        provider=get_settings().llm_provider, as_of_date='2026-01-15',
        job_context='Hợp đồng lao động. Mức lương của công việc là 45.000.000 đồng/tháng.')
    print('RESULT', result)
    if '--negative' in sys.argv:
        assert result is not None and result.finding_type == 'vi_pham' and result.severity in ('critical','warning')
    else:
        assert result is None


if __name__ == '__main__':
    main()
