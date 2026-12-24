import asyncio
import json

import pytest

from app.agents import qa_agent as qa

_facts = qa._fact_scope_feedback
_checker = qa._grounding_feedback


@pytest.mark.parametrize('failure', [None, 'missing', 'invented', 'missing_basis', 'bad_status',
                                     'unsupported', 'out_of_scope', 'missing_facts', 'issues', 'invalid_json'])
def test_fact_scope_requires_every_sentence_and_fail_closed(monkeypatch, failure):
    state = qa._qa_input('Đánh giá tình huống hiện tại.', 'facts', 'selected')
    state['_contract_context'] = 'Thời hạn của hợp đồng hiện tại là 18 tháng.'
    verdict = {'statement_checks': {
        'A1': {'status': 'supported', 'basis': 'Đúng thời hạn văn bản hiện tại.'},
        'A2': {'status': 'supported', 'basis': 'Giới hạn đúng điều chưa biết.'}}, 'issues': []}
    if failure == 'missing':
        del verdict['statement_checks']['A2']
    elif failure == 'invented':
        verdict['statement_checks']['A3'] = dict(verdict['statement_checks']['A1'])
    elif failure == 'missing_basis':
        del verdict['statement_checks']['A1']['basis']
    elif failure == 'bad_status':
        verdict['statement_checks']['A1']['status'] = True
    elif failure in ('unsupported', 'out_of_scope', 'missing_facts'):
        verdict['statement_checks']['A2']['status'] = failure
    elif failure == 'issues':
        verdict['issues'] = ['Có suy luận thiếu dữ kiện.']

    async def check(model, messages):
        payload = json.loads(messages[-1].content.split('>', 1)[1].rsplit('<', 1)[0])
        assert payload['contract'] == state['_contract_context']
        assert set(payload['statements']) == {'A1', 'A2'}
        assert 'legal_sources' not in payload
        return '{' if failure == 'invalid_json' else json.dumps(verdict)

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: object())
    monkeypatch.setattr(qa, 'ainvoke_masked', check)
    feedback = asyncio.run(_facts({'answer': 'Hợp đồng hiện tại kéo dài 18 tháng. Chưa biết lịch sử trước đó.'}, state))
    assert bool(feedback) is (failure is not None)


def test_independent_checks_run_in_parallel_and_both_must_finish(monkeypatch):
    async def run():
        started, finished = set(), set()
        both_started = asyncio.Event()

        async def check(name, feedback):
            started.add(name)
            if len(started) == 2:
                both_started.set()
            await asyncio.wait_for(both_started.wait(), 1)
            finished.add(name)
            return feedback

        async def facts(*args):
            return await check('facts', 'checker_fact_scope_unsupported: Dữ kiện thiếu.')

        async def legal(*args):
            return await check('legal', '')

        monkeypatch.setattr(qa, '_fact_scope_feedback', facts)
        monkeypatch.setattr(qa, '_legal_grounding_feedback', legal)
        feedback = await _checker({'answer': 'Một nhận định.'}, {})
        assert feedback.startswith('checker_fact_scope_unsupported:')
        assert finished == {'facts', 'legal'}

    asyncio.run(run())


def test_cancellation_drains_both_independent_checkers(monkeypatch):
    async def run():
        started, cancelled = set(), set()
        both = asyncio.Event()

        async def wait(name):
            started.add(name)
            if len(started) == 2:
                both.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.add(name)

        async def facts(*args):
            return await wait('facts')

        async def legal(*args):
            return await wait('legal')

        monkeypatch.setattr(qa, '_fact_scope_feedback', facts)
        monkeypatch.setattr(qa, '_legal_grounding_feedback', legal)
        task = asyncio.create_task(_checker({'answer': 'Nhận định.'}, {}))
        await asyncio.wait_for(both.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert cancelled == {'facts', 'legal'}

    asyncio.run(run())


@pytest.mark.parametrize('fact_error, legal_error, first', [
    ('checker_schema_invalid: facts format', 'checker_statement_unsupported: legal content', 'checker_statement_unsupported'),
    ('checker_fact_scope_unsupported: facts content', 'checker_schema_invalid: legal format', 'checker_fact_scope_unsupported'),
    ('checker_fact_scope_unsupported: facts content', 'checker_relevant_provision_uncovered: legal condition', 'checker_fact_scope_unsupported'),
])
def test_fan_in_passes_both_feedbacks_and_semantic_failure_prevents_draft_reuse(
    monkeypatch, fact_error, legal_error, first,
):
    async def facts(*args):
        return fact_error

    async def legal(*args):
        return legal_error

    monkeypatch.setattr(qa, '_fact_scope_feedback', facts)
    monkeypatch.setattr(qa, '_legal_grounding_feedback', legal)
    result = asyncio.run(_checker({}, {}))
    assert result.startswith(first + ':')
    assert fact_error in result and legal_error in result
    assert result.partition(':')[0] not in qa._CHECKER_PROTOCOL_FAILURES
