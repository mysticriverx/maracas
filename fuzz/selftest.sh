#!/bin/bash
# The harness must catch a wrong decoder: against fuzz/selftest/fake_driver (C lz4, last byte flipped) it must report DIFFs.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd); L=$ROOT/third_party/lz4-v1.11.1/lib; W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
gcc -O2 -I"$L" "$ROOT/fuzz/selftest/fake_driver.c" "$L/liblz4.a" -o "$W/fake"
ls "$ROOT"/third_party/corpus/silesia/* > "$W/corpus.list"
"$ROOT/build/fuzz" 0 1 2000 "$W/fake" "$W" "$W/corpus.list" > "$W/out.json"
d=$(python3 -c "import json;print(json.load(open('$W/out.json'))['diffs'])")
echo "selftest: fake driver gave diffs=$d"; [ "$d" -gt 0 ]
