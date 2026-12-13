#!/bin/zsh
# Phase 2: build toolboxes on all 90 train tasks, nucleus worker decoding, task orders 0,1,2.
# Each build is sequential; when it finishes, Phase 3 evals of its frozen toolbox start (dev + test_normal).
cd "$(dirname "$0")/.."; source .venv/bin/activate
FRONTIER=anthropic/claude-sonnet-5.5
for o in 0 1 2; do
  nohup zsh scripts_final/build_then_eval.sh final_build_selfmaker_o$o "--seed $o --decode-seed $o" "" no > logs/final_chain_selfmaker_o$o.log 2>&1 &
  nohup zsh scripts_final/build_then_eval.sh final_build_frontiermaker_o$o "--seed $o --decode-seed $o" $FRONTIER yes > logs/final_chain_frontiermaker_o$o.log 2>&1 &
  nohup zsh scripts_final/build_then_eval.sh final_build_fmoutcome_o$o "--seed $o --decode-seed $o --verify outcome" $FRONTIER no > logs/final_chain_fmoutcome_o$o.log 2>&1 &
done
wait
