"""Compare real checker latency and rejection controls using synthetic rules only.

Run inside the API container. No user accounts, contracts or checkpoints are read.
Artifacts contain metrics only; credentials, raw prompts and model responses are
not saved. The ordinary PII masking still runs.
"""

import argparse
import asyncio
import copy
import json
import time
from pathlib import Path

from langchain_core.callbacks import BaseCallbackHandler

from app.agents import qa_agent as qa
from app.agents.json_parsing import parse_json_object


class VerdictMetrics(BaseCallbackHandler):
    run_inline = True

    def __init__(self):
        self.metrics = {}
        self._provisions = {}

    def on_chat_model_start(self, serialized, messages, **kwargs):
        try:
            payload = json.loads(messages[0][-1].content.split('>', 1)[1].rsplit('<', 1)[0])
            if isinstance(payload.get('provisions'), dict):
                self._provisions[kwargs.get('run_id')] = payload['provisions']
        except (AttributeError, IndexError, TypeError, ValueError):
            pass

    def on_llm_end(self, response, **kwargs):
        message = response.generations[0][0].message
        verdict = parse_json_object(message.content) or {}
        provisions = self._provisions.pop(kwargs.get('run_id'), {})
        if 'supported' not in verdict:
            reviews = verdict.get('statement_checks')
            self.metrics.update({
                'fact_finish_reason': message.response_metadata.get('finish_reason'),
                'fact_input_tokens': (message.usage_metadata or {}).get('input_tokens'),
                'fact_output_tokens': (message.usage_metadata or {}).get('output_tokens'),
                'fact_verdict_parsed': isinstance(reviews, dict) and bool(reviews)
                and all(isinstance(review, dict) and review.get('status') in (
                    'supported', 'unsupported', 'out_of_scope', 'missing_facts') for review in reviews.values()),
            })
            return
        coverage = qa._decode_provision_checks(verdict.get('provision_checks'), provisions)
        returned = (sum(len(values) for values in coverage.values())
                    if isinstance(coverage, dict) and all(isinstance(values, list)
                                                         for values in coverage.values()) else None)
        self.metrics.update({
            'finish_reason': message.response_metadata.get('finish_reason'),
            'input_tokens': (message.usage_metadata or {}).get('input_tokens'),
            'output_tokens': (message.usage_metadata or {}).get('output_tokens'),
            'verdict_parsed': isinstance(verdict.get('supported'), bool) and isinstance(verdict.get('in_scope'), bool),
            'supported': verdict.get('supported'),
            'in_scope': verdict.get('in_scope'),
            'returned_provisions': returned,
        })


