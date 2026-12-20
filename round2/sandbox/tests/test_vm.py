"""The same path through the real virtual machine and real containers, with the fake claude. Needs vm/vm.sh start
and vm/vm.sh build; run with: uv run pytest -m vm -s
"""

import json
import os
import subprocess

import pytest
from conftest import ROOT, runner

pytestmark = pytest.mark.vm


@pytest.fixture
def run_fake(tmp_path, monkeypatch):
    monkeypatch.delenv("FAKE_CREDITS", raising=False)
    copies = (tmp_path / "apfs" / "transcripts", tmp_path / "exfat" / "transcripts")
    for copy in copies:
        copy.parent.mkdir()

    def go(*args: str, questions: str = "fake_questions.jsonl") -> int:
        return runner.main(["--questions", str(ROOT / "tests" / questions), "--out", str(tmp_path / "runs"),
                            "--seed", "vm-test", "--fake", "--reps", "1", *args], transcripts=copies)  # fmt: skip

    go.out, go.copies = tmp_path / "runs", copies
    return go


def records(out):
    return {p.stem: json.loads(p.read_text()) for p in out.glob("*__r*.json")}


def test_the_whole_path_in_containers(run_fake, monkeypatch):
    # First pass: stops at the credit error, which is planned somewhere in the shuffled order.
    assert run_fake("--timeout", "60") == 1
    discarded = [json.loads(line) for line in (run_fake.out / "discarded.jsonl").read_text().splitlines()]
    assert [d["reason"] for d in discarded] == ["credits"]
    # Second pass after the "top-up": the rest runs and nothing recorded before is touched.
    before = {n: (run_fake.out / f"{n}.json").read_bytes() for n in records(run_fake.out)}
    monkeypatch.setenv("FAKE_CREDITS", "refilled")
    assert run_fake("--timeout", "60") == 0
    found = records(run_fake.out)
    assert all((run_fake.out / f"{n}.json").read_bytes() == old for n, old in before.items())
    assert len(found) == 11
    for name in ("no_tools__ok__en__r1", "default_tools__ok__en__r1", "servers__ok__en__r1", "servers__ok__ru__r1"):
        assert found[name]["session_end"] == "completed" and found[name]["parsed_answer"] == "133128"
    # The shell command of the fake ran inside the container as the non-root user.
    shell = (run_fake.copies[0] / "runs" / "default_tools__ok__en__r1.jsonl").read_text()
    assert '"content": "agent\\n' in shell
    assert found["default_tools__timeout__en__r1"]["session_end"] == "timeout"
    assert 60 <= found["default_tools__timeout__en__r1"]["container_seconds"] < 120
    assert found["default_tools__oom__en__r1"]["session_end"] == "out_of_memory"
    assert found["default_tools__oom__en__r1"]["oom_kills"] >= 1
    assert found["default_tools__oom-child__en__r1"]["session_end"] == "completed"
    assert found["default_tools__oom-child__en__r1"]["oom_kills"] >= 1
    assert found["no_tools__crash__en__r1"]["session_end"] == "session_error"
    leak = found["default_tools__leak__en__r1"]
    assert leak["key_redactions"] >= 6 and "sk-ant-api03-FAKE" not in json.dumps(leak)
    for r in found.values():
        assert r["memory_peak_bytes"] > 0 and r["image_id"].startswith("sha256:")
        assert r["transcript_copies"] == 2
        # The group above the container also counts the start of the container, a few kilobytes.
        assert r["memory_peak_bytes"] <= 2 * 1024**3 + 1024**2
    for copy in run_fake.copies:
        assert len(list((copy / "runs").glob("*.jsonl"))) == 11
    # No container and no session file is left in the machine.
    env = {**os.environ, "HOME": "/Volumes/healthdev/lh", "LIMA_HOME": "/Volumes/healthdev/lima"}
    info = subprocess.run(["limactl", "--tty=false", "shell", "--workdir", "/", "round2", "sudo",
                           "/usr/local/sbin/round2ctl", "info"], env=env, capture_output=True, text=True)  # fmt: skip
    assert json.loads(info.stdout)["leftover_containers"] == []
