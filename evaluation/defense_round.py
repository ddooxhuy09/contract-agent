"""Run frozen original/supplementary datasets through the existing production runner.

This wrapper changes dataset locations only. It does not pass reference labels to
generation, modify model settings, or select a better answer from repeated runs.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from evaluation import dual_benchmark as benchmark
from evaluation import dual_judge as judge
from evaluation.defense_validation import DATASET, verify_frozen

ORIGINAL_ALQAC = benchmark.ALQAC
ORIGINAL_CONTRACTS = benchmark.CONTRACTS


def configure(dataset):
    benchmark.ALQAC = judge.ALQAC = ORIGINAL_ALQAC
    benchmark.CONTRACTS = judge.CONTRACTS = ORIGINAL_CONTRACTS
    if dataset == 'supplementary':
        verify_frozen()
        benchmark.ALQAC = judge.ALQAC = DATASET / 'general'
        benchmark.CONTRACTS = judge.CONTRACTS = DATASET / 'contracts'
    elif dataset == 'labor':
        from evaluation.labor_qa_alqac_20261215.benchmark import DATASET as labor, check
        check()
        benchmark.ALQAC = judge.ALQAC = labor


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['lock', 'generate', 'extract', 'citations', 'judge'])
    p.add_argument('--dataset', choices=['original', 'supplementary', 'labor'], default='original')
    p.add_argument('--stage', choices=['general_qa', 'contract_qa', 'workflow'], default='general_qa')
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    if args.dataset == 'labor' and args.stage != 'general_qa':
        p.error('labor uses standalone QA questions: --stage general_qa only')
    configure(args.dataset)
    args.out.mkdir(parents=True, exist_ok=True)
    wrapper_lock = {'dataset':args.dataset, 'wrapper_sha256':benchmark.digest(Path(__file__)),
        'generator_sha256':benchmark.digest(Path(benchmark.__file__)),
        'judge_sha256':benchmark.digest(Path(judge.__file__)),
        'frozen_data_sha256':benchmark.digest(DATASET/'FROZEN.json') if args.dataset=='supplementary' else
            benchmark.digest(benchmark.ALQAC/'FROZEN.json') if args.dataset=='labor' else None}
    path = args.out/'ROUND_LOCK.json'
    if path.exists():
        assert json.loads(path.read_text(encoding='utf-8')) == wrapper_lock, 'Round code/data changed'
    else:
        benchmark.dump(path, wrapper_lock)
    if args.action=='lock':
        benchmark.guard(args.out)
    elif args.action=='generate':
        asyncio.run(benchmark.generate(args.stage, args.out))
    elif args.action=='extract':
        judge.extract(args.out, args.stage)
    elif args.action=='citations':
        judge.citations(args.out, args.stage, **_rubric_args(args.dataset))
    else:
        judge.extract(args.out, args.stage)
        judge.citations(args.out, args.stage, **_rubric_args(args.dataset))


def _rubric_args(dataset):
    if dataset == 'labor':
        return {'rubrics': {r['id']: r for r in benchmark.rows(benchmark.ALQAC/'rubrics.jsonl')}}
    return {}


if __name__=='__main__':
    main()
