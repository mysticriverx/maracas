#!/bin/bash
# Probes CVE-2021-3520 behavior: negative dstCapacity in LZ4_decompress_safe (0) and _partial (1), under ASan.
# Usage: scripts/cve_probe.sh > results/cve_probe.txt
set -u
ROOT=$(cd "$(dirname "$0")/.." && pwd); OUT=$(mktemp -d)
for v in v1.9.3 v1.11.1; do L=$ROOT/third_party/lz4-$v/lib
  ${CC:-cc} -g -O0 -fsanitize=address -I"$L" "$ROOT/scripts/cve_probe/probe.c" "$L/lz4.c" -o "$OUT/t-$v" || { echo "build failed for $v" >&2; exit 1; }
  for w in 0 1; do echo "== lz4 $v which=$w ($( [ $w = 0 ] && echo LZ4_decompress_safe || echo LZ4_decompress_safe_partial ), dstCapacity=-1)"
    "$OUT/t-$v" $w 2>&1 | grep -E 'ret=|ERROR|#[0-2] ' | sed "s#$ROOT/##g"; done; done
