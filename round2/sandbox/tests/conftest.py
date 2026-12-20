"""Shared pieces: the runner and the guest tool as modules, and a machine that runs the fake claude without a VM."""

import importlib.util
import json
import os
import subprocess
import sys
import time
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FAKE_KEY = "sk-ant-api03-FAKE" + "0123456789abcdef" * 5


def load(name: str, path: Path):
    spec = importlib.util.spec_from_loader(name, SourceFileLoader(name, str(path)))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


sys.dont_write_bytecode = True
runner = load("round2_run", ROOT / "run.py")
guest = load("round2ctl", ROOT / "guest" / "round2ctl")


class LocalMachine:
    """Does what round2ctl does, with a plain process in place of a container."""

    def __init__(self, oom: set[str] = frozenset()) -> None:
        self.specs, self.killed, self.running = [], [], {}
        self.remove_fails = False

    def preflight(self, conditions, fake, subscription=False):
        return {"images": {"round2-base:current": {"id": "sha256:test", "labels": {}}}, "credential": "fake"}

    def kill(self, names):
        for name in names:
            self.killed.append(name)
            self.running[name].kill()

    def run(self, spec):
        self.specs.append(spec)
        argv = [sys.executable, str(ROOT / "guest" / "fake_claude.py"), *spec["argv"][1:]]
        env = {"PATH": os.environ["PATH"], "ANTHROPIC_API_KEY": FAKE_KEY, **spec["env"]}
        started, t0, timed_out, oom = runner.now(), time.monotonic(), False, 0
        if "[[fake:oom]]" in " ".join(argv):  # a local process must not really eat the memory
            argv = [a.replace("[[fake:oom]]", "[[fake:crash]]") for a in argv]
            oom = 1
        process = subprocess.Popen(
            argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        self.running[spec["name"]] = process
        try:
            out, err = process.communicate(timeout=spec["timeout"])
        except subprocess.TimeoutExpired:
            timed_out = True
            process.kill()
            out, err = process.communicate()
        data, hits = guest.redact(out, FAKE_KEY)
        err, hits_err = guest.redact(err, FAKE_KEY)
        return {
            "started_at": started, "finished_at": runner.now(), "seconds": round(time.monotonic() - t0, 1),
            "exit_code": None if timed_out else process.returncode, "timed_out": timed_out, "oom_kills": oom,
            "memory_peak_bytes": 1, "key_redactions": hits + hits_err, "transcript_bytes": len(data),
            "transcript_sha256": runner.sha256(data), "stderr_tail": err.decode(), "image_id": "sha256:test",
            "container_removed": not self.remove_fails, "disk_free_bytes": 10_000_000_000,
        }, data  # fmt: skip


class Bench:
    """One evaluation folder with its question file."""

    def __init__(self, tmp: Path) -> None:
        self.tmp, self.out = tmp, tmp / "runs"
        self.copies = (tmp / "a" / "transcripts", tmp / "b" / "transcripts")
        for copy in self.copies:
            copy.parent.mkdir()
        self.machine = LocalMachine()

    def questions(self, **scenarios) -> None:
        rows = [
            {"id": name, "question": text, **({"conditions": c} if c else {})} for name, (text, c) in scenarios.items()
        ]
        (self.tmp / "q.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))

    def run(self, *extra: str) -> int:
        return runner.main(["--questions", str(self.tmp / "q.jsonl"), "--out", str(self.out), "--seed", "s", "--fake",
                            "--reps", "1", *extra], machine=self.machine, transcripts=self.copies)  # fmt: skip

    def records(self) -> dict:
        return {p.stem: json.loads(p.read_text()) for p in self.out.glob("*__r*.json")}

    def discarded(self) -> list[dict]:
        path = self.out / "discarded.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


@pytest.fixture
def bench(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "MACHINE_LOCK", tmp_path / "machine" / "runner.lock")
    monkeypatch.setitem(runner.MIN_FREE, "internal disk", (str(tmp_path), 1))
    monkeypatch.setitem(runner.MIN_FREE, "external image", (str(tmp_path), 1))
    return Bench(tmp_path)
