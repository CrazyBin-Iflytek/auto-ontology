# SPDX-License-Identifier: Apache-2.0
"""Run isolated upload, terminal-ready, answer, source and replay acceptance."""

from __future__ import annotations

import json
import os
import argparse
from pathlib import Path
import subprocess
import sys
import time


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-upload", action="store_true")
    parser.add_argument("--negative", action="store_true")
    args = parser.parse_args()
    root = Path.cwd()
    state = root / ".defa41"
    stop = state / "services.stop"
    stop.unlink(missing_ok=True)
    service_env = dict(os.environ, DEFA41_ISOLATE_BACKLOG="1")
    service = subprocess.Popen(
        [sys.executable, "dev_tools/defa41/serve.py"],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=service_env,
        start_new_session=True,
    )
    try:
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            if service.poll() is not None:
                raise RuntimeError(
                    f"local acceptance service exited ({service.returncode})"
                )
            if (state / "services.ready").exists():
                break
            time.sleep(1)
        else:
            raise TimeoutError("local acceptance services did not become ready")

        report: dict[str, object] = {"service_ready": True, "steps": []}
        actions = (
            ("wait", "ask")
            if args.skip_upload
            else ("upload", "wait")
            if args.negative
            else ("upload", "wait", "ask")
        )
        for action in actions:
            started = time.monotonic()
            result = subprocess.run(
                [
                    sys.executable,
                    "dev_tools/defa41/acceptance.py",
                    action,
                    *(["--negative"] if args.negative else []),
                ],
                cwd=root,
                check=False,
                capture_output=True,
                text=True,
            )
            row = {
                "action": action,
                "returncode": result.returncode,
                "seconds": round(time.monotonic() - started, 3),
                "stdout": result.stdout[-4000:],
                "stderr": result.stderr[-2000:],
            }
            report["steps"].append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
            if result.returncode:
                (root / ".multica/defa41-local-e2e.json").write_text(
                    json.dumps(report, ensure_ascii=False, indent=2) + "\n"
                )
                return result.returncode
        (root / ".multica/defa41-local-e2e.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        )
        return 0
    finally:
        stop.write_text("stop\n")
        try:
            service.wait(timeout=45)
        except subprocess.TimeoutExpired:
            service.terminate()
            service.wait(timeout=15)


if __name__ == "__main__":
    raise SystemExit(main())
