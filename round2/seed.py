# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx>=0.27", "certifi>=2024.2.2"]
# ///
"""The seed of the main draw: the NIST randomness beacon at a minute fixed in advance, with drand as the fallback.

Usage:
  uv run round2/seed.py plan 2026-12-23T12:00:00Z        prints what the amendment has to state for that minute
  uv run round2/seed.py fetch 2026-12-23T12:00:00Z --out round2/main/seed.json

The rule (AMENDMENT.draft.md, "Seed"):

1. T is a whole minute in UTC, written into the amendment before it is pushed.
2. The seed is the outputValue of the NIST Beacon 2.0 pulse whose timeStamp equals T, exactly as NIST returns it
   (128 hexadecimal characters). NIST answers a request for a minute without a pulse with the next pulse and HTTP 200,
   so a pulse is accepted only when its timeStamp equals T.
3. If no such pulse can be had once T plus one hour has passed (NIST answers with another minute, with HTTP 404, or
   not at all in three tries a minute apart), the seed is the randomness of round R of the drand quicknet chain, where
   R = ceil((T - 1692803367) / 3) + 1 is the first round at or after T. R is written into the amendment too. The
   randomness is accepted when two hosts return the same value and it equals the SHA-256 of the round's signature.
   The BLS signature itself is not verified here.
4. Before T plus one hour a missing pulse is no reason to fall back: the command stops and asks to try again.

Every answer received is stored in the output with its SHA-256, so the choice between the two sources can be checked.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

NIST = "https://beacon.nist.gov/beacon/2.0/pulse/time/{ms}"
DRAND_CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"
DRAND_HOSTS = ["https://api.drand.sh", "https://drand.cloudflare.com"]
DRAND_GENESIS = 1692803367
DRAND_PERIOD = 3
GRACE = timedelta(hours=1)
TRIES = 3

Fetch = Callable[[str], tuple[int | None, bytes]]  # url -> (HTTP status or None when no answer, body)


class TooEarly(Exception):
    pass


def parse_minute(text: str) -> datetime:
    moment = datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    if moment.second or moment.microsecond:
        raise ValueError("T must be a whole minute")
    return moment


def drand_round(moment: datetime) -> int:
    return math.ceil((moment.timestamp() - DRAND_GENESIS) / DRAND_PERIOD) + 1


def plan(moment: datetime) -> dict[str, Any]:
    ms = int(moment.timestamp() * 1000)
    r = drand_round(moment)
    return {
        "T": moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "nist_url": NIST.format(ms=ms),
        "fallback_after": (moment + GRACE).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "drand_round": r,
        "drand_round_time": datetime.fromtimestamp(DRAND_GENESIS + (r - 1) * DRAND_PERIOD, UTC).isoformat(),
        "drand_urls": [f"{host}/{DRAND_CHAIN}/public/{r}" for host in DRAND_HOSTS],
    }


def http_fetch(url: str) -> tuple[int | None, bytes]:
    import httpx

    try:
        response = httpx.get(url, headers={"User-Agent": "health-data-client/1.0"}, timeout=30)
    except httpx.HTTPError:
        return None, b""
    return response.status_code, response.content


def record(url: str, status: int | None, body: bytes) -> dict[str, Any]:
    return {
        "url": url,
        "status": status,
        "sha256": hashlib.sha256(body).hexdigest(),
        "body": body.decode(errors="replace"),
    }


def nist_pulse(moment: datetime, fetch: Fetch, tries: int = TRIES, wait: float = 60.0) -> tuple[str | None, list]:
    """The outputValue of the pulse stamped exactly T, or None, with every answer received."""
    url = NIST.format(ms=int(moment.timestamp() * 1000))
    answers = []
    for attempt in range(tries):
        status, body = fetch(url)
        answers.append(record(url, status, body))
        if status == 200:
            pulse = json.loads(body)["pulse"]
            stamp = datetime.strptime(pulse["timeStamp"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)
            return (pulse["outputValue"] if stamp == moment else None), answers
        if status == 404:
            return None, answers
        if attempt + 1 < tries:
            time.sleep(wait)
    return None, answers


def drand_randomness(moment: datetime, fetch: Fetch) -> tuple[str, list]:
    r = drand_round(moment)
    values, answers = [], []
    for host in DRAND_HOSTS:
        url = f"{host}/{DRAND_CHAIN}/public/{r}"
        status, body = fetch(url)
        answers.append(record(url, status, body))
        if status != 200:
            raise RuntimeError(f"drand host {host} answered {status}")
        beacon = json.loads(body)
        if beacon["round"] != r:
            raise RuntimeError(f"{host} returned round {beacon['round']}, expected {r}")
        if hashlib.sha256(bytes.fromhex(beacon["signature"])).hexdigest() != beacon["randomness"]:
            raise RuntimeError(f"{host}: randomness is not the SHA-256 of the signature")
        values.append(beacon["randomness"])
    if len(set(values)) != 1:
        raise RuntimeError("the drand hosts disagree")
    return values[0], answers


def seed_for(moment: datetime, now: datetime, fetch: Fetch, wait: float = 60.0) -> dict[str, Any]:
    if now < moment:
        raise TooEarly(f"T is {moment.isoformat()}, which has not come yet")
    value, nist_answers = nist_pulse(moment, fetch, wait=wait)
    out: dict[str, Any] = {**plan(moment), "checked_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "nist": nist_answers}
    if value is not None:
        return {**out, "source": "nist", "seed": value}
    if now < moment + GRACE:
        raise TooEarly(f"NIST has no pulse stamped T yet; the fallback applies only from {out['fallback_after']}")
    randomness, drand_answers = drand_randomness(moment, fetch)
    return {**out, "source": "drand", "seed": randomness, "drand": drand_answers}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["plan", "fetch"])
    ap.add_argument("minute", help="T as YYYY-MM-DDTHH:MM:00Z")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    moment = parse_minute(args.minute)
    if args.action == "plan":
        print(json.dumps(plan(moment), indent=1))
        return
    try:
        out = seed_for(moment, datetime.now(UTC), http_fetch)
    except TooEarly as exc:
        sys.exit(str(exc))
    text = json.dumps(out, indent=1) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    print(json.dumps({k: out[k] for k in ("T", "source", "seed")}, indent=1))


if __name__ == "__main__":
    main()
