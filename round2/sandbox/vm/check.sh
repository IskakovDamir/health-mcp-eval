#!/bin/bash
# Is the machine what README.md says it is? Called by vm/vm.sh check.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/env.sh"
guest() { limactl_ shell --workdir / "$R2_VM" "$@"; }
failed=0
expect() { # text, command that must succeed
  local text="$1"; shift
  if "$@" >/dev/null 2>&1; then echo "ok    $text"; else echo "FAIL  $text"; failed=1; fi
}
expect "the user of the machine is evaluser" guest sh -c '[ "$(id -un)" = evaluser ]'
expect "no folder of the Mac is mounted" guest sh -c '! mount | grep -Eq "virtiofs|9p|fuse.sshfs"'
expect "no /Users folder in the machine" guest sh -c '[ ! -e /Users ]'
expect "the Mac user's name is not in the machine's accounts" guest sh -c "! getent passwd | grep -qi '$(id -un)'"
expect "the network rules are loaded" guest sudo sh -c 'nft list table inet r2guard && nft list table bridge r2guard'
expect "the network rules load at boot" guest systemctl is-enabled r2guard.service
expect "the key file, if present, is readable by root only" guest sudo sh -c '
  [ ! -e /etc/round2/claude.env ] || [ "$(stat -c "%u %a" /etc/round2/claude.env)" = "0 600" ]'
lan="$(ipconfig getifaddr "$(route -n get default | awk '/interface:/ {print $2}')")"
router="$(route -n get default | awk '/gateway:/ {print $2}')"
if guest sudo nerdctl image inspect round2-base:current >/dev/null 2>&1; then
  python3 "$HERE/isolation.py" "$lan" "$router" || failed=1
else
  echo "skip  isolation test: no image yet (vm/vm.sh build)"
fi
exit "$failed"
