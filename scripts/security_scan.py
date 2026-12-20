#!/usr/bin/env python3
"""Release-gate scans (the release checklist) over a directory, and over its git history if it is a repo.

  scripts/security_scan.py DIR --label L [--gitleaks BIN] [--trufflehog BIN] [--private-patterns FILE] [--public]
  → results/security/scan_L.json (counts and redacted locations; never the matched secret)

- gitleaks (history of all branches if DIR is a repo, plus the files) and TruffleHog (--no-verification: a found
  credential is never sent anywhere), both with redacted output.
- Grep patterns: cloud keys and ARNs, instance IDs, IPs, cloud host names, Anthropic/GitHub tokens, Authorization
  headers, private keys, email addresses other than noreply ones, absolute home paths.
- --public adds what must not appear in a public export: user names in paths, and any line matching --private-patterns.
  That file holds what would identify the people and the build machine (names, emails, host details), one regex per
  line. Keep it outside the repo, so the patterns themselves are never committed.
Exit 0 iff every count is 0.
"""
import argparse
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PATTERNS = {
    "aws_key_id": r"\b(AKIA|ASIA)[0-9A-Z]{16}\b",
    "aws_arn": r"\barn:aws[a-z-]*:",
    "aws_account_id": r"(?<![0-9a-f])[0-9]{12}(?![0-9a-f])(?=.*(account|arn|aws|iam|owner))",
    "aws_instance_id": r"\b(i|vol|snap|ami|sg|subnet|vpc|eni)-[0-9a-f]{8,17}\b",
    "ipv4": r"\b(?!127\.0\.0\.1\b)(?!0\.0\.0\.0\b)(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}\b",
    "ipv6": r"\b(?:[0-9a-f]{1,4}:){7}[0-9a-f]{1,4}\b",
    "cloud_hostname": r"\b[a-z0-9.-]*\.(compute|ec2)\.(internal|amazonaws\.com)\b|\bip-\d+-\d+-\d+-\d+\b",
    "anthropic_key": r"\bsk-ant-[A-Za-z0-9_-]{10,}",
    "github_token": r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}",
    "authorization_header": r"(?i)\bauthorization:\s*(bearer|token|basic)\s+[A-Za-z0-9._~+/=-]{12,}",
    "private_key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "email": r"\b[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com\b)(?!anthropic\.com\b)(?!example\.(invalid|com|org)\b)(?![A-Za-z0-9.-]*\.invalid\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
}
PUBLIC_PATTERNS = {
    "home_path": r"/home/(?!builder/|maracas/|runner/)[a-z_][a-z0-9_-]*/|/Users/[A-Za-z0-9._-]+/",   # image and runner users are fine
    "username_ubuntu": r"\bubuntu@|~ubuntu\b",
}
# Ordinary text these patterns hit that is no secret: version numbers that look like IPs, ids that look like instances.
ALLOW = [r"\b\d+\.\d+\.\d+\.\d+\b(?=.*(version|v\d|lz4|rustc|gcc|python|bazel))", r"\bsha256:", r"git@github\.com",
         r"bcr\.bazel\.build/modules/",   # Bazel registry module versions (a.b.c.d)
         r"/dev/tcp/1\.1\.1\.1/"]          # the public resolver the sandbox's no-network check tries to reach

PATTERN_FILES = {"scripts/security_scan.py", "scripts/export_public.py", ".github/workflows/toolchain-image.yml", "ci/github/workflows/toolchain-image.yml"}   # excluded from the public-only patterns, and listed in each report
SKIP_DIRS = {".git", "third_party", "build", "bazel-bin", "bazel-out", "bazel-testlogs", "node_modules"}


def files(top):
    for d, dirs, fs in os.walk(top):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith("bazel-")]
        for f in fs:
            p = os.path.join(d, f)
            if not os.path.islink(p) and os.path.getsize(p) < 50_000_000:
                yield p


def grep(top, pats):
    hits = {k: [] for k in pats}
    rx = {k: re.compile(v) for k, v in pats.items()}
    allow = [re.compile(a, re.I) for a in ALLOW]
    for p in files(top):
        try:
            text = open(p, encoding="utf-8").read()
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for k, r in rx.items():
                m = r.search(line)
                if (k in PUBLIC_PATTERNS or k.startswith("private_")) and os.path.relpath(p, top) in PATTERN_FILES:
                    continue   # the scanners' own pattern lists
                if m and not any(a.search(line) for a in allow if k in ("ipv4", "aws_instance_id")):
                    hits[k].append(f"{os.path.relpath(p, top)}:{n}")
    return hits


