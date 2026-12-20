#!/bin/bash
# M0 closing checks on the x86 host, after the Rattle bootstrap.
# Usage: scripts/m0_rattle_checks.sh            → results/m0_rattle.json + results/m0/*.log
# Runs from third_party/rattle/rattle (pinned). Leaves the Rattle tree as it found it.
#   1. bootstrap facts, parsed from results/bootstrap.log
#   2. hello-world: `echo hello | bazel run //tests/programs/cat`
#   3. axioms report presence for cat (a program with no `axioms` attr)
#   4. deliberate proof breaks on a scratch copy of cat (buffer 4096 → 8192), with and without patching the proof
#   5. proof timing: cold (fresh --output_base, nothing cached) and warm (one changed crate, deps cached)
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
R=$ROOT/third_party/rattle/rattle
LOGS=$ROOT/results/m0; mkdir -p "$LOGS"
SCRATCH=$(mktemp -d); trap 'chmod -R u+w "$SCRATCH" 2>/dev/null; rm -rf "$SCRATCH" "$R/tests/programs/m0_broken"' EXIT
cd "$R" || exit 1
[ -x build/rattle ] || { echo "no build/rattle; run the bootstrap first" >&2; exit 1; }

secs() { grep -oP 'INFO: Elapsed time: \K[0-9.]+' "$1" | tail -1; }
acts() { grep -oP 'INFO: \K[0-9]+(?= processes)' "$1" | tail -1; }

# 1. bootstrap
B=$ROOT/results/bootstrap.log
b_exit=$(grep -oP '^# exit \K[0-9]+' "$B" | tail -1)
b_wall=$(grep -oP 'Elapsed \(wall clock\) time \(h:mm:ss or m:ss\): \K\S+' "$B" | tail -1)
b_rss=$(grep -oP 'Maximum resident set size \(kbytes\): \K[0-9]+' "$B" | tail -1)
b_equal=$(grep -q '^Stages 4 and 5 are equal' "$B" && echo true || echo false)
b_sha=$(sha256sum build/rattle | cut -d' ' -f1)

# 2. hello-world (also warms the shared output base)
echo hello | bazel run //tests/programs/cat > "$LOGS/hello.log" 2>&1; h_exit=$?
h_out=$(tail -1 "$LOGS/hello.log")

# 3. axioms report for cat
ax=bazel-bin/tests/programs/cat/cat.verdict.axioms
[ -e "$ax" ] && ax_present=true || ax_present=false
# 3b. a program that declares axioms (upstream test): capture its real report
bazel build //tests/programs/assuming:assuming > "$LOGS/axioms_build.log" 2>&1; a_exit=$?
A=bazel-bin/tests/programs/assuming/assuming.verdict.axioms
cp "$A" "$LOGS/assuming.verdict.axioms" 2>/dev/null
a_lines=$( [ -e "$A" ] && grep -c . "$A" || echo null)

# 4. deliberate breaks
P=tests/programs/m0_broken
rm -rf "$P"; cp -r tests/programs/cat "$P"; rm -rf "$P/vectored"
sed -i 's/name = "cat"/name = "m0_broken"/; s/optimize_too = True/optimize_too = False/' "$P/BUILD.bazel"
grep -rl 'Rattle\.cat' "$P" | xargs sed -i 's/Rattle\.cat\b/Rattle.m0_broken/g'
sed -i 's/\[0; 4096\]/[0; 8192]/' "$P/src/main.rt"
bazel build //$P:m0_broken > "$LOGS/break_code.log" 2>&1; k1_exit=$?
sed -i 's/length-replicate 4096 0/length-replicate 8192 0/' "$P/proofs/Lib.antt"
bazel build //$P:m0_broken > "$LOGS/break_code_and_proof.log" 2>&1; k2_exit=$?
[ -e bazel-bin/$P/m0_broken ] && k_exe=true || k_exe=false
k_left=$(ls bazel-bin/$P 2>/dev/null | tr '\n' ' ')

# 5b. warm: undo the break, re-prove only this crate
sed -i 's/\[0; 8192\]/[0; 4096]/' "$P/src/main.rt"
sed -i 's/length-replicate 8192 0/length-replicate 4096 0/' "$P/proofs/Lib.antt"
bazel build //$P:m0_broken > "$LOGS/timing_warm.log" 2>&1; w_exit=$?
# 5a. cold: fresh output base, so core/std/cat are all proved from nothing
bazel --output_base="$SCRATCH/ob" build //tests/programs/cat:cat > "$LOGS/timing_cold.log" 2>&1; c_exit=$?
bazel --output_base="$SCRATCH/ob" shutdown >/dev/null 2>&1

cat > "$ROOT/results/m0_rattle.json" <<EOF
{
  "generated_by": "scripts/m0_rattle_checks.sh",
  "date_utc": "$(date -u +%FT%TZ)",
  "rattle_commit": "$(git rev-parse HEAD)",
  "bazel_version": "$(bazel --version | head -1)",
  "nproc": $(nproc),
  "bootstrap": {"exit": ${b_exit:-null}, "wall": "$b_wall", "max_rss_kb": ${b_rss:-null},
                "stages_4_5_equal": $b_equal, "rattle_sha256": "$b_sha"},
  "hello": {"exit": $h_exit, "last_line": "$h_out", "bazel_elapsed_s": $(secs "$LOGS/hello.log")},
  "axioms_report_present_for_cat": $ax_present,
  "axioms_example": {"target": "//tests/programs/assuming:assuming", "exit": $a_exit, "report_lines": $a_lines,
                     "report_copy": "results/m0/assuming.verdict.axioms"},
  "break": {"code_only_exit": $k1_exit, "code_and_proof_exit": $k2_exit,
            "executable_after_failure": $k_exe, "outputs_left_after_failure": "$k_left"},
  "timing": {"cold_exit": $c_exit, "cold_bazel_elapsed_s": $(secs "$LOGS/timing_cold.log"), "cold_actions": $(acts "$LOGS/timing_cold.log"),
             "warm_exit": $w_exit, "warm_bazel_elapsed_s": $(secs "$LOGS/timing_warm.log"), "warm_actions": $(acts "$LOGS/timing_warm.log")}
}
EOF
cat "$ROOT/results/m0_rattle.json"
