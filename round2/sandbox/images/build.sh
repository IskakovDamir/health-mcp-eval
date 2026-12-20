#!/bin/bash
# Build the two images inside the machine. The machine mounts no Mac folder, so the context goes in through a pipe.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/../vm/env.sh"
. "$HERE/versions.env"
guest() { limactl_ shell --workdir / "$R2_VM" "$@"; }
grep -q "^who-europe-mcp==$WHO_EUROPE_MCP_VERSION " "$HERE/servers/requirements.txt" \
  || { echo "requirements.txt holds another server version; run images/lock.sh" >&2; exit 1; }
COPYFILE_DISABLE=1 tar -C "$HERE" -cf - base servers | guest sudo sh -c '
  rm -rf /var/lib/round2/build && mkdir -p /var/lib/round2/build && tar -xf - -C /var/lib/round2/build --no-same-owner'
build() { guest sudo nerdctl build --progress plain "$@"; }
build --tag round2-base:current --build-arg "PYTHON_IMAGE=$PYTHON_IMAGE" --build-arg "NODE_IMAGE=$NODE_IMAGE" \
  --build-arg "CLAUDE_CODE_VERSION=$CLAUDE_CODE_VERSION" /var/lib/round2/build/base
build --tag round2-servers:current --build-arg BASE=round2-base:current \
  --build-arg "WHO_EUROPE_MCP_VERSION=$WHO_EUROPE_MCP_VERSION" /var/lib/round2/build/servers
guest sudo nerdctl images
