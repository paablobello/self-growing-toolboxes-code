#!/bin/zsh
# usage: after_build.sh <build name> <docs-only on test: yes|no> <prio: high|low>
# high (order 0): test_normal (+docs-only) first with 10 workers, then dev.
# low (orders 1,2): dev (6 workers) and test_normal (+docs-only, 8 workers) at the same time.
cd "$(dirname "$0")/.."; source .venv/bin/activate
name=$1; docs=$2; prio=$3
# wait until the build stream has all 90 tasks (toolbox is final once the 90th stream record is saved)
while [[ $(ls results/$name/stream/*.json 2>/dev/null | wc -l | tr -d ' ') -lt 90 ]]; do sleep 30; done
echo "BUILD_DONE $name $(date)"
dev() { python run.py eval --split dev --toolbox $name --nucleus --decode-seed 1 --workers $1 --name ${name}_eval_dev > logs/${name}_eval_dev.log 2>&1 }
tst() {
  python run.py eval --split test_normal --toolbox $name --nucleus --decode-seed 1 --workers $1 --name ${name}_eval_test > logs/${name}_eval_test.log 2>&1 &
  if [[ $docs == yes ]]; then
    python run.py eval --split test_normal --toolbox $name --docs-only --nucleus --decode-seed 1 --workers $1 --name ${name}_docs_test > logs/${name}_docs_test.log 2>&1 &
  fi
  wait
}
if [[ $prio == high ]]; then
  tst 16; echo "TEST_DONE $name $(date)"; dev 6
else
  dev 8 &
  tst 16; echo "TEST_DONE $name $(date)"
  wait
fi
echo "EVAL_DONE $name $(date)"
