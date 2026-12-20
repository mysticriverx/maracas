#!/usr/bin/env python3
"""Prove every contract template from cold, as a user would get it: copy templates/NAME into a fresh git repo, link the Rattle
checkout, `bazel build //spec/api //driver` with a fresh output base (exit 0 = proved), then plant a false trap refutation (the contract
accepting the trap) and check that the build fails. → results/templates.json

Usage: scripts/templates_check.py [--rattle-dir third_party] [--only NAME] [--out results/templates.json]"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# a false statement for each: the contract says the trap's answer is right
PLANT = {
    "validator": ("pub always_false : ¬ (Validates [] false)", "pub always_false : ¬ (Validates [] true)"),
    "pure": ("pub identity : ¬ (Computes 5 1 3 5)", "pub identity : ¬ (Computes 5 1 3 3)"),
    "parser": ("pub last_digit : ¬ (Parses [ 49, 50 ] (some 2))", "pub last_digit : ¬ (Parses [ 49, 50 ] (some 12))"),
    "decoder": ("pub swapped : ¬ (Decodes [ 54, 49 ] [ 22 ] (Ok 1))", "pub swapped : ¬ (Decodes [ 54, 49 ] [ 97 ] (Ok 1))"),
    "roundtrip": ("pub enc_swapped : ¬ (Encodes [ 31 ] [ 102, 49 ])", "pub enc_swapped : ¬ (Encodes [ 31 ] [ 49, 102 ])"),
}
CONTRACT = "spec/format/proofs/Contract.antt"


def build(repo):
    ob = tempfile.mkdtemp(prefix="tpl-ob-")
    t0 = time.time()
    r = subprocess.run(["bazel", f"--output_base={ob}", "build", "//spec/api", "//driver"], cwd=repo, capture_output=True, text=True)
    secs = round(time.time() - t0, 1)
    subprocess.run(["bazel", f"--output_base={ob}", "shutdown"], cwd=repo, capture_output=True)
    subprocess.run(["chmod", "-R", "u+w", ob], capture_output=True)
    shutil.rmtree(ob, ignore_errors=True)
    errs = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith("error")]
    return r.returncode, secs, errs[:3]


def lines(d, sub):
    n = 0
    for base, _, fs in os.walk(os.path.join(d, sub)):
        for f in fs:
            if f.endswith((".antt", ".rt")):
                n += sum(1 for _ in open(os.path.join(base, f)))
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rattle-dir", default=os.path.join(ROOT, "third_party"))
    ap.add_argument("--only", action="append")
    ap.add_argument("--out", default=os.path.join(ROOT, "results/templates.json"))
    a = ap.parse_args()
    names = a.only or sorted(PLANT)
    rattle = subprocess.run(["git", "-C", os.path.join(a.rattle_dir, "rattle"), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    rep = {"generated_by": "scripts/templates_check.py", "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "rattle_commit": rattle, "nproc": os.cpu_count(), "templates": {}}
    ok_all = True
    for n in names:
        work = tempfile.mkdtemp(prefix=f"tpl-{n}-")
        repo = os.path.join(work, n)
        shutil.copytree(os.path.join(ROOT, "templates", n), repo, ignore=shutil.ignore_patterns("third_party", "bazel-*"))
        os.symlink(os.path.realpath(a.rattle_dir), os.path.join(repo, "third_party"))
        code, secs, errs = build(repo)
        p = os.path.join(repo, CONTRACT)
        s = open(p).read()
        old, new = PLANT[n]
        assert s.count(old) == 1, (n, old)
        open(p, "w").write(s.replace(old, new))
        pcode, psecs, perrs = build(repo)
        r = {"proved": code == 0, "cold_seconds": secs, "errors": errs, "planted_false_refutation_rejected": pcode != 0,
             "planted_seconds": psecs, "planted_errors": perrs[:1],
             "lines": {"spec": lines(repo, "spec"), "worked": lines(repo, "worked")},
             "theorems": [l.split(":")[0].split()[1] for l in s.splitlines() if l.startswith("pub ") and ":" in l]}
        rep["templates"][n] = r
        ok_all &= r["proved"] and r["planted_false_refutation_rejected"]
        print(f"{n}: proved={r['proved']} ({secs} s cold), planted false refutation rejected={r['planted_false_refutation_rejected']}", flush=True)
        shutil.rmtree(work, ignore_errors=True)
    rep["all_ok"] = ok_all
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(rep, open(a.out, "w"), indent=2)
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
