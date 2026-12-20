"""Inside the servers image, with no network: start who-europe-mcp over stdio, call one tool, print the time and
the reply. Shows that the server starts and that a lookup in the WHO Mortality Database needs nothing but its cache.
Usage (stdin of a container): python3 - TOOL JSON_ARGUMENTS
"""

import json
import subprocess
import sys
import time

server = subprocess.Popen(["/opt/who-europe-mcp/bin/who-europe-mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True)  # fmt: skip


def send(message: dict) -> None:
    server.stdin.write(json.dumps(message) + "\n")
    server.stdin.flush()


def answer(number: int) -> dict:
    while True:
        message = json.loads(server.stdout.readline())
        if message.get("id") == number:
            return message


t0 = time.monotonic()
send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18",
      "capabilities": {}, "clientInfo": {"name": "round2-check", "version": "0"}}})  # fmt: skip
init = answer(1)
send({"jsonrpc": "2.0", "method": "notifications/initialized"})
t1 = time.monotonic()
send({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": sys.argv[1],
      "arguments": json.loads(sys.argv[2])}})  # fmt: skip
reply = answer(2)
t2 = time.monotonic()
server.stdin.close()
server.wait(timeout=30)
text = reply["result"]["content"][0]["text"] if "result" in reply else json.dumps(reply)
print(json.dumps({"server": init["result"]["serverInfo"], "start_seconds": round(t1 - t0, 2),
                  "call_seconds": round(t2 - t1, 2), "is_error": reply.get("result", {}).get("isError"),
                  "reply_start": text[:600]}))  # fmt: skip
