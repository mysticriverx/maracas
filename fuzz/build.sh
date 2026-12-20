#!/bin/bash
# Builds fuzz/fuzz against the pinned C lz4 (latest release, v1.11.1), and the proved driver. → build/fuzz, bazel-bin/fuzz/driver/driver
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd); L=$ROOT/third_party/lz4-v1.11.1/lib
mkdir -p "$ROOT/build"
gcc -O2 -g -Wall -Wno-unused-result -I"$L" "$ROOT/fuzz/fuzz.c" "$L/liblz4.a" -o "$ROOT/build/fuzz"
[ "${HARNESS_ONLY:-}" = 1 ] || (cd "$ROOT" && bazel build //fuzz/driver:driver >/dev/null 2>&1) || { echo "driver did not prove" >&2; exit 1; }
