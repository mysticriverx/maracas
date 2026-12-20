#!/bin/bash
# The sandbox for `maracas port` (docs/PORTING.md step 5). Run as the user who runs `maracas port`; uses sudo. Idempotent.
#   user maracas-port: no sudo, no groups, home 750, no git/GitHub/cloud credentials, cannot read your home (must be 750)
#   no network for maracas-port (iptables/ip6tables owner match; not persistent: run again after a reboot)
#   /opt/maracas/third_party/rattle: a read-only copy of your Rattle checkout; /opt/maracas/bin/bazel
#   maracas-port's Bazel repository cache is seeded from yours, so it builds offline with the templates' lockfile
# Usage: scripts/port_sandbox_setup.sh RATTLE_PARENT     (the directory that holds rattle/, as for `maracas port --rattle`)
set -euo pipefail
R=${1:?usage: $0 RATTLE_PARENT (the directory that holds rattle/)}
[ -d "$R/rattle/rattle" ] || { echo "$R/rattle is not a Rattle checkout" >&2; exit 1; }
U=maracas-port
[ "$(stat -c %a "$HOME")" = 750 ] || [ "$(stat -c %a "$HOME")" = 700 ] || { echo "$HOME must be mode 750 or 700" >&2; exit 1; }
id "$U" >/dev/null 2>&1 || sudo useradd -m -s /bin/bash -U "$U"
sudo chmod 750 "/home/$U"
sudo -u "$U" mkdir -p "/home/$U/.cache" "/home/$U/tmp" "/home/$U/work"
[ ! -d "$HOME/.cache/bazelisk" ] || { sudo rsync -a --delete "$HOME/.cache/bazelisk/" "/home/$U/.cache/bazelisk/"; }
CACHE="$HOME/.cache/bazel/_bazel_$(id -un)/cache/repos/v1"
[ -d "$CACHE" ] || { echo "no Bazel repository cache at $CACHE: build a template once first (docs/PORTING.md step 4)" >&2; exit 1; }
sudo rsync -a --delete "$CACHE/" "/home/$U/.cache/bazel-repo/"
sudo chown -R "$U:$U" "/home/$U/.cache"
echo "common --repository_cache=/home/$U/.cache/bazel-repo" | sudo -u "$U" tee "/home/$U/.bazelrc" >/dev/null
sudo mkdir -p /opt/maracas/third_party /opt/maracas/bin
sudo rsync -a --delete "$R/rattle/" /opt/maracas/third_party/rattle/
sudo ln -sf "$(command -v bazel)" /opt/maracas/bin/bazel
sudo chown -R root:root /opt/maracas
sudo chmod -R a+rX,go-w,u-w /opt/maracas
for ipt in iptables ip6tables; do
  sudo $ipt -C OUTPUT -m owner --uid-owner "$U" ! -o lo -j REJECT 2>/dev/null ||
    sudo $ipt -I OUTPUT 1 -m owner --uid-owner "$U" ! -o lo -j REJECT
done
! sudo -u "$U" test -r "$HOME/.claude/.credentials.json" || { echo "$U can read your Claude credentials" >&2; exit 1; }
! sudo -u "$U" ls "$HOME" >/dev/null 2>&1 || { echo "$U can list $HOME" >&2; exit 1; }
! sudo -u "$U" timeout 5 bash -c 'exec 3<>/dev/tcp/1.1.1.1/443' 2>/dev/null || { echo "$U has network" >&2; exit 1; }
echo "sandbox $U ready: no network, no access to $HOME; Rattle at /opt/maracas/third_party/rattle ($(git -C "$R/rattle" rev-parse --short HEAD 2>/dev/null || echo '?'))"
