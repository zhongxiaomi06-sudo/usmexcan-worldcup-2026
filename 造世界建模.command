#!/bin/zsh
# 三世界任务总入口；目录名变化由本文件实际位置解析。
set -eu
TASK_PROJECT_ROOT="${0:A:h}"
cd "$TASK_PROJECT_ROOT"
exec python3 "$TASK_PROJECT_ROOT/tools/gemini_handoff/start_all.py"
