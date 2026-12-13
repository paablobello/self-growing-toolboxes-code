#!/bin/zsh
# wait for a build to finish, then evaluate its frozen toolbox on dev
cd "$(dirname "$0")"; source .venv/bin/activate
n=$1
while pgrep -f "run.py build .*--name $n( |$)" >/dev/null; do sleep 20; done
python run.py eval --split dev --toolbox $n --name ${n}_eval_dev --workers 8 > logs/eval_$n.log 2>&1
echo "EVAL_DONE $n"
