#!/bin/bash
# Usage: scripts/eob_probe.sh > results/eob_probe.txt
ROOT=$(cd "$(dirname "$0")/.." && pwd); OUT=$(mktemp -d)
for v in v1.9.3 v1.11.1; do L=$ROOT/third_party/lz4-$v/lib
  cc -O2 -I"$L" "$ROOT/scripts/cve_probe/eob.c" "$L/lz4.c" -o "$OUT/e-$v"; echo "== lz4 $v"; "$OUT/e-$v"; done
