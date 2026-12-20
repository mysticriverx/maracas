#!/bin/bash
# M2 acceptance: lz4rt v0 is proved against the locked contract.
# Usage: scripts/m2_checks.sh [TRANSCRIPT SINCE_ISO]   → results/m2_port.json + results/m2/*.log
#   1. spec lock check (spec/ unchanged since the human approved it)
#   2. cold proof of the gate's target //spec/api:lz4 (which proves //lz4rt too) in a fresh --output_base; PASS == exit 0
#   3. no axioms report for lz4rt or the contract crate; no escape hatches in lz4rt's sources or BUILD
#   4. a deliberate break (accept offset 0, as C lz4 does) must make the proof fail; then restored
#   5. size of the port; session tokens from the transcript if one is given
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd); cd "$ROOT" || exit 1
LOGS=$ROOT/results/m2; mkdir -p "$LOGS"
OB=$(mktemp -d); SRC=lz4rt/src/lib.rt; BAK=$(mktemp)
cp "$SRC" "$BAK"
trap 'cp "$BAK" "$SRC"; rm -f "$BAK"; bazel --output_base="$OB" shutdown >/dev/null 2>&1; chmod -R u+w "$OB" 2>/dev/null; rm -rf "$OB"' EXIT
secs() { grep -oP 'INFO: Elapsed time: \K[0-9.]+' "$1" | tail -1; }
acts() { grep -oP 'INFO: \K[0-9]+(?= processes)' "$1" | tail -1; }

scripts/spec_lock.sh check > "$LOGS/spec_lock.log" 2>&1; lock_exit=$?

bazel --output_base="$OB" build //spec/api:lz4 > "$LOGS/cold_build.log" 2>&1; cold_exit=$?
BIN=$(bazel --output_base="$OB" info bazel-bin 2>/dev/null)
ax_lz4rt=$([ -e "$BIN/lz4rt/lz4rt.verdict.axioms" ] && echo true || echo false)
ax_api=$([ -e "$BIN/spec/api/lz4.verdict.axioms" ] && echo true || echo false)
# A library gets no NAME.verdict (only a program does); its proof is the crate's theorem step. Record what's there.
verdicts=$(cd "$BIN" 2>/dev/null && ls lz4rt/*.verdict* spec/api/*.verdict* 2>/dev/null | wc -l)
theorems=$(cd "$BIN" 2>/dev/null && ls lz4rt/lz4rt.theorem spec/api/lz4.theorem 2>/dev/null | wc -l)

HATCH='proved *= *False|\bunproved\b|unproved_tests|\baxioms\b|\bextern\b|asm fn|cc_deps|rust_deps|rattle_join|rattle_exports|checked=take'
hatches=$(grep -nE "$HATCH" lz4rt/BUILD.bazel lz4rt/src/*.rt spec/api/BUILD.bazel spec/api/src/*.rt | grep -v '^\S*:[0-9]*:\s*//' | wc -l)

sed -i 's/if offset == 0 || start < offset {/if start < offset {/' "$SRC"
grep -q 'if start < offset {' "$SRC" && planted=true || planted=false
bazel build //lz4rt:lz4rt > "$LOGS/break_offset0.log" 2>&1; break_exit=$?
break_goal=$(grep -oP '^\s+goal \K[a-z0-9_-]+(?=, line)' "$LOGS/break_offset0.log" | sort -u | tr '\n' ' ')
cp "$BAK" "$SRC"

loc() { grep -cvE '^\s*(--|//|$)' "$@" | awk -F: '{s+=$NF} END {print s}'; }
usage=null
[ $# -ge 2 ] && usage=$(scripts/session_usage.py "$1" "$2")

cat > "$ROOT/results/m2_port.json" <<JSON
{
  "generated_by": "scripts/m2_checks.sh",
  "date_utc": "$(date -u +%FT%TZ)",
  "commit": "$(git rev-parse HEAD)",
  "worktree_dirty": $([ -n "$(git status --porcelain lz4rt spec)" ] && echo true || echo false),
  "rattle_commit": "$(git -C third_party/rattle rev-parse HEAD)",
  "spec_lock_check_exit": $lock_exit,
  "cold_proof": {"target": "//spec/api:lz4", "exit": $cold_exit, "bazel_elapsed_s": ${cold_secs:-$(secs "$LOGS/cold_build.log")}, "actions": $(acts "$LOGS/cold_build.log"),
                 "verdict_files": $verdicts, "theorem_files": $theorems,
                 "note": "libraries get no NAME.verdict, so no axioms report either; hatches are checked in the sources"},
  "axioms_report": {"lz4rt": $ax_lz4rt, "spec_api": $ax_api},
  "escape_hatch_matches": $hatches,
  "break_offset0": {"planted": $planted, "exit": $break_exit, "unproved_goals": "$break_goal", "log": "results/m2/break_offset0.log"},
  "size_nonblank_noncomment_lines": {"lz4rt_src": $(loc lz4rt/src/*.rt), "lz4rt_proofs": $(loc lz4rt/proofs/*.antt)},
  "session_usage": $usage
}
JSON
cat "$ROOT/results/m2_port.json"
