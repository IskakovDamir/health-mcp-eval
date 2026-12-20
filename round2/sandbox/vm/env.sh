# Shared settings; sourced by vm.sh. Everything that grows lives on the APFS image of the external drive.
R2_BASE="${R2_BASE:-/Volumes/healthdev}"
R2_VM="${R2_VM:-round2}"
export LIMA_HOME="$R2_BASE/lima"
# Lima's download cache is $HOME/Library/Caches/lima, so limactl gets a home folder of its own on the image.
export R2_LIMACTL_HOME="$R2_BASE/lh"
export TMPDIR="$R2_BASE/tmp"
limactl_() { HOME="$R2_LIMACTL_HOME" command limactl --tty=false "$@"; }
