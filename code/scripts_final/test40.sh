#!/bin/zsh
# midway 40-task toolboxes on test_normal, nucleus decoding
cd "$(dirname "$0")/.."; source .venv/bin/activate
W=${EVAL_WORKERS:-10}
for s in 1 2 3; do
  nohup python run.py eval --split test_normal --toolbox frontiermaker --nucleus --decode-seed $s --workers $W --name final_test40_frontiermaker_s$s >> logs/final_test40_frontiermaker_s$s.log 2>&1 &
  nohup python run.py eval --split test_normal --toolbox frontiermaker --docs-only --nucleus --decode-seed $s --workers $W --name final_test40_docsfm_s$s >> logs/final_test40_docsfm_s$s.log 2>&1 &
done
nohup python run.py eval --split test_normal --toolbox selfmaker --nucleus --decode-seed 1 --workers $W --name final_test40_selfmaker_s1 >> logs/final_test40_selfmaker_s1.log 2>&1 &
wait
# sweep tasks dropped after API errors
for n in final_test40_frontiermaker_s{1,2,3} final_test40_docsfm_s{1,2,3} final_test40_selfmaker_s1; do
  s=${n##*_s}; tb=frontiermaker; extra=""
  [[ $n == *docsfm* ]] && extra="--docs-only"; [[ $n == *selfmaker* ]] && tb=selfmaker
  python run.py eval --split test_normal --toolbox $tb $=extra --nucleus --decode-seed $s --workers 4 --name $n >> logs/$n.log 2>&1 &
done
wait
echo TEST40_DONE $(date)
