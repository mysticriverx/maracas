#!/bin/bash
# Fetches the Silesia corpus (Deorowicz, 2003) into third_party/corpus/silesia/ and checks it against bench/corpus.sha256.
# Usage: bench/fetch_corpus.sh [--write-lock]   (--write-lock records the hashes on the first fetch; later runs must match)
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd); D=$ROOT/third_party/corpus; mkdir -p "$D"
URL=https://sun.aei.polsl.pl//~sdeor/corpus/silesia.zip
[ -f "$D/silesia.zip" ] || curl -fsSL --retry 3 -o "$D/silesia.zip" "$URL"
rm -rf "$D/silesia"; mkdir -p "$D/silesia"; (cd "$D/silesia" && unzip -q ../silesia.zip)
(cd "$D" && sha256sum silesia.zip silesia/* | sort -k2) > "$D/sums.txt"
if [ "${1:-}" = --write-lock ]; then { echo "# $URL"; cat "$D/sums.txt"; } > "$ROOT/bench/corpus.sha256"; fi
diff <(grep -v '^#' "$ROOT/bench/corpus.sha256") "$D/sums.txt" && echo "corpus OK: $(ls "$D/silesia" | wc -l) files, $(cat "$D"/silesia/* | wc -c) bytes"
