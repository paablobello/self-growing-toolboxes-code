#!/bin/zsh
cd "$(dirname "$0")/.."
for o in 0 1 2; do
  p=low; [[ $o == 0 ]] && p=high
  nohup zsh scripts_final/after_build.sh final_build_selfmaker_o$o no $p > logs/final_chain_selfmaker_o$o.log 2>&1 &
  nohup zsh scripts_final/after_build.sh final_build_frontiermaker_o$o yes $p > logs/final_chain_frontiermaker_o$o.log 2>&1 &
  nohup zsh scripts_final/after_build.sh final_build_fmoutcome_o$o no $p > logs/final_chain_fmoutcome_o$o.log 2>&1 &
done
wait
