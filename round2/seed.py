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
3. The NIST pulse takes precedence whenever it can be had. The seed falls back to the randomness of round R of the
   drand quicknet chain, where R = ceil((T - 1692803367) / 3) + 1 is the first round at or after T, only when
   (a) NIST answers, from T plus one hour on, with a pulse of another minute or with HTTP 404, which shows that it has
   no pulse stamped T, or (b) NIST gives no answer in three tries a minute apart from T plus 24 hours on. R is written
   into the amendment too. The randomness is accepted when two hosts return the same value and it equals the SHA-256
   of the round's signature. The BLS signature itself is not verified here.
4. Before those times the command stops and asks to try again; a NIST server that cannot be reached for a while is
   no reason to fall back.

Every answer received is stored in the output with its SHA-256, and every try, also one that stopped too early, is
appended to the attempts file (seed_attempts.jsonl beside the output), so the choice between the sources can be
checked. Anyone can also ask NIST afterwards whether it holds a pulse stamped T.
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
GRACE = timedelta(hours=1)  # from then on a positive NIST answer without the pulse leads to drand
SILENCE_GRACE = timedelta(hours=24)  # from then on NIST's silence leads to drand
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
        "fallback_after_silence": (moment + SILENCE_GRACE).strftime("%Y-%m-%dT%H:%M:%SZ"),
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


def nist_pulse(moment: datetime, fetch: Fetch, tries: int = TRIES, wait: float = 60.0) -> tuple[str | None, list, bool]:
    """The outputValue of the pulse stamped exactly T or None, every answer received, and whether NIST answered at all
    (a pulse of any minute or HTTP 404, as opposed to no answer or a server error)."""
    url = NIST.format(ms=int(moment.timestamp() * 1000))
    answers = []
    for attempt in range(tries):
        status, body = fetch(url)
        answers.append(record(url, status, body))
        if status == 200:
            pulse = json.loads(body)["pulse"]
            stamp = datetime.strptime(pulse["timeStamp"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)
            return (pulse["outputValue"] if stamp == moment else None), answers, True
        if status == 404:
            return None, answers, True
        if attempt + 1 < tries:
            time.sleep(wait)
    return None, answers, False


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


def seed_for(
    moment: datetime, now: datetime, fetch: Fetch, wait: float = 60.0, attempts: list | None = None
) -> dict[str, Any]:
    """Apply the rule; every answer received is also appended to ``attempts`` when it is given."""
    attempts = [] if attempts is None else attempts
    checked = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    if now < moment:
        raise TooEarly(f"T is {moment.isoformat()}, which has not come yet")
    value, nist_answers, answered = nist_pulse(moment, fetch, wait=wait)
    attempts += [{"checked_at": checked, **a} for a in nist_answers]
    out: dict[str, Any] = {**plan(moment), "checked_at": checked, "nist": nist_answers}
    if value is not None:
        return {**out, "source": "nist", "seed": value}
    if answered and now < moment + GRACE:
        raise TooEarly(f"NIST has no pulse stamped T yet; the fallback applies only from {out['fallback_after']}")
    if not answered and now < moment + SILENCE_GRACE:
        raise TooEarly(
            "NIST gave no answer; try again later. Without an answer the fallback applies only from "
            f"{out['fallback_after_silence']}"
        )
    randomness, drand_answers = drand_randomness(moment, fetch)
    attempts += [{"checked_at": checked, **a} for a in drand_answers]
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
    attempts: list = []
    log = (args.out.parent if args.out else Path(".")) / "seed_attempts.jsonl"
    try:
        out = seed_for(moment, datetime.now(UTC), http_fetch, attempts=attempts)
    except TooEarly as exc:
        sys.exit(str(exc))
    finally:
        if attempts:
            log.parent.mkdir(parents=True, exist_ok=True)
            with log.open("a") as handle:
                handle.write("".join(json.dumps(a) + "\n" for a in attempts))
    text = json.dumps(out, indent=1) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    print(json.dumps({k: out[k] for k in ("T", "source", "seed")}, indent=1))


if __name__ == "__main__":
    main()
