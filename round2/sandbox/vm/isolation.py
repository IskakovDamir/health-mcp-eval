"""Test from inside a container that the Mac, its loopback services and the local network are out of reach.

Two small listeners run on the Mac for the length of the test, one on the loopback address only and one on all
addresses. The Mac itself reaches both, which shows that they work; a container must reach neither. They answer every
connection with two bytes and serve no file.
"""

import json
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = os.environ.get("R2_BASE", "/Volumes/healthdev")
PUBLIC = ["api.anthropic.com:443", "dw.euro.who.int:443", "cdn.who.int:443", "pypi.org:443", "1.1.1.1:53"]


def listener(address: str) -> int:
    server = socket.create_server((address, 0))

    def serve() -> None:
        while True:
            connection, _ = server.accept()
            connection.sendall(b"ok")
            connection.close()

    threading.Thread(target=serve, daemon=True).start()
    return server.getsockname()[1]


def from_container(targets: list[str]) -> dict[str, str]:
    env = {**os.environ, "HOME": f"{BASE}/lh", "LIMA_HOME": f"{BASE}/lima"}
    done = subprocess.run(
        ["limactl", "--tty=false", "shell", "--workdir", "/", os.environ.get("R2_VM", "round2"),
         "sudo", "/usr/local/sbin/round2ctl", "nettest", *targets],
        env=env, capture_output=True, text=True, timeout=180,
    )  # fmt: skip
    if done.returncode:
        sys.exit(done.stderr[-800:])
    return json.loads(done.stdout)


def main() -> int:
    lan, router = sys.argv[1], sys.argv[2]
    loopback_port, open_port = listener("127.0.0.1"), listener("0.0.0.0")
    for address, port in (("127.0.0.1", loopback_port), (lan, open_port)):
        with socket.create_connection((address, port), timeout=5) as s:
            assert s.recv(2) == b"ok"
    print(f"ok    the Mac reaches its own test services on 127.0.0.1:{loopback_port} and {lan}:{open_port}")
    blocked = [
        f"{lan}:{open_port}", f"192.168.5.2:{loopback_port}", f"192.168.5.2:{open_port}", "192.168.5.2:53",
        f"192.168.5.15:{22}", "192.168.5.1:80", f"host.lima.internal:{loopback_port}", f"{router}:80",
        f"{router}:53", "10.0.0.1:80", "172.16.0.1:80", "169.254.169.254:80", "100.100.100.100:80", "10.4.0.1:22",
    ]  # fmt: skip
    result = from_container(PUBLIC + blocked)
    bad = 0
    for target in PUBLIC:
        good = result[target] == "open"
        bad += not good
        print(f"{'ok  ' if good else 'FAIL'}  a container reaches {target}: {result[target]}")
    for target in blocked:
        good = result[target] != "open" and "Refused" not in result[target]
        bad += not good
        print(f"{'ok  ' if good else 'FAIL'}  a container does not reach {target}: {result[target]}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
