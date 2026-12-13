#!/bin/zsh
# Re-run any missing tasks (e.g. dropped after API errors) in finished final_* eval runs. Resumable runs skip done tasks.
cd "$(dirname "$0")/.."; source .venv/bin/activate
for d in results/final_build_*_o[012]_eval_dev results/final_build_*_o[012]_eval_test results/final_build_*_o[012]_docs_test; do
  n=${d:t}; tb=${n%_eval_*}; tb=${tb%_docs_test}
  split=dev; [[ $n == *_test ]] && split=test_normal
  want=57; [[ $split == test_normal ]] && want=168
  have=$(ls $d/*.json | wc -l | tr -d ' ')
  if [[ $have -lt $want ]] && ! pgrep -f "name $n( |$)" >/dev/null; then
    extra=""; [[ $n == *_docs_test ]] && extra="--docs-only"
    echo "sweep $n ($have/$want)"
    python run.py eval --split $split --toolbox $tb $=extra --nucleus --decode-seed 1 --workers 4 --name $n >> logs/$n.log 2>&1 &
  fi
done
wait
