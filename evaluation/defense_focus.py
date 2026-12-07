"""Cost-aware, immutable ID selection over existing frozen datasets.

No questions/gold are rewritten. Focused outputs never get merged into the final
one-pass evaluation. Full citation judging is optional; free-text-only preserves
the original semantic correctness rubric for ALQAC's nine free-text questions.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from evaluation import dual_benchmark as benchmark
from evaluation import dual_judge as judge
from evaluation.defense_round import configure


def select_input_rows(path, original, source, ids):
    records=original(path)
    return [r for r in records if r['id'] in ids] if Path(path)==source and ids else records


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['generate','extract','free-text-judge','lock'])
    p.add_argument('--dataset',choices=['original','supplementary'],default='original')
    p.add_argument('--stage',choices=['general_qa','contract_qa','workflow'],default='general_qa')
    p.add_argument('--ids',nargs='+')
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    configure(args.dataset)
    source=(benchmark.ALQAC if args.stage=='general_qa' else benchmark.CONTRACTS)/'inputs.jsonl'
    all_ids={r['id'] for r in benchmark.rows(source)}
    ids=set(args.ids or [])
    assert not args.ids or len(ids)==len(args.ids),'Duplicate selection IDs'
    assert ids<=all_ids,'Unknown selection ID'
    args.out.mkdir(parents=True,exist_ok=True)
    lock={'dataset':args.dataset,'code_sha256':benchmark.digest(Path(__file__)),
        'runner_sha256':benchmark.digest(Path(benchmark.__file__)),
        'judge_sha256':benchmark.digest(Path(judge.__file__)),
        'selection':{args.stage:sorted(ids)},'source_sha256':benchmark.digest(source)}
    target=args.out/(args.stage+'_SELECTION.json')
    if target.exists():
        assert json.loads(target.read_text(encoding='utf-8'))==lock,'Selection/code changed: use a new run'
    else:
        benchmark.dump(target,lock)
    if args.action in ('generate','lock'):
        original=benchmark.rows
        benchmark.rows=lambda path:select_input_rows(path,original,source,ids)
        if args.action=='lock':benchmark.guard(args.out)
        else:
            from app.agents import qa_agent
            planner=qa_agent._general_legal_query
            def traced_planner(question,provider):
                plan=planner(question,provider)
                benchmark.append(args.out/'query_plans.jsonl',{'question':question,'plan':plan})
                return plan
            qa_agent._general_legal_query=traced_planner
            asyncio.run(benchmark.generate(args.stage,args.out))
    elif args.action=='extract':
        judge.extract(args.out,args.stage)
    else:
        assert args.stage=='general_qa' and args.dataset=='original'
        kinds={r['id']:r['question_type'] for r in judge.rows(benchmark.ALQAC/'inputs.jsonl')}
        original=judge.rows
        raw_path=args.out/'general_qa.jsonl'
        judge.rows=lambda path:[r for r in original(path) if kinds[r['id']]=='Tự luận'] if Path(path)==raw_path else original(path)
        judge.citations(args.out,args.stage)


if __name__=='__main__':
    main()
