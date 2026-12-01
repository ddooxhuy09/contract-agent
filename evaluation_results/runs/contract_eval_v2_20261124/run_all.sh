#!/bin/sh
# contract_eval_v2: đo v1.2 (app tại bd77931) một lần trên bộ mới đã đóng băng.
set -e
export DATABASE_URL=postgresql://contractlens:contractlens@127.0.0.1:5434/contractlens PYTHONUTF8=1 CONTRACT_EVAL_DATA=evaluation/contract_eval_v2
RD=evaluation_results/runs/contract_eval_v2_20261124
python -m evaluation.contract_eval_v1.run index --run-dir $RD > $RD/index.log 2>&1
LEGAL_RETRIEVAL_MODE=vector python -m evaluation.contract_eval_v1.run retrieval --run-dir $RD --label vector > $RD/retrieval_vector.log 2>&1
python -m evaluation.contract_eval_v1.run generation --run-dir $RD --system-version v1.2 > $RD/generation.log 2>&1
python -m evaluation.contract_eval_v1.run judge --run-dir $RD > $RD/judge.log 2>&1
echo ALL_DONE
