#!/bin/zsh
set -eu
TASK_PROJECT_ROOT="${0:A:h:h}"
cd "$TASK_PROJECT_ROOT"
exec python3 "$TASK_PROJECT_ROOT/tools/gemini_handoff/run_lane.py" middle-east
