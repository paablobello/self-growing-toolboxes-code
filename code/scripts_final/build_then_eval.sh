#!/bin/zsh
# usage: build_then_eval.sh <name> "<extra build args>" <maker model or ""> <docs-only on test: yes|no>
cd "$(dirname "$0")/.."; source .venv/bin/activate
name=$1; extra=$2; maker=$3; docs=$4
if [[ -n $maker ]]; then export MAKER_MODEL=$maker; fi
python run.py build --split train --n 90 --nucleus $=extra --name $name > logs/$name.log 2>&1
echo "BUILD_DONE $name $(date)"
unset MAKER_MODEL
W=${EVAL_WORKERS:-3}
python run.py eval --split dev --toolbox $name --nucleus --decode-seed 1 --workers $W --name ${name}_eval_dev > logs/${name}_eval_dev.log 2>&1 &
python run.py eval --split test_normal --toolbox $name --nucleus --decode-seed 1 --workers $W --name ${name}_eval_test > logs/${name}_eval_test.log 2>&1 &
if [[ $docs == yes ]]; then
  python run.py eval --split test_normal --toolbox $name --docs-only --nucleus --decode-seed 1 --workers $W --name ${name}_docs_test > logs/${name}_docs_test.log 2>&1 &
fi
wait
echo "EVAL_DONE $name $(date)"
