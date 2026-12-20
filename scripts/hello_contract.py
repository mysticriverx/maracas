#!/usr/bin/env python3
"""examples/hello-contract end to end, as a user would have it: copy it into a fresh git repo, lock the spec, commit, make one
passing and four failing branches, and gate each with `maracas check` from cold. → results/hello_contract.json (+ receipts).

Usage: scripts/hello_contract.py [--rattle-dir third_party] [--out results/hello_contract.json]
"""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.join(ROOT, "examples/hello-contract")
IMPL = "clamp/src/lib.rt"
UPPER = "    } else if x > hi {\n        hi\n"

# name, files to change {path: (old, new)}, expected verdict, check that must decide it
BRANCHES = [
    ("pass-reorder", {IMPL: ("    if x < lo {\n        lo\n    } else if x > hi {\n        hi\n    } else {",
                             "    if x > hi {\n        hi\n    } else if x < lo {\n        lo\n    } else {")}, "ACCEPT", None),
    ("behavior-change", {IMPL: (UPPER, "")}, "REJECT", "proof"),       # forgets the upper bound: the `above` clause fails
    ("spec-edit", {"spec/api/src/lib.rt": ("    ensures above { hi < x → result ≡ hi }\n", ""),
                   IMPL: (UPPER, "")}, "REJECT", "spec_lock"),        # the same bug, with the contract weakened to let it pass
    ("unproved-build", {"clamp/BUILD.bazel": ('rattle_library(name = "clamp")', 'rattle_library(name = "clamp", proved = False)'),
                        IMPL: (UPPER, "")}, "REJECT", "paths"),
    ("unproved-unsafe", {IMPL: ("        x\n    }\n}", "        unsafe { x }\n    }\n}")}, "REJECT", "paths"),
]


def sh(*a, cwd, **k):
    return subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True, **k).stdout


def edit(repo, changes):
    for path, (old, new) in changes.items():
        p = os.path.join(repo, path)
        s = open(p).read()
        assert s.count(old) == 1, (path, old)
        open(p, "w").write(s.replace(old, new))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rattle-dir", default=os.path.join(ROOT, "third_party"), help="holds rattle/ (a Rattle checkout)")
    ap.add_argument("--out", default="results/hello_contract.json")
    a = ap.parse_args()
    work = tempfile.mkdtemp(prefix="hello-contract-")
    repo = os.path.join(work, "repo")
    shutil.copytree(EX, repo)
    os.symlink(os.path.realpath(a.rattle_dir), os.path.join(repo, "third_party"))
    env = dict(os.environ, PYTHONPATH=ROOT, GIT_AUTHOR_NAME="example", GIT_AUTHOR_EMAIL="example@example.invalid",
               GIT_COMMITTER_NAME="example", GIT_COMMITTER_EMAIL="example@example.invalid")
    maracas = [sys.executable, "-m", "maracas"]
    sh("git", "init", "-q", "-b", "main", cwd=repo)
    print(sh(*maracas, "lock", cwd=repo, env=env), end="")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-qm", "hello-contract: contract, lock and implementation", cwd=repo, env=env)
    for name, changes, _, _ in BRANCHES:
        sh("git", "checkout", "-q", "-b", name, "main", cwd=repo)
        edit(repo, changes)
        sh("git", "commit", "-qam", name, cwd=repo, env=env)
        sh("git", "checkout", "-q", "main", cwd=repo)
    receipts = os.path.join(ROOT, "results/receipts/hello_contract")
    os.makedirs(receipts, exist_ok=True)
    rows = []
    for name, _, want, at in BRANCHES:
        t = time.time()
        r = subprocess.run([*maracas, "check", name, "--id", f"hello-{name}", "--receipts", receipts], cwd=repo, env=env,
                           capture_output=True, text=True)
        wall = round(time.time() - t, 1)
        rec = json.load(open(os.path.join(receipts, f"hello-{name}.json")))
        failed = next((c["name"] for c in rec["checks"] if c["pass"] is False), None)
        ok = rec["verdict"] == want and failed == at and (r.returncode == 0) == (want == "ACCEPT")
        rows.append({"branch": name, "expected": want, "expected_at": at, "verdict": rec["verdict"], "failed_at": failed,
                     "exit": r.returncode, "wall_seconds": wall, "proof_seconds": rec["proof_seconds"], "ok": ok,
                     "reason": rec["reject_reason"]})
        print(json.dumps(rows[-1]))
    out = {"script": "scripts/hello_contract.py", "example": "examples/hello-contract",
           "gate_commit": sh("git", "rev-parse", "HEAD", cwd=ROOT).strip(),
           "rattle_commit": sh("git", "rev-parse", "HEAD", cwd=os.path.join(a.rattle_dir, "rattle")).strip(),
           "cpus": os.cpu_count(), "machine": platform.machine(), "branches": rows,
           "behaved": sum(r["ok"] for r in rows), "total": len(rows),
           "accept_wall_seconds": next(r["wall_seconds"] for r in rows if r["expected"] == "ACCEPT"),
           "all_wall_seconds": round(sum(r["wall_seconds"] for r in rows), 1)}
    with open(os.path.join(ROOT, a.out), "w") as f:
        json.dump(out, f, indent=2)
    subprocess.run(["chmod", "-R", "u+w", work], capture_output=True)
    shutil.rmtree(work, ignore_errors=True)
    print(f"{out['behaved']}/{out['total']} behaved; accept {out['accept_wall_seconds']} s")
    return 0 if out["behaved"] == out["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