def run_tools(top, label, gitleaks, trufflehog, out_dir):
    res = {}
    is_repo = os.path.isdir(os.path.join(top, ".git"))
    if gitleaks:
        rep = os.path.join(out_dir, f"gitleaks_{label}.json")
        mode = ["git", "--log-opts=--all"] if is_repo else ["dir"]
        r = subprocess.run([gitleaks, *mode, "--redact", "--no-banner", "--report-format", "json", "--report-path", rep, top],
                           capture_output=True, text=True)
        found = json.load(open(rep)) if os.path.exists(rep) else None
        res["gitleaks"] = {"exit": r.returncode, "findings": None if found is None else len(found), "mode": mode[0],
                           "locations": [f"{f.get('File')}:{f.get('StartLine')} {f.get('RuleID')}" for f in (found or [])][:50]}
        if is_repo:   # the files too, not only history
            rep2 = os.path.join(out_dir, f"gitleaks_{label}_files.json")
            subprocess.run([gitleaks, "dir", "--redact", "--no-banner", "--report-format", "json", "--report-path", rep2, top],
                           capture_output=True, text=True)
            f2 = json.load(open(rep2)) if os.path.exists(rep2) else []
            f2 = [f for f in f2 if not any(s in f.get("File", "") for s in SKIP_DIRS)]
            res["gitleaks_files"] = {"findings": len(f2), "locations": [f"{f.get('File')}:{f.get('StartLine')} {f.get('RuleID')}" for f in f2][:50]}
    if trufflehog:
        src = ["git", "file://" + os.path.abspath(top)] if is_repo else ["filesystem", top]
        r = subprocess.run([trufflehog, *src, "--no-verification", "--no-update", "--json"], capture_output=True, text=True)
        found = [json.loads(l) for l in r.stdout.splitlines() if l.strip().startswith("{")]
        res["trufflehog"] = {"exit": r.returncode, "findings": len(found), "mode": src[0],
                             "locations": [f"{f.get('SourceMetadata')} {f.get('DetectorName')}"[:200] for f in found][:50]}
        if is_repo:
            r = subprocess.run([trufflehog, "filesystem", top, "--no-verification", "--no-update", "--json"],
                           capture_output=True, text=True)
            found = [json.loads(l) for l in r.stdout.splitlines() if l.strip().startswith("{")]
            def where(f):
                return os.path.relpath(f.get("SourceMetadata", {}).get("Data", {}).get("Filesystem", {}).get("file", ""), top)
            found = [f for f in found if where(f).split(os.sep)[0] not in SKIP_DIRS]
            res["trufflehog_files"] = {"findings": len(found),
                                       "locations": [f"{f.get('SourceMetadata')} {f.get('DetectorName')}"[:200] for f in found][:50]}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--label", required=True)
    ap.add_argument("--gitleaks")
    ap.add_argument("--trufflehog")
    ap.add_argument("--private-patterns", help="file outside the repo: one regex per line (names, emails, host details)")
    ap.add_argument("--public", action="store_true", help="also the patterns a public export must not contain")
    a = ap.parse_args()
    out_dir = os.path.join(ROOT, "results/security")
    os.makedirs(out_dir, exist_ok=True)
    pats = dict(PATTERNS)
    if a.public:
        pats.update(PUBLIC_PATTERNS)
    n_private = 0
    if a.private_patterns:
        for i, l in enumerate(open(a.private_patterns).read().splitlines()):
            if l.strip():
                pats[f"private_{i}"] = l.strip()
                n_private += 1
    out = {"generated_by": "scripts/security_scan.py", "label": a.label, "public": a.public,
           "private_patterns": n_private, "public_patterns_skip": sorted(PATTERN_FILES), "tools": run_tools(a.dir, a.label, a.gitleaks, a.trufflehog, out_dir)}
    hits = grep(a.dir, pats)
    out["grep"] = {k: {"count": len(v), "locations": v[:30]} for k, v in hits.items()}
    tool_total = sum(v.get("findings") or 0 for v in out["tools"].values())
    grep_total = sum(len(v) for v in hits.values())
    out["total_findings"] = tool_total + grep_total
    with open(os.path.join(out_dir, f"scan_{a.label}.json"), "w") as f:
        json.dump(out, f, indent=2)
    for k, v in out["tools"].items():
        print(f"{k}: {v.get('findings')}")
    for k, v in hits.items():
        if v:
            print(f"grep {k}: {len(v)}  e.g. {v[:3]}")
    print(f"total findings: {out['total_findings']}")
    return 0 if out["total_findings"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
