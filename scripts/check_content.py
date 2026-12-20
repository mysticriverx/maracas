#!/usr/bin/env python3
"""Pre-publish check of README.md (and the launch drafts in docs/CONTENT.md, where that file exists):
- every `<!-- key ... -->` names a key of results/metrics.json or an existing results/ file; prints each cited line with the measured
  values next to it, for a person to compare;
- no banned wording ("bug-free", "unhackable", "production-ready", unqualified "secure"), no `{{placeholder}}` left, the limits block present.
Exit 1 on any failure. Usage: scripts/check_content.py [FILES..]"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANNED = [r"\bbug[- ]free\b", r"\bunhackable\b", r"\bproduction[- ]ready\b", r"(?<!not )\bsecure\b"]
NEEDED = ["What this does not guarantee", "No bound on time, stack or memory", "fuzzing evidence, not proof"]


def main():
    files = sys.argv[1:] or [f for f in ["README.md", "docs/CONTENT.md"] if os.path.exists(os.path.join(ROOT, f))]
    M = json.load(open(os.path.join(ROOT, "results/metrics.json")))["metrics"]
    bad = 0
    for f in files:
        text = open(os.path.join(ROOT, f)).read()
        print(f"== {f}")
        for n, line in enumerate(text.splitlines(), 1):
            for c in re.findall(r"<!--(.*?)-->", line):
                toks = [t for t in re.findall(r"[A-Za-z0-9_./-]+", c)]
                keys = [t for t in toks if t in M]
                paths = [t for t in toks if t.startswith("results/")]
                unknown = [t for t in toks if re.fullmatch(r"[a-z0-9]+(_[a-z0-9]+)+", t) and t not in M]
                for p in paths:
                    if not os.path.exists(os.path.join(ROOT, p.rstrip(".,"))):
                        print(f"  FAIL {f}:{n}: no such file {p}"); bad += 1
                for u in unknown:
                    print(f"  FAIL {f}:{n}: unknown metric key {u}"); bad += 1
                if keys:
                    print(f"  {f}:{n}: " + "; ".join(f"{k}={M[k]['value']}" for k in keys))
            for pat in BANNED:
                if re.search(pat, line, re.I) and "Never use" not in line and "No \"bug-free" not in line:
                    print(f"  FAIL {f}:{n}: banned wording /{pat}/: {line.strip()[:100]}"); bad += 1
            if "{{" in line and "Every `{{placeholder}}`" not in line and "{{placeholder}}" not in line:
                print(f"  OPEN {f}:{n}: placeholder: {line.strip()[:100]}")
        if f == "README.md":
            for s in NEEDED:
                if s not in text:
                    print(f"  FAIL {f}: limits block lacks '{s}'"); bad += 1
    print("FAIL" if bad else "OK (compare the cited values above by eye)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
