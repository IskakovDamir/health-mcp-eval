#!/bin/bash
# Pin every Python package of both images with its hashes. Run it after a change in versions.env or requirements.in.
set -euo pipefail
cd "$(dirname "$0")"
. ./versions.env
export UV_CACHE_DIR="${UV_CACHE_DIR:-/Volumes/healthdev/cache/uv}"
compile() {
  uv pip compile --quiet --no-header --generate-hashes --python-version 3.12 \
    --python-platform aarch64-unknown-linux-gnu "$@"
}
compile base/requirements.in -o base/requirements.txt
echo "who-europe-mcp==$WHO_EUROPE_MCP_VERSION" | compile - -o servers/requirements.txt
