"""Generic backend: run proof.run in the candidate's tree; exit 0 means proved (Verus, Dafny, Lean, …).
It knows nothing of the prover's escape hatches: add [policy] forbid patterns for them (docs/CONFIG.md)."""
import os
import subprocess
import time

from ..errors import Reject


def scan(tree, cfg):
    pats = cfg["proof"].get("scan") or cfg["paths"]["editable"]
    from ..config import matches
    for d, _, fs in os.walk(tree):
        for f in fs:
            p = os.path.join(d, f)
            if matches(os.path.relpath(p, tree), pats) and os.path.islink(p):
                raise Reject(f"symlink: {os.path.relpath(p, tree)}")


def prove(tree, work, log, cfg, env=None):
    p = cfg["proof"]
    t = time.time()
    with open(log, "w") as f:
        r = subprocess.run(p["run"], shell=True, cwd=tree, stdout=f, stderr=subprocess.STDOUT, env=env,
                           timeout=(p.get("timeout_minutes") or 120) * 60)
    s = round(time.time() - t, 1)
    if r.returncode != 0:
        tail = open(log, errors="replace").read()[-400:]
        raise Reject(f"`{p['run']}` exit {r.returncode}: {tail}")
    art = None
    if p.get("artifact"):
        src = os.path.join(tree, p["artifact"])
        if not os.path.exists(src):
            raise Reject(f"no {p['artifact']} after the proof")
        art = os.path.join(work, "artifact")
        import shutil
        shutil.copy(src, art)
    return art, f"exit 0 in {s} s", s


def shutdown(tree, work):
    pass
