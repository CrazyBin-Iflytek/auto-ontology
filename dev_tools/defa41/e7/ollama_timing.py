# SPDX-License-Identifier: Apache-2.0
"""Summarize local Ollama requests without exporting client addresses or prompts."""

from datetime import datetime, timezone
import argparse
import json
from pathlib import Path
import re
import subprocess

GIN = re.compile(
    r"\|\s*(\d+)\s*\|\s*([\d.]+)(ns|µs|ms|s)\s*\|[^|]*\|\s*"
    r'POST\s+"(/(?:api/chat|v1/embeddings))"'
)
SCALE = {"ns": 1e-9, "µs": 1e-6, "ms": 1e-3, "s": 1}


def records(journal):
    result = []
    for line in journal:
        row = json.loads(line)
        match = GIN.search(row.get("MESSAGE", ""))
        if not match:
            continue
        status, amount, unit, route = match.groups()
        stop = int(row["__REALTIME_TIMESTAMP"]) / 1e6
        seconds = float(amount) * SCALE[unit]
        precision = SCALE[unit] * 10 ** -len(amount.partition(".")[2])
        result.append(
            dict(
                status=int(status),
                route=route,
                seconds=seconds,
                end=stop,
                precision_seconds=precision,
            )
        )
    return result


def peak(rows):
    events = []
    for row in rows:
        stop = row["end"]
        start = stop - row["seconds"] + row["precision_seconds"]
        if start < stop:
            events.extend(((start, 1), (stop, -1)))
    count = maximum = 0
    for _, delta in sorted(events):
        count += delta
        maximum = max(maximum, count)
    return maximum


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--since", required=True)
    parser.add_argument("--until", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    rows = records(
        subprocess.check_output(
            [
                "journalctl",
                "-u",
                "ollama.service",
                "--since",
                args.since,
                "--until",
                args.until,
                "--no-pager",
                "-o",
                "json",
            ],
            text=True,
        ).splitlines()
    )
    assert rows, "No observable local Ollama calls in the specified window"
    maximum = peak(rows)
    for row in rows:
        row["end"] = datetime.fromtimestamp(row["end"], timezone.utc).isoformat()
    result = dict(
        since=args.since,
        until=args.until,
        observed=len(rows),
        peak=maximum,
        method="Host-wide Ollama GIN completion intervals. Shrink by one display unit; "
        "journal timestamps approximate request completion and do not cover unfinished requests.",
        requests=rows,
    )
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    return int(maximum != 1)


if __name__ == "__main__":
    raise SystemExit(main())
