import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from round2 import seed

T = seed.parse_minute("2026-12-23T12:00:00Z")
LATER = datetime(2026, 12, 23, 13, 0, tzinfo=UTC)
SIGNATURE = "ab" * 48
RANDOMNESS = hashlib.sha256(bytes.fromhex(SIGNATURE)).hexdigest()


def pulse(stamp: str, value: str = "A" * 128) -> tuple[int, bytes]:
    return 200, json.dumps({"pulse": {"timeStamp": stamp, "outputValue": value, "pulseIndex": 1}}).encode()


def drand(round_number: int, randomness: str = RANDOMNESS, signature: str = SIGNATURE) -> tuple[int, bytes]:
    return 200, json.dumps({"round": round_number, "randomness": randomness, "signature": signature}).encode()


def fake(nist, drand_answers=None):
    answers = list(drand_answers or [])

    def fetch(url):
        return nist if "beacon.nist.gov" in url else answers.pop(0)

    return fetch


def test_rounds_match_the_phase0_note():
    assert seed.drand_round(seed.parse_minute("2026-12-19T12:00:00Z")) == 34959412
    assert seed.drand_round(T) == 35074612
    assert seed.plan(T)["nist_url"].endswith("/1798027200000")


def test_whole_minute_only():
    with pytest.raises(ValueError):
        seed.parse_minute("2026-12-23T12:00:30Z")


def test_exact_pulse_is_the_seed():
    out = seed.seed_for(T, LATER, fake(pulse("2026-12-23T12:00:00.000Z", "C" * 128)), wait=0)
    assert out["source"] == "nist" and out["seed"] == "C" * 128


def test_later_pulse_is_refused_and_waits_before_the_grace_hour():
    with pytest.raises(seed.TooEarly):
        seed.seed_for(T, datetime(2026, 12, 23, 12, 30, tzinfo=UTC), fake(pulse("2026-12-23T12:11:00.000Z")), wait=0)


def test_fallback_after_the_grace_hour():
    r = seed.drand_round(T)
    out = seed.seed_for(T, LATER, fake(pulse("2026-12-23T12:11:00.000Z"), [drand(r), drand(r)]), wait=0)
    assert out["source"] == "drand" and out["seed"] == RANDOMNESS


def test_silence_waits_a_day_and_then_falls_back():
    r = seed.drand_round(T)
    for silent in ((None, b""), (503, b"busy")):
        attempts: list = []
        with pytest.raises(seed.TooEarly, match="no answer"):
            seed.seed_for(T, LATER + timedelta(minutes=1), fake(silent), wait=0, attempts=attempts)
        assert len(attempts) == seed.TRIES  # the failed tries are kept
        out = seed.seed_for(T, T + timedelta(hours=24), fake(silent, [drand(r), drand(r)]), wait=0, attempts=attempts)
        assert out["source"] == "drand" and len(out["nist"]) == seed.TRIES and len(attempts) == 2 * seed.TRIES + 2


def test_the_nist_pulse_wins_whenever_it_can_be_had():
    out = seed.seed_for(T, T + timedelta(days=3), fake(pulse("2026-12-23T12:00:00.000Z", "D" * 128)), wait=0)
    assert out["source"] == "nist" and out["seed"] == "D" * 128


def test_drand_checks():
    r = seed.drand_round(T)
    with pytest.raises(RuntimeError):
        seed.seed_for(T, LATER, fake((404, b""), [drand(r), drand(r, randomness="00" * 32)]), wait=0)
    with pytest.raises(RuntimeError):
        seed.seed_for(T, LATER, fake((404, b""), [drand(r + 1), drand(r + 1)]), wait=0)


def test_too_early():
    with pytest.raises(seed.TooEarly):
        seed.seed_for(T, datetime(2026, 12, 23, 11, 59, tzinfo=UTC), fake((404, b"")), wait=0)
