#!/usr/bin/env python3
"""auto_register.py — 桌面自动化:驱动编辑器 AI 对话完成模组注册,自动重试。

用法:
    python3 tools/auto_register.py                    # 全量注册到默认项目
    python3 tools/auto_register.py --project <路径>   # 指定项目
    python3 tools/auto_register.py --dry-run          # 只准备 workspace,不驱动 UI

流程:
    1. prepare_workspace --all → 生成合规 workspace
    2. 激活编辑器 → 打开 AI 对话 → 粘贴注册指令 → 回车
    3. 轮询 workspace/registered-result.json(agent 完成后写入)
    4. 超时自动重试

前置条件:编辑器已打开到目标项目(任意页面)。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from prepare_workspace import DEFAULT_PROJECT, main as prepare_main

APP_NAME = "造世界编辑器"
# 编辑器最大化时的固定坐标(2560×1600)
COORD_CHAT_TOGGLE = (166, 105)
COORD_CHAT_INPUT = (1780, 1480)
POLL_INTERVAL = 15
TIMEOUT = 300  # 单次等 agent 5 分钟
MAX_RETRIES = 3


def _run(cmd: list[str]) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    return (r.stdout + r.stderr).strip()


def _activate_app() -> None:
    _run(["osascript", "-e", f'tell application "{APP_NAME}" to activate'])
    time.sleep(2)


def _click(x: int, y: int) -> None:
    _run(["cliclick", f"c:{x},{y}"])
    time.sleep(0.5)


def _type_chinese(text: str) -> None:
    """经剪贴板粘贴中文(cliclick 只能打 ASCII)。"""
    _run(["osascript", "-e", f'set the clipboard to "{text}"'])
    time.sleep(0.3)
    _run(["cliclick", "kd:cmd", "t:v", "ku:cmd"])
    time.sleep(0.5)


def _press_return() -> None:
    _run(["cliclick", "kp:return"])


def prepare(project_dir: Path) -> tuple[Path, str]:
    """跑 prepare_workspace,返回 (workspace路径, workspace名)。"""
    before = set((project_dir / "ai-sessions").glob("workspace_*/"))
    prepare_main(["prepare_workspace.py", "--all", f"--project={project_dir}"])
    after = set((project_dir / "ai-sessions").glob("workspace_*/"))
    new = after - before
    if not new:
        raise RuntimeError("prepare_workspace 没有产出新 workspace")
    ws = new.pop()
    return ws, ws.name


def build_prompt(ws_name: str) -> str:
    return (
        f"把 {ws_name} 里的模组全部注册进资源库(resource_manage import)。"
        f"完成后把结果写入 {ws_name}/registered-result.json,"
        f'格式 {{"ok":true,"modules":[{{"resourceId":"...","assetID":"..."}}]}}。'
        f"如果某个失败就标 ok:false 并写 error 字段。只做注册和写文件,不做别的。"
    )


def poll_result(ws: Path, timeout: int = TIMEOUT) -> dict | None:
    target = ws / "registered-result.json"
    deadline = time.time() + timeout
    while time.time() < deadline:
        if target.exists():
            try:
                return json.loads(target.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                pass  # 可能正在写入
        time.sleep(POLL_INTERVAL)
    return None


def drive_editor(prompt: str) -> None:
    _activate_app()
    _click(*COORD_CHAT_TOGGLE)   # 打开 AI 对话
    time.sleep(2)
    _click(*COORD_CHAT_INPUT)    # 聚焦输入框
    time.sleep(0.5)
    _type_chinese(prompt)
    _press_return()


def main(argv: list[str]) -> int:
    project_dir = DEFAULT_PROJECT
    dry_run = "--dry-run" in argv
    for i, a in enumerate(argv):
        if a == "--project" and i + 1 < len(argv):
            project_dir = Path(argv[i + 1]).expanduser()

    if not project_dir.is_dir():
        print(f"项目目录不存在: {project_dir}")
        return 1

    print("== 1. 准备 workspace")
    ws, ws_name = prepare(project_dir)
    print(f"   {ws_name} 就绪")

    if dry_run:
        print("--dry-run,不驱动 UI。手动指令:")
        print(f"   {build_prompt(ws_name)}")
        return 0

    prompt = build_prompt(ws_name)

    for attempt in range(1, MAX_RETRIES + 1):
        print(f"== 2. 驱动编辑器(第 {attempt}/{MAX_RETRIES} 次)")
        # 清掉上次残留
        result_file = ws / "registered-result.json"
        result_file.unlink(missing_ok=True)

        drive_editor(prompt)
        print(f"   已发送指令,等待 agent 完成(最多 {TIMEOUT}s)...")

        result = poll_result(ws)
        if result is None:
            print("   超时,重试...")
            continue

        ok = result.get("ok", False)
        modules = result.get("modules", [])
        if ok and modules:
            print(f"   ✅ 注册成功 {len(modules)} 个模组:")
            for m in modules:
                print(f"      {m.get('resourceId')} → assetID {m.get('assetID')}")
            return 0
        print(f"   agent 返回失败: {result.get('error', '未知')}")

    print(f"❌ {MAX_RETRIES} 次尝试均失败")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
