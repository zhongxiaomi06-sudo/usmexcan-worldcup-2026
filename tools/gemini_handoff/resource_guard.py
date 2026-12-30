"""Run one heavy local task at a time and require free disk before starting it."""
import argparse
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--min-free-gib", type=float, default=5)
    p.add_argument("command", nargs=argparse.REMAINDER)
    a = p.parse_args()
    command = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not command:
        p.error("Specify the exact heavy-task executable and arguments after --")
    path = ROOT / "build/gemini/heavy-task.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("另一世界正在运行重型任务；本次未启动。先继续轻量源码工作，稍后核对再执行。", file=sys.stderr)
            return 75
        free = shutil.disk_usage(ROOT).free / 1024**3
        if free < a.min_free_gib:
            print(f"磁盘保护：可用{free:.2f}GiB，重型任务至少需要{a.min_free_gib:.1f}GiB；本次未启动。", file=sys.stderr)
            return 75
        lock.seek(0)
        lock.truncate()
        lock.write(str(os.getpid()))
        lock.flush()
        return subprocess.call(command, cwd=ROOT)


if __name__ == "__main__":
    sys.exit(main())
