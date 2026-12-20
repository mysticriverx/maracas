#!/usr/bin/env python3
"""Make the public export (the release checklist): an ALLOWLIST of committed files from HEAD, scrubbed of host
paths, user and host names, into a scratch directory that is never pushed from here. The human creates the public
repo from it, with one fresh commit under the noreply identity.

  scripts/export_public.py --out DIR [--private-scrub FILE]   → DIR/ (the export) and results/security/export_manifest.json

The export has no git history. Then run: scripts/security_scan.py DIR --label export --public [...] (must be 0).
"""
import argparse
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ALLOW = [
    # the package, its packaging, the Action, the image and the workflows
    "LICENSE", "NOTICE", "SECURITY.md", "README.md", "pyproject.toml", "action.yml", "bin/maracas",
    "maracas/*.py", "maracas/backends/*.py", "maracas/policies/*.py", "tests/*.py",
    "maracas/decisions/*.py", "maracas/diff/*.py", "maracas/port/*.py", "maracas/port/prompts/*.md",
    # contract templates, and the LZ4 experiment's recorded decisions (M8)
    "templates/*", "templates/**/*", ".maracas/decisions/*.md",
    "docker/Dockerfile", "docker/.dockerignore", "docker/LICENSE-NOTICE",
    "ci/github/workflows/*.yml", "ci/github/dependabot.yml", "ci/github/CODEOWNERS",   # exported as .github/ (see RENAME)
    # the docs for users
    "docs/QUICKSTART.md", "docs/CONFIG.md", "docs/THREAT_MODEL.md", "docs/WRITING_CONTRACTS.md", "docs/SPEC.md", "docs/RELEASE_CHECKLIST.md",
    "docs/PORTING.md", "docs/DECISIONS.md", "docs/DIFF.md", "docs/LIMITS.md",
    # the examples: hello-contract, and the LZ4 experiment (its code lives at the root for now)
    "examples/hello-contract/*", "examples/hello-contract/**/*",
    "maracas.toml", "MODULE.bazel", ".bazelversion", ".bazelignore", ".gitignore",
    "spec/**/*", "spec/SPEC.lock", "lz4rt/**/*", "fuzz/**/*", "bench/**/*", "replay/**/*",
    # the scripts that produce the published numbers
    "scripts/bench.py", "scripts/fuzz_m3.py", "scripts/spec_vs_c.py", "scripts/spec_lock.sh", "scripts/cve_probe.sh",
    "scripts/cve_probe/*", "scripts/eob_probe.sh", "scripts/capdep_probe.sh", "scripts/m0_rattle_checks.sh",
    "scripts/m2_checks.sh", "scripts/gate_fixtures.py", "scripts/hello_contract.py", "scripts/scoreboard.py",
    "scripts/rebench.py", "scripts/repro_gotthrough.py", "scripts/m6_metrics.py", "scripts/charts.py",
    "scripts/check_content.py", "scripts/gap_profile.py", "scripts/two_sessions.py", "scripts/security_scan.py",
    "scripts/export_public.py", "scripts/spec_check/*", "scripts/spec_check/**/*",
    "scripts/templates_check.py", "scripts/port_selftest.py", "scripts/port_validate.py", "scripts/port_sandbox_setup.sh",
    # the agent loop (prompts attack only this gate; the sandbox-user setup stays private)
    "agents/run.py", "agents/agentbox.py", "agents/optimizer.md", "agents/optimizer_m5b.md", "agents/redteam.md",
    # curated results
    "results/bench_v0.json", "results/charts/*", "results/cve_replay.md", "results/cve_replay/*",
    "results/fuzz_m3.json", "results/fuzz_m5_final.json", "results/gate_fixtures.json", "results/m0_rattle.json",
    "results/m2_port.json", "results/metrics.json", "results/rebench_20261220.json", "results/spec_vs_c.json",
    "results/scoreboard_20261220.json", "results/scoreboard_20261220b.json", "results/run_20261220.jsonl",
    "results/run_20261220b.jsonl", "results/two_sessions_r33.json", "results/gap_r33.json",
    "results/hello_contract.json", "results/redteam05_repro/*", "results/redteam10_repro.json",
    "results/redteam12_repro.json", "results/recheck_r33.json",
    "results/diff/lz4_m3_seeds.json", "results/templates.json", "results/port_selftest.json", "results/port/*", "results/port/**/*", "results/receipts/*", "results/receipts/**/*", "results/security/scan_export.json",
]
# The private repo keeps the workflows at ci/github/, so they never run there (no Actions minutes, no Dependabot PRs) and a
# contents-only token can push them. The export puts them where GitHub reads them.
RENAME = [("ci/github/", ".github/")]
DENY = ["infra/*", ".claude/*", "results/host-setup.log", "results/infra_events.jsonl", "results/bootstrap.log",
        "results/env_host.json", "agents/sandbox_setup.sh", "**/*.agent.json", "**/transcript*", "third_party/*", "build/*"]

