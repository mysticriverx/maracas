#!/bin/bash
# Usage: scripts/capdep_probe.sh > results/capdep_probe.txt
# Does C lz4's accept/reject depend on dstCapacity beyond "fits", and what does offset 0 do? (M1 spec input; see the .c header.)
ROOT=$(cd "$(dirname "$0")/.." && pwd); OUT=$(mktemp -d); trap 'rm -rf "$OUT"' EXIT
for v in v1.9.3 v1.11.1; do L=$ROOT/third_party/lz4-$v/lib
  cc -O2 -fsanitize=address -I"$L" "$ROOT/scripts/cve_probe/capdep.c" "$L/lz4.c" -o "$OUT/c-$v" || exit 1
  echo "== lz4 $v ($(cc --version | head -1))"; "$OUT/c-$v" 2>&1; done
