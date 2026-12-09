# /// script
# requires-python = ">=3.11"
# ///
"""Which runs overlapped a period in which the machine was asleep (DESIGN.md, amendment of 2026-12-09).

Usage: uv run power.py   (prints the ids of the runs in runs/ that overlapped a sleep interval)

runs/power_log.tsv holds the Sleep, DarkWake and Wake events that `pmset -g log` recorded on the machine during the
hours of the run, one per line: local time, event, the reason macOS gave, and the power source it reported. The
machine is asleep from a Sleep event to the next DarkWake or Wake event; during a dark wake processes run. The lid is
closed from a Sleep event with the reason "Clamshell Sleep" to the next Wake event.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
Interval = tuple[datetime, datetime]


def events(path: Path) -> list[tuple[datetime, str, str]]:
    rows = (line.split("\t") for line in path.read_text().splitlines() if line.strip())
    return [(datetime.strptime(row[0], "%Y-%m-%d %H:%M:%S %z"), row[1], row[2]) for row in rows]


def power_sources(path: Path) -> set[str]:
    """The power sources macOS reported with the Sleep events."""
    rows = (line.split("\t") for line in path.read_text().splitlines() if line.strip())
    return {row[3] for row in rows if row[1] == "Sleep" and len(row) > 3 and row[3]}


def dark_wake_seconds(path: Path) -> list[float]:
    """How long each dark wake lasted: from a DarkWake event to the next Sleep event."""
    out, since = [], None
    for ts, event, _ in events(path):
        if event == "DarkWake":
            since = ts
        elif event == "Sleep" and since is not None:
            out.append((ts - since).total_seconds())
            since = None
        elif event == "Wake":
            since = None
    return out


def asleep_intervals(path: Path) -> list[Interval]:
    out, since = [], None
    for ts, event, _ in events(path):
        if event == "Sleep" and since is None:
            since = ts
        elif event in ("DarkWake", "Wake") and since is not None:
            out.append((since, ts))
            since = None
    return out


def lid_closed_periods(path: Path) -> list[Interval]:
    out, since = [], None
    for ts, event, reason in events(path):
        if event == "Sleep" and "Clamshell" in reason and since is None:
            since = ts
        elif event == "Wake" and since is not None:
            out.append((since, ts))
            since = None
    return out


def when(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def overlaps_sleep(run: dict, asleep: list[Interval]) -> bool:
    start, end = when(run["started_at"]), when(run["finished_at"])
    return any(start < wake and sleep < end for sleep, wake in asleep)


def main() -> None:
    asleep = asleep_intervals(HERE / "runs" / "power_log.tsv")
    runs = (json.loads(p.read_text()) for p in sorted((HERE / "runs").glob("*__r*.json")))
    print("\n".join(r["run_id"] for r in runs if overlaps_sleep(r, asleep)))


if __name__ == "__main__":
    main()
