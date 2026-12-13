#!/bin/zsh
# Resume everything after an interruption (all runs skip finished tasks).
cd "$(dirname "$0")/.."
screen -dmS final_p2 zsh scripts_final/builds.sh
screen -dmS final_p1 zsh scripts_final/phase1.sh      # only the one missing selfmaker task is left
sleep 10
screen -dmS final_p3 zsh scripts_final/phase3.sh
