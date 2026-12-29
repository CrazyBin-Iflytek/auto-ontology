# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Exercise the local, already isolated service with one outstanding job."""

import argparse
import json
import time
from pathlib import Path

from dev_tools.defa41.acceptance import UPLOAD_NAMES, client, documents, upload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--long", action="store_true")
    parser.add_argument(
        "--output", type=Path, help="Fresh result directory for this batch"
    )
    args = parser.parse_args()
    samples = ["retention-300-scan.pdf"] if args.long else UPLOAD_NAMES
    output = args.output or Path(".multica") / ("long" if args.long else "serial")
    output.mkdir(parents=True, exist_ok=True)
    passed = True
    with client() as c, (output / "states.jsonl").open("x") as log:
        for sample in samples:
            start = time.time()
            row = upload(c, Path(".defa41/samples") / sample)
            states = []
            while True:
                seconds = round(time.time() - start, 3)
                if not states or states[-1][0] != row["status"]:
                    states.append([row["status"], seconds])
                if row["status"] in ("ready", "failed"):
                    break
                if seconds > 2400:
                    raise TimeoutError(row["id"])
                time.sleep(1)
                row = next(d for d in documents(c) if d["id"] == row["id"])
            result = dict(
                sample=sample,
                id=row["id"],
                name=row["name"],
                expected="ready",
                start=start,
                states=states,
                status=row["status"],
                error=row["error"],
                retry_posts=0,
            )
            passed &= row["status"] == "ready"
            print(json.dumps(result), file=log, flush=True)
            print(json.dumps(result), flush=True)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
