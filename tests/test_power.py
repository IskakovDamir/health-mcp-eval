"""The sleep intervals of the power log and the second runs of the runs that overlapped them."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from power import asleep_intervals, lid_closed_periods, overlaps_sleep  # noqa: E402
from run import SUSPENDED  # noqa: E402

LOG = ROOT / "runs" / "power_log.tsv"
FIRST = {p.stem: json.loads(p.read_text()) for p in sorted((ROOT / "runs").glob("*__r*.json"))}
SECOND = {p.stem: json.loads(p.read_text()) for p in sorted((ROOT / "rerun_awake").glob("*__r*.json"))}


def stamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_a_run_overlaps_sleep_only_when_its_span_touches_an_asleep_interval() -> None:
    start = datetime(2026, 12, 9, 1, 0, tzinfo=timezone.utc)
    asleep = [(start, start + timedelta(minutes=10))]

    def run(first_minute: int, last_minute: int) -> dict:
        return {
            "started_at": stamp(start + timedelta(minutes=first_minute)),
            "finished_at": stamp(start + timedelta(minutes=last_minute)),
        }

    assert overlaps_sleep(run(-5, 1), asleep)
    assert overlaps_sleep(run(2, 3), asleep)
    assert overlaps_sleep(run(9, 20), asleep)
    assert not overlaps_sleep(run(-5, -1), asleep)
    assert not overlaps_sleep(run(11, 20), asleep)


def test_the_power_log_covers_two_lid_closures_and_sleep_between_them() -> None:
    lid = lid_closed_periods(LOG)
    assert len(lid) == 2
    asleep = asleep_intervals(LOG)
    assert all(lid[0][0] <= a and b <= lid[1][1] for a, b in asleep)


def test_every_run_that_overlapped_sleep_has_a_second_run_made_awake() -> None:
    asleep = asleep_intervals(LOG)
    slept = {run_id for run_id, r in FIRST.items() if overlaps_sleep(r, asleep)}
    assert set(SECOND) == slept
    for run_id, r in SECOND.items():
        assert r["host_suspended_seconds"] <= SUSPENDED, run_id
        assert not overlaps_sleep(r, asleep), run_id


def test_second_runs_use_the_model_and_versions_of_the_first_runs() -> None:
    for run_id, r in SECOND.items():
        first = FIRST[run_id]
        assert (r["model"], r["claude_code_version"]) == (first["model"], first["claude_code_version"]), run_id
        assert r["tools"] == first["tools"] or first["condition"] == "servers", run_id
