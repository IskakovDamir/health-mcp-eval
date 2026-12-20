"""Read from stdin inside a container: try TCP connections and print what happened as one JSON object.

Arguments: host:port pairs. The result of each is "open", or the name of the error.
"""

import concurrent.futures as cf
import json
import socket
import sys


def attempt(target: str) -> str:
    host, port = target.rsplit(":", 1)
    try:
        with socket.create_connection((host, int(port)), timeout=6):
            return "open"
    except OSError as exc:
        return f"{type(exc).__name__}: {exc}"


with cf.ThreadPoolExecutor(16) as pool:
    print(json.dumps(dict(zip(sys.argv[1:], pool.map(attempt, sys.argv[1:]), strict=True))))
