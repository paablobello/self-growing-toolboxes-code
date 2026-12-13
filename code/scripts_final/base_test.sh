#!/bin/zsh
# Base on test_normal, nucleus, seeds 1-3
cd "$(dirname "$0")/.."; source .venv/bin/activate
W=${EVAL_WORKERS:-6}
for s in 1 2 3; do
  nohup python run.py base --split test_normal --nucleus --decode-seed $s --workers $W --name final_test_base_s$s >> logs/final_test_base_s$s.log 2>&1 &
done
wait