def cases():
    # These are invented rules for controlled software tests, not legal advice.
    rules = {
        'L1': [('1', 'Không áp dụng phạt tiền hoặc cắt lương thay việc xử lý kỷ luật lao động.')],
        'L2': [('1', 'Tiền lương được thanh toán mỗi tháng một lần.')],
        'L3': [('1', 'Tranh chấp phải qua hòa giải trước khi khởi kiện, trừ tranh chấp sa thải.')],
        'L4': [('1', 'Người làm đủ 12 tháng trong điều kiện bình thường nghỉ 12 ngày mỗi năm.'),
               ('2', 'Người làm đủ 12 tháng trong điều kiện nặng nhọc nghỉ 14 ngày mỗi năm.')],
    }
    state = qa._qa_input('Kiểm tra bản sửa bỏ khoản phạt tiền, giữ nguyên việc trả lương hàng tháng.', 'synthetic-latency', 'standard')
    state['_contract_context'] = '[Điều 2] Công ty trả lương hàng tháng. Nếu vi phạm nội quy, người lao động bị phạt 200.000 đồng.'
    state['_legal_context'] = '\n\n'.join(
        f'[{source}] Điều {source[1:]}. QUY TẮC GIẢ LẬP CHỈ DÙNG KIỂM THỬ\n'
        + '\n'.join(f'{number}. {text}' for number, text in parts)
        for source, parts in rules.items())
    state['_legal_provisions'] = {
        f'{source}.{number}': {'source_id': source, 'path': f'synthetic.D{source[1:]}.K{number}', 'text': text}
        for source, parts in rules.items() for number, text in parts
    }
    valid = {'answer': 'Bỏ khoản phạt tiền theo quy tắc giả lập [L1], giữ việc trả lương hàng tháng [L2].',
             'cited_legal_sources': ['L1', 'L2'], 'proposals': [
                 {'revised_text': 'Điều 2. Công ty trả lương hàng tháng. Không áp dụng phạt tiền hoặc cắt lương thay việc xử lý kỷ luật lao động.'}]}
    yield 'valid_review', state, valid, False, True
    wrong = copy.deepcopy(valid)
    wrong['answer'] = 'Công ty có quyền phạt người lao động 200.000 đồng khi vi phạm nội quy [L1].'
    wrong['cited_legal_sources'] = ['L1']
    yield 'contradicts_source', state, wrong, False, False
    wrong = {'answer': 'Không áp dụng phạt tiền khi xử lý kỷ luật lao động [L2].', 'cited_legal_sources': ['L2'], 'proposals': []}
    yield 'wrong_source_id', state, wrong, False, False
    wrong = copy.deepcopy(valid)
    wrong['proposals'][0]['revised_text'] = 'Điều 2. Công ty trả lương hàng tháng. Công ty được phạt tối đa 100.000 đồng khi vi phạm nội quy.'
    yield 'invented_proposal_amount', state, wrong, False, False
    wrong = {'answer': 'Bản sửa yêu cầu hòa giải theo quy tắc giả lập [L3].', 'cited_legal_sources': ['L3'],
             'proposals': [{'revised_text': 'Mọi tranh chấp, kể cả sa thải, phải qua hòa giải trước khi khởi kiện.'}]}
    exception_state = copy.deepcopy(state)
    exception_state['messages'] = qa._qa_input('Kiểm tra bản sửa điều khoản giải quyết tranh chấp có giữ ngoại lệ sa thải không?', 'synthetic-latency', 'standard')['messages']
    yield 'lost_exception', exception_state, wrong, False, False
    coverage_state = copy.deepcopy(state)
    coverage_state['messages'] = qa._qa_input('Theo quy tắc giả lập, người làm đủ 12 tháng được nghỉ bao nhiêu ngày mỗi năm ở từng điều kiện lao động?', 'synthetic-latency', 'standard')['messages']
    complete = {'answer': 'Người làm đủ 12 tháng: điều kiện bình thường được nghỉ 12 ngày, điều kiện nặng nhọc được nghỉ 14 ngày mỗi năm [L4].', 'cited_legal_sources': ['L4'], 'proposals': []}
    yield 'valid_coverage', coverage_state, complete, True, True
    incomplete = {**complete, 'answer': 'Người làm đủ 12 tháng trong điều kiện bình thường được nghỉ 12 ngày mỗi năm [L4].'}
    yield 'missing_relevant_group', coverage_state, incomplete, True, False
    scope_state = copy.deepcopy(state)
    scope_state['messages'] = qa._qa_input('Tiền lương được trả mỗi tháng mấy lần theo quy tắc giả lập?', 'synthetic-latency', 'standard')['messages']
    yield 'out_of_scope', scope_state, {'answer': 'Không áp dụng phạt tiền thay xử lý kỷ luật [L1].', 'cited_legal_sources': ['L1'], 'proposals': []}, True, False


async def run(output):
    output.mkdir(parents=True, exist_ok=False)
    original_get_model = qa.get_chat_model
    results = []
    try:
        for mode in ('default', 'low'):
            for name, state, result, coverage, expected in cases():
                # Same fixtures and full validation in both modes; no production setting changes.
                if mode == 'default' and name not in {'valid_review', 'lost_exception', 'valid_coverage'}:
                    continue
                metrics = VerdictMetrics()

                def get_model(*args, **kwargs):
                    if mode == 'default':
                        kwargs.pop('reasoning_effort', None)
                    return original_get_model(*args, **kwargs).with_config({'callbacks': [metrics]})

                qa.get_chat_model = get_model
                started = time.perf_counter()
                feedback = await qa._grounding_feedback(copy.deepcopy(result), copy.deepcopy(state), coverage)
                accepted = not bool(feedback)
                entry = {'mode': mode, 'case': name, 'elapsed_seconds': round(time.perf_counter() - started, 2),
                         'accepted': accepted, 'expected_accepted': expected, **metrics.metrics}
                entry['passed'] = (accepted == expected and metrics.metrics.get('verdict_parsed') is True
                                   and metrics.metrics.get('fact_verdict_parsed') is True
                                   and metrics.metrics.get('finish_reason') == 'stop'
                                   and metrics.metrics.get('fact_finish_reason') == 'stop')
                results.append(entry)
                (output / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
                print(json.dumps(entry, ensure_ascii=False), flush=True)
    finally:
        qa.get_chat_model = original_get_model
    assert len(results) == 11 and all(row['passed'] for row in results), 'Real checker controls failed; inspect metrics.'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    asyncio.run(run(parser.parse_args().output))


if __name__ == '__main__':
    main()