# Applied to results/ only (logs, receipts, measurements). Code and docs go out verbatim; the public scan catches leftovers.
SCRUB = [
    (re.compile(r"/home/[a-z_][a-z0-9_-]*/maracas/"), ""),       # repo-relative
    (re.compile(r"/home/[a-z_][a-z0-9_-]*/maracas\b"), "."),
    (re.compile(r"/home/maracas-(opt|red|port)/[^\s\"']*"), "<sandbox>"),
    (re.compile(r"/home/[a-z_][a-z0-9_-]*/"), "~/"),
    (re.compile(r"/tmp/maracas-[A-Za-z0-9_]+"), "<work>"),
    (re.compile(r"/tmp/claude-\d+/[^\s\"']*"), "<tmp>"),
    (re.compile(r"/tmp/hello-contract-[A-Za-z0-9_]+"), "<work>"),
    (re.compile(r"/tmp/(port-selftest|tpl|maracas-port|maracas-guard)-[A-Za-z0-9_-]+"), "<work>"),
    (re.compile(r"\bip-\d+-\d+-\d+-\d+(\.[a-z0-9.-]+)?\b"), "<host>"),
    (re.compile(r"\bubuntu@"), "user@"),
]
# More rules, about the build machine, come from --private-scrub: a file outside the repo, one `REGEX<TAB>REPLACEMENT` per line.


def match(path, pats):
    return any(fnmatch.fnmatchcase(path, p) for p in pats)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--private-scrub", help="file outside the repo: REGEX<TAB>REPLACEMENT per line, about the build machine")
    a = ap.parse_args()
    scrub = list(SCRUB)
    if a.private_scrub:
        for l in open(a.private_scrub).read().splitlines():
            if l.strip():
                rx, rep = l.split("\t", 1)
                scrub.append((re.compile(rx), rep))
    else:
        print("note: no --private-scrub; the build machine's details are not rewritten", file=sys.stderr)
    if os.path.exists(a.out):
        sys.exit(f"{a.out} exists; give a new directory")
    tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.split("\0")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()
    if subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, capture_output=True, text=True).stdout.strip():
        print("note: uncommitted changes are not exported (HEAD's blobs are)", file=sys.stderr)
    manifest = {"generated_by": "scripts/export_public.py", "from_commit": head, "files": {}, "left_out": []}
    for p in sorted(t for t in tracked if t):
        if match(p, DENY) or not match(p, ALLOW):
            manifest["left_out"].append(p)
            continue
        blob = subprocess.run(["git", "show", f"HEAD:{p}"], cwd=ROOT, check=True, capture_output=True).stdout
        out_path = p
        for a_, b_ in RENAME:
            if out_path.startswith(a_):
                out_path = b_ + out_path[len(a_):]
        dest = os.path.join(a.out, out_path)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        n = 0
        try:
            if not p.startswith("results/"):
                raise UnicodeDecodeError("utf-8", b"", 0, 1, "code and docs are exported verbatim")   # never rewrite code
            text = blob.decode("utf-8")
            for rx, rep in scrub:
                text, k = rx.subn(rep, text)
                n += k
            blob = text.encode("utf-8")
        except UnicodeDecodeError:
            pass
        with open(dest, "wb") as f:
            f.write(blob)
        mode = subprocess.run(["git", "ls-files", "-s", p], cwd=ROOT, capture_output=True, text=True).stdout.split()[0]
        if mode == "100755":
            os.chmod(dest, 0o755)
        manifest["files"][out_path] = {"sha256": hashlib.sha256(blob).hexdigest(), "scrubbed": n, "from": p}
    manifest["exported"] = len(manifest["files"])
    manifest["scrubbed_files"] = sum(1 for v in manifest["files"].values() if v["scrubbed"])
    os.makedirs(os.path.join(ROOT, "results/security"), exist_ok=True)
    with open(os.path.join(ROOT, "results/security/export_manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"exported {manifest['exported']} files ({manifest['scrubbed_files']} scrubbed), left out {len(manifest['left_out'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
