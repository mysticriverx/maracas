#!/bin/bash
# Usage: scripts/spec_lock.sh write   → spec/SPEC.lock (sha256 of every file in spec/ but the lock). Only with the human's approval.
#        scripts/spec_lock.sh check   → exit 0 iff spec/ matches spec/SPEC.lock exactly (no file added, removed or changed). The gate runs this.
set -euo pipefail
cd "$(dirname "$0")/.."
list() { find spec -type f ! -name SPEC.lock -print0 | LC_ALL=C sort -z | xargs -0 sha256sum; }
case "${1:-}" in
  write) list > spec/SPEC.lock; cat spec/SPEC.lock ;;
  check) diff <(list) spec/SPEC.lock && echo "spec/ matches spec/SPEC.lock" ;;
  *) echo "usage: $0 write|check" >&2; exit 2 ;;
esac
