#!/usr/bin/env python3
"""`maracas port` end to end with a scripted stand-in for the agents ($0): every phase of the orchestrator runs for real
(assess, decisions and resume, scaffold, secret scan, cold proofs, `maracas diff`, the P6 branch and patch), only the model
is replaced. The target is a small C ASCII validator; the stand-in's "port" is the validator template's worked example, and
P2w's "weak" port is `always true` (it must not prove). A second target gets a planted divergence that P4 must catch.
→ results/port_selftest.json

Usage: scripts/port_selftest.py --gitleaks BIN [--rattle-dir third_party]"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from maracas.port import Port  # noqa: E402
from maracas.decisions import Store  # noqa: E402

C_SRC = r'''#include <stddef.h>
/* 1 if every byte is below 128, else 0. */
int ascii_ok(const unsigned char *s, size_t n) {
  for (size_t i = 0; i < n; i++) if (s[i] >= 128) return 0;
  return 1;
}
'''
C_BUGGY = C_SRC.replace("s[i] >= 128", "s[i] >= 128 && s[i] != 200")   # the original accepts byte 200: a divergence
DIFF_TOML = '''[diff.original]
adapter = "cshim"
sources = ["src/ascii.c"]
headers = ["<stddef.h>"]
cflags = "-O1 -include src/ascii.h"
call = "ascii_ok(src, len)"
ok = "r == 1"
n = "0"
'''


def fake_agent(self, phase, prompt_name, allowed, extra=None, budget_phase=None):
    """Writes what each phase asks for, as a model would, and records $0."""
    w = lambda rel, text: (os.makedirs(os.path.dirname(os.path.join(self.root, rel)), exist_ok=True),
                           open(os.path.join(self.root, rel), "w").write(text))
    from maracas.port.sandbox import ignored, read_ignore
    files = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=self.root, check=True,
                           capture_output=True, text=True).stdout.split("\0")
    ign = read_ignore(self.root)
    self.disclosure_scan([f for f in files if f and not ignored(f, ign) and not f.startswith("third_party/")
                          and os.path.isfile(os.path.join(self.root, f))])
    st = self.rel
    crate = self.st["crate"]
    tpl = os.path.join(ROOT, "templates", "validator")
    if prompt_name == "p1.md":
        w(f"{st}/p1/quirks.json", json.dumps([{"id": "empty-input", "summary": "the empty input is valid", "evidence": "probe",
                                               "options": ["match-original", "reject"], "recommendation": "match-original",
                                               "why": "the original returns 1"}]))
        w(f"{st}/p1/characterize.md", "ascii_ok: 1 iff every byte < 128.\n")
        w(f"{st}/p1/diff.toml", DIFF_TOML)
    elif prompt_name == "p2.md":
        w(f"{st}/p2/CONTRACT.md", "The answer is true iff every byte is below 128. Not covered: time, stack.\n")
    elif prompt_name == "p2w.md":
        w(f"{crate}/src/lib.rt", open(os.path.join(tpl, "worked/src/lib.rt")).read().replace(
            "    for &b in src {\n        if b >= 128 {\n            return false;\n        }\n    }\n    true", "    true"))
        w(f"{st}/p2/weakness.md", "tried `always true`\n")
    elif prompt_name == "p3.md":
        for f in ("src/lib.rt", "proofs/Lib.antt", "proofs/Invariants.antt"):
            w(f"{crate}/{f}", self.rename(open(os.path.join(tpl, "worked", f)).read()))
    elif prompt_name == "p4.md":
        w(f"{st}/p4/triage.json", json.dumps([{"class": "byte-200", "kind": "orig_accept_port_reject", "verdict": "intended",
                                               "decision": None, "explanation": "the original accepts byte 200"}]))
        w(f"{st}/p4/classify.py", "import sys, json, struct\n"
          "a = open(sys.argv[1], 'rb').read(); i = 0; out = open(sys.argv[3], 'w')\n"
          "while i < len(a):\n    cap, n = struct.unpack_from('<II', a, i); s = a[i + 8:i + 8 + n]; i += 8 + n\n"
          "    out.write(json.dumps(['byte-200'] if 200 in s and all(b < 128 or b == 200 for b in s) else []) + '\\n')\n")
    rec = {"phase": budget_phase or phase, "prompt": prompt_name, "cost_usd": 0.0, "cost_reported": True, "seconds": 0, "turns": 0,
           "exit": 0, "models": ["stand-in"], "copied": [], "refused": [], "said": "done", "summary": "stand-in"}
    self.st["agent_runs"].append(rec)
    self.event(f"stand-in agent {prompt_name}")
    return {"cost_usd": 0.0}, [f"{crate}/src/lib.rt"] if prompt_name in ("p2w.md", "p3.md") else [], []


def repo(base, csrc, rattle):
    r = os.path.join(base, "repo")
    os.makedirs(os.path.join(r, "src"))
    open(os.path.join(r, "src/ascii.c"), "w").write(csrc)
    open(os.path.join(r, "src/ascii.h"), "w").write("#include <stddef.h>\nint ascii_ok(const unsigned char *s, size_t n);\n")
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@example.invalid")
    for c in (["git", "init", "-q", "-b", "main"], ["git", "add", "-A"], ["git", "commit", "-qm", "a C library"]):
        subprocess.run(c, cwd=r, check=True, env=env)
    return r, env


def drive(r, a, answers):
    """Run the port, answering each blocking decision as listed (prefix → option), as the human would."""
    ns = argparse.Namespace(include=[], cflags="", template="validator", crate=None, budget=10.0, model=None,
                            sandbox="user:maracas-port", notify=None, gitleaks=a.gitleaks, rattle=os.path.realpath(a.rattle_dir),
                            diff_inputs=100000, skip_weakness=False)
    p = Port(r, "ascii")
    p.start(os.path.join(r, "src/ascii.c"), "ascii_ok", ns)
    asked, codes = [], []
    for _ in range(20):
        code = Port(r, "ascii").run()
        codes.append(code)
        st = Store(r)
        pend = st.pending_blocking("ascii-")
        if code == 0 or not pend:
            break
        for d in pend:
            opt = next((v for k, v in answers.items() if d["id"].startswith(k)), None)
            asked.append(d["id"])
            st.decide(d["id"], opt or d["recommendation"])
    return Port(r, "ascii"), asked, codes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gitleaks", required=True)
    ap.add_argument("--rattle-dir", default=os.path.join(ROOT, "third_party"))
    ap.add_argument("--out", default=os.path.join(ROOT, "results/port_selftest.json"))
    ap.add_argument("--only", choices=["clean", "planted-divergence"])
    ap.add_argument("--keep", action="store_true", help="keep the scratch repos (printed)")
    a = ap.parse_args()
    Port.agent = fake_agent
    out = {"generated_by": "scripts/port_selftest.py", "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    for label, csrc in (("clean", C_SRC), ("planted-divergence", C_BUGGY)):
        if a.only and label != a.only:
            continue
        base = tempfile.mkdtemp(prefix=f"port-selftest-{label}-")
        r, env = repo(base, csrc, a.rattle_dir)
        t0 = time.time()
        p, asked, codes = drive(r, a, {"ascii-p0": "proceed", "ascii-q-": "match-original", "ascii-contract": "approve",
                                       "ascii-div": "accept"})
        rep = p.report()
        br = subprocess.run(["git", "branch", "--list", "maracas/port-ascii"], cwd=r, capture_output=True, text=True).stdout.strip()
        files = subprocess.run(["git", "show", "--stat", "--format=", "maracas/port-ascii"], cwd=r, capture_output=True, text=True).stdout
        weak = [e["what"] for e in p.st["events"] if "weakness" in e["what"].lower()]
        out[label] = {"final_phase": p.st["phase"], "exit_codes": codes, "decisions_answered": asked, "seconds": round(time.time() - t0, 1),
                      "proof": rep["proof"], "diff": rep["diff"], "guard_branch": br, "guard_files": files.strip().splitlines()[-1:] if files else [],
                      "events": [e["what"] for e in p.st["events"]], "main_untouched": subprocess.run(
                          ["git", "log", "--oneline", "main"], cwd=r, capture_output=True, text=True).stdout.count("\n") == 1}
        print(label, json.dumps({k: out[label][k] for k in ("final_phase", "exit_codes", "decisions_answered", "guard_branch")}), flush=True)
        if a.keep:
            print("kept", r)
        else:
            shutil.rmtree(base, ignore_errors=True)
    if a.only:
        json.dump(out, open(a.out + ".partial", "w"), indent=2)
        return 0
    out["ok"] = all(out[k]["final_phase"] == "done" and out[k]["main_untouched"] for k in ("clean", "planted-divergence")) and \
        any(d.startswith("ascii-div") for d in out["planted-divergence"]["decisions_answered"]) and \
        not any(d.startswith("ascii-div") for d in out["clean"]["decisions_answered"])
    json.dump(out, open(a.out, "w"), indent=2)
    print("ok" if out["ok"] else "FAILED")
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
