"""Rattle backend: a cold `bazel build` of the configured targets in a fresh output base, rc files ignored, network off.
Passing means Bazel's exit status 0, the configured verdict file present, and no `.verdict.axioms` report (docs/THREAT_MODEL.md):
never trust output files alone, since a failed build leaves the last good outputs in place."""
import os
import re
import shutil
import subprocess

from ..config import matches
from ..errors import Reject

HATCH_RT = [r"\bextern\b", r"\basm\b", r"\bunsafe\b", r"requires\s*\*", r"ensures\s*\*", r"#!\[\s*dialect", r"#\[\s*unconfined",
            r"\binclude(_bytes|_str)?!", r"#\[\s*path", r"#!\[\s*no_core", r"#!\[\s*no_std", r"#\[\s*no_mangle", r"\bstd::process\b"]
HATCH_ANTT = [r"\baxiom\b", r"\bpostulate\b", r"\{!", r"\bPrim\.Axiom\b"]
HATCH_BUILD = [r"\bunproved\b", r"proved\s*=\s*False", r"\baxioms\s*=", r"\bcc_deps\b", r"\brust_deps\b", r"\brattle_join\b",
               r"\brattle_exports\b", r"checked\s*=\s*take"]
BAZEL_START = ["--ignore_all_rc_files"]
BAZEL_BUILD = ["--symlink_prefix=/", "--lockfile_mode=off", "--incompatible_strict_action_env",
               "--sandbox_default_allow_network=false", "--color=no", "--curses=no"]


def scan(tree, cfg):
    """Escape hatches in every file under proof.scan (default: the editable globs), and no symlinks there."""
    pats = cfg["proof"].get("scan") or cfg["paths"]["editable"]
    for d, dirs, fs in os.walk(tree):
        dirs[:] = [x for x in dirs if x != "third_party" or os.path.relpath(os.path.join(d, x), tree) != "third_party"]
        for f in fs:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, tree)
            if not matches(rel, pats):
                continue
            if os.path.islink(p):
                raise Reject(f"symlink: {rel}")
            hatches = HATCH_RT if f.endswith((".rt", ".rs")) else HATCH_ANTT if f.endswith(".antt") else \
                HATCH_BUILD if f in ("BUILD", "BUILD.bazel") else []
            text = open(p, encoding="utf-8", errors="replace").read()
            for pat in hatches:
                m = re.search(pat, text)
                if m:
                    line = text[: m.start()].count("\n") + 1
                    raise Reject(f"escape hatch `{m.group(0)}` in {rel}:{line}")


def _label_path(label):
    pkg, _, name = label.lstrip("/").partition(":")
    return pkg, name or os.path.basename(pkg)


def prove(tree, work, log, cfg, env=None):
    p = cfg["proof"]
    ob = os.path.join(work, "ob")
    cmd = ["bazel", *BAZEL_START, f"--output_base={ob}", "build", *BAZEL_BUILD, *p["targets"]]
    with open(log, "w") as f:
        r = subprocess.run(cmd, cwd=tree, stdout=f, stderr=subprocess.STDOUT, env=env,
                           timeout=(p.get("timeout_minutes") or 120) * 60)
    text = open(log, errors="replace").read()
    goals = [l.strip() for l in text.splitlines() if re.match(r"\s+goal ", l)][:5]
    errs = [l.strip() for l in text.splitlines() if l.startswith("error")][:3]
    if r.returncode != 0:
        raise Reject(f"bazel exit {r.returncode}: " + "; ".join(errs + goals)[:600])
    binp = subprocess.run(["bazel", *BAZEL_START, f"--output_base={ob}", "info", *BAZEL_BUILD[:2], "bazel-bin"],
                          cwd=tree, check=True, capture_output=True, text=True, env=env).stdout.strip()
    if p.get("verdict") and not os.path.exists(os.path.join(binp, p["verdict"])):
        raise Reject(f"no {p['verdict']} after a successful build")
    absent = list(p.get("axioms_absent") or [])
    for t in p["targets"]:
        pkg, name = _label_path(t)
        absent.append(os.path.join(pkg, name + ".verdict.axioms"))
    for ax in absent:
        if os.path.exists(os.path.join(binp, ax)):
            raise Reject(f"axioms report present: {ax}")
    art = None
    if p.get("artifact"):
        art = os.path.join(work, "artifact")
        shutil.copy(os.path.join(binp, p["artifact"]), art)
    secs = re.findall(r"INFO: Elapsed time: ([0-9.]+)s", text)
    s = float(secs[-1]) if secs else None
    detail = "exit 0" + (f", {os.path.basename(p['verdict'])} present" if p.get("verdict") else "") + \
             f", no axioms report; bazel {secs[-1] if secs else '?'} s"
    return art, detail, s


def shutdown(tree, work):
    subprocess.run(["bazel", *BAZEL_START, f"--output_base={os.path.join(work, 'ob')}", "shutdown"], cwd=tree, capture_output=True)
