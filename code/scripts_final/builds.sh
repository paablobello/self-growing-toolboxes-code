#!/bin/zsh
# Phase 2 builds (resumable): 90 train tasks, nucleus worker decoding, task orders 0,1,2.
# Each stream is restarted (after 2 min) if the process dies before finishing 90 tasks (e.g. API outage).
cd "$(dirname "$0")/.."; source .venv/bin/activate
F=anthropic/claude-sonnet-5.5
stream() {  # name maker extra...
  local name=$1 maker=$2; shift 2
  while [[ $(ls results/$name/stream/*.json 2>/dev/null | wc -l | tr -d ' ') -lt 90 ]]; do
    MAKER_MODEL=$maker python run.py build --split train --n 90 --nucleus "$@" --name $name >> logs/$name.log 2>&1
    [[ $(ls results/$name/stream/*.json 2>/dev/null | wc -l | tr -d ' ') -lt 90 ]] && { echo "restart $name $(date)" >> logs/$name.log; sleep 120; }
  done
}
for o in 0 1 2; do
  stream final_build_selfmaker_o$o qwen/qwen3-32b --seed $o --decode-seed $o &
  stream final_build_frontiermaker_o$o $F --seed $o --decode-seed $o &
  stream final_build_fmoutcome_o$o $F --seed $o --decode-seed $o --verify outcome &
done
wait
