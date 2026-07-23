from __future__ import annotations

import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def find_command(*names: str) -> str | None:
    for name in names:
        if command := shutil.which(name):
            return command
    return None


def stop_processes(processes: list[subprocess.Popen[bytes]]) -> None:
    for process in processes:
        if process.poll() is None:
            process.terminate()

    for process in processes:
        if process.poll() is None:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()


def main() -> int:
    python = sys.executable
    npm = find_command("npm.cmd", "npm")
    if npm is None:
        print("未找到npm，请先安装设计文档指定的Node.js版本。", file=sys.stderr)
        return 1

    processes: list[subprocess.Popen[bytes]] = []

    def handle_signal(*_: object) -> None:
        stop_processes(processes)

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    try:
        processes.append(
            subprocess.Popen(
                [
                    python,
                    "-m",
                    "uvicorn",
                    "trade_workbench.main:app",
                    "--reload",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "8000",
                ],
                cwd=ROOT / "services" / "api",
            )
        )
        processes.append(
            subprocess.Popen([npm, "run", "dev"], cwd=ROOT / "apps" / "web")
        )

        while True:
            for process in processes:
                if (return_code := process.poll()) is not None:
                    return return_code
            time.sleep(0.2)
    except OSError as error:
        print(f"启动开发服务失败：{error}", file=sys.stderr)
        return 1
    finally:
        stop_processes(processes)


if __name__ == "__main__":
    raise SystemExit(main())
