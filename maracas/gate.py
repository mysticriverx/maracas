"""Maracas: a merge gate that accepts a change only if it's proven. `maracas check REF --base BASE` writes a receipt.

Trust: the gate trusts this package and the BASE commit. `maracas.toml`, the spec lock and every command it names come from BASE
(`git show`), and the evidence and bench commands run in a fresh checkout of BASE, pointed at the candidate's proved artifact.
The candidate is materialized with `git archive` into a fresh directory; nothing in it can change which checks run or how.

Checks, in order, failing fast (docs/CONFIG.md):
  1. spec_lock   the candidate's spec files match BASE's lock exactly, and the lock itself is BASE's
  2. paths       only `paths.editable` files change, as plain files; no escape hatch in `proof.scan` (backend-specific)
  3. policy      optional checks from [policy] (no_recursion, forbid)
  4. proof       the backend proves the candidate from cold (rattle: fresh output base, verdict present, no axioms report)
  5. evidence    optional: an oracle comparison (e.g. differential fuzzing), one run per seed, each must pass `evidence.pass`
  6. bench       optional: recorded, not pass/fail
"""
import datetime
import getpass
import hashlib
import json
import os
import secrets
import shlex
import shutil
import socket
import subprocess
import tempfile
import time

from . import policies
from .backends import BACKENDS
from .config import eval_pass, get_path, load_from_ref, matches
from .errors import Reject
from .receipt import receipt_md

__version__ = "0.1.0"
SAFE_NAME = __import__("re").compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*(/[A-Za-z0-9_][A-Za-z0-9_.-]*)*$")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # the LZ4 experiment's repo (its scripts use this)


def git(*a, cwd):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def repo_root(start=None):
    return git("rev-parse", "--show-toplevel", cwd=start or os.getcwd()).strip()


def spec_files(tree, cfg):
    lock = cfg["spec"]["lock"]
    out = []
    for d, _, fs in os.walk(tree):
        for f in fs:
            rel = os.path.relpath(os.path.join(d, f), tree)
            if rel != lock and matches(rel, cfg["spec"]["paths"]):
                out.append(rel)
    return sorted(out, key=lambda p: p.encode())


def lock_text(tree, cfg):
    """The lock: `sha256  path` per spec file, bytewise sorted (the format of `sha256sum`, as scripts/spec_lock.sh writes it)."""
    return "".join(f"{sha256(os.path.join(tree, p))}  {p}\n" for p in spec_files(tree, cfg))


def check_spec_lock(tree, root, base, cfg):
    name = cfg["spec"]["lock"]
    lock = git("show", f"{base}:{name}", cwd=root)
    want = {}
    for line in lock.splitlines():
        if line.strip():
            digest, path = line.split(None, 1)
            want[path] = digest
    have = {p: sha256(os.path.join(tree, p)) for p in spec_files(tree, cfg)}
    p = os.path.join(tree, name)
    if not os.path.exists(p) or open(p).read() != lock:
        raise Reject(f"{name} differs from the base's")
    bad = sorted(x for x in set(want) | set(have) if want.get(x) != have.get(x))
    if bad:
        raise Reject("spec files differ from the lock: " + ", ".join(bad[:10]))
    return f"{len(want)} files match the base's lock (sha256 of lock {hashlib.sha256(lock.encode()).hexdigest()[:16]})"


def check_paths(tree, root, base, commit, cfg):
    raw = git("diff", "--raw", "--no-renames", "-z", base, commit, cwd=root)
    fields = raw.split("\0")
    changed, i = [], 0
    while i < len(fields) - 1:
        meta, path = fields[i], fields[i + 1]
        i += 2
        _, new_mode, _, _, status = meta.split(" ")
        changed.append(path)
        if not SAFE_NAME.match(path):
            raise Reject(f"unusual file name: {path!r} (letters, digits, _ . - and / only)")
        if not matches(path, cfg["paths"]["editable"]):
            raise Reject(f"protected path changed: {path}")
        if status != "D" and new_mode != "100644":
            raise Reject(f"not a plain file: {path} (mode {new_mode})")
    if not changed:
        raise Reject("no change against the base")
    BACKENDS[cfg["proof"]["backend"]].scan(tree, cfg)
    return f"{len(changed)} changed: " + ", ".join(changed[:8])


def fill(cmd, values):
    """Substitute {name} placeholders token by token; the command runs without a shell."""
    out = []
    for tok in shlex.split(cmd):
        for k, v in values.items():
            tok = tok.replace("{" + k + "}", str(v))
        out.append(tok)
    return out


def run_json(cmd, cwd, out, timeout_min):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=(timeout_min or 60) * 60)
    if not os.path.exists(out):
        raise Reject(f"`{' '.join(cmd[:3])} …` exit {r.returncode}, wrote no output: {(r.stderr or r.stdout)[-400:]}")
    return json.load(open(out))


def check_evidence(cfg, values, base_tree, work):
    ev = cfg["evidence"]
    out = {}
    for s in ev.get("seeds") or [None]:
        seed = secrets.randbits(31) if s == "fresh" else s
        name = "fresh" if s == "fresh" else ("fixed" if s is not None else "run")
        o = os.path.join(work, f"evidence_{name}.json")
        res = run_json(fill(ev["run"], {**values, "seed": "" if seed is None else seed, "out": o}), base_tree, o,
                       ev.get("timeout_minutes"))
        ok, why = eval_pass(ev["pass"], res)
        entry = {"seed": seed, "pass": why}
        for k in ("inputs", "records", "diffs", "c_only", "wall_seconds"):
            if k in res:
                entry[k] = res[k]
        out[name] = entry
        if not ok:
            raise Reject(f"{ev.get('name', 'evidence')} ({name} seed {seed}): {why}")
    return out


def check_bench(cfg, values, base_tree, work, prev, root):
    b = cfg["bench"]
    o = os.path.join(work, "bench.json")
    res = run_json(fill(b["run"], {**values, "out": o}), base_tree, o, b.get("timeout_minutes"))
    out = {k: get_path(res, p) for k, p in (b.get("report") or {}).items()}
    metric = b.get("metric")
    if metric:
        out[metric] = get_path(res, metric)
    out.update(rounds=values.get("bench_rounds"), prev=None, delta_pct=None)
    if metric and prev and os.path.exists(prev):
        p = json.load(open(prev))
        pv = get_path(p, metric)
        if pv is None:
            pv = get_path(p, "bench." + metric)
        if pv and out.get(metric) is not None:
            out["prev"] = {"file": os.path.relpath(prev, root), metric: pv}
            out["delta_pct"] = round((out[metric] / pv - 1) * 100, 2)
    return out


def scrubber(work, root):
    """Receipts and logs carry no host paths, user or host names (M7 §3, §9.2)."""
    pairs = [(os.path.realpath(work), "<work>"), (work, "<work>"), (os.path.realpath(root), "<repo>"), (root, "<repo>"),
             (os.path.expanduser("~"), "~")]
    user, host = getpass.getuser(), socket.gethostname()

    def scrub(s):
        for a, b in pairs:
            s = s.replace(a, b)
        if len(user) > 2:
            s = s.replace(f"/{user}/", "/<user>/")
        if len(host) > 3:
            s = s.replace(host, "<host>")
        return s
    return scrub


def materialize(root, commit, dest, links):
    os.makedirs(dest)
    arch = subprocess.run(["git", "archive", commit], cwd=root, check=True, capture_output=True).stdout
    subprocess.run(["tar", "-x", "-C", dest], input=arch, check=True)
    for l in links:
        if os.path.lexists(os.path.join(dest, l)):
            raise Reject(f"{l} exists in the tree, where the gate links its own copy")
        os.symlink(os.path.join(root, l), os.path.join(dest, l))


def check(ref, base=None, rid=None, receipts=None, per_seed=1_000_000, shards=32, bench_rounds=3, prev_bench=None,
          tokens=None, cost=None, branch=None, keep=False, root=None, config="maracas.toml"):
    root = root or repo_root()   # the repo the command runs in
    commit = git("rev-parse", "--verify", ref + "^{commit}", cwd=root).strip()
    rid = rid or datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + commit[:8]
    receipts = receipts or os.path.join(root, "results/receipts")
    os.makedirs(receipts, exist_ok=True)
    work = tempfile.mkdtemp(prefix="maracas-")
    scrub = scrubber(work, root)
    rec = {"id": rid, "branch": branch or ref, "commit": commit, "parent_commit": None, "gate_version": __version__,
           "gate_commit": None, "config_sha256": None, "rattle_commit": None, "spec_sha256": None, "checks": [],
           "fuzz_inputs": None, "fuzz_diffs": None, "bench_mbps": None, "bench_delta_pct": None, "proof_seconds": None,
           "tokens": tokens, "cost_usd": cost, "verdict": None, "reject_reason": None}
    proof_log = os.path.join(receipts, f"{rid}.proof.log")
    tree = os.path.join(work, "tree")
    cfg, backend, steps = None, None, ["spec_lock", "paths", "policy", "proof"]

    def run(name, fn):
        t = time.time()
        try:
            detail = fn()
            rec["checks"].append({"name": name, "pass": True, "detail": detail, "seconds": round(time.time() - t, 1)})
            return detail
        except Reject as e:
            rec["checks"].append({"name": name, "pass": False, "detail": scrub(str(e)), "seconds": round(time.time() - t, 1)})
            raise

    try:
        if base is None:
            base = load_from_ref(root, "HEAD", config).get("gate", {}).get("base", "main")
        cfg = load_from_ref(root, base, config)
        ev_name = cfg.get("evidence", {}).get("name", "evidence")
        steps += ([ev_name] if "evidence" in cfg else []) + (["bench"] if "bench" in cfg else [])
        basec = git("rev-parse", "--verify", base + "^{commit}", cwd=root).strip()
        rec["parent_commit"] = basec
        rec["gate_commit"] = git("rev-parse", "HEAD", cwd=root).strip()
        rec["config_sha256"] = hashlib.sha256(git("show", f"{basec}:{config}", cwd=root).encode()).hexdigest()
        rec["spec_sha256"] = hashlib.sha256(git("show", f"{basec}:{cfg['spec']['lock']}", cwd=root).encode()).hexdigest()
        rp = os.path.join(root, "third_party/rattle")
        if cfg["proof"]["backend"] == "rattle" and os.path.isdir(rp):
            rec["rattle_commit"] = git("rev-parse", "HEAD", cwd=rp).strip()
        links = cfg.get("gate", {}).get("links", [])
        backend = BACKENDS[cfg["proof"]["backend"]]
        materialize(root, commit, tree, links)
        run("spec_lock", lambda: check_spec_lock(tree, root, basec, cfg))
        run("paths", lambda: check_paths(tree, root, basec, commit, cfg))
        run("policy", lambda: policies.run(tree, cfg))
        art, detail, secs = run("proof", lambda: backend.prove(tree, work, proof_log, cfg))
        rec["checks"][-1]["detail"] = detail
        subprocess.run(["chmod", "-R", "a-w", tree], check=True)   # nothing writes to the candidate after the proof
        rec["proof_seconds"] = secs
        if art:
            rec["driver_sha256"] = sha256(art)
        values = {"artifact": art or "", "driver": art or "", "tree": tree, "work": work, "bench_rounds": bench_rounds,
                  "shards": shards, "per_shard": -(-per_seed // shards), "per_seed": per_seed}
        if "evidence" in cfg or "bench" in cfg:
            base_tree = os.path.join(work, "base")
            materialize(root, basec, base_tree, links)
        if "evidence" in cfg:
            ev = run(ev_name, lambda: check_evidence(cfg, values, base_tree, work))
            ins = [v.get("inputs") for v in ev.values()]
            rec["fuzz_inputs"] = sum(ins) if all(isinstance(x, int) for x in ins) else None
            rec["fuzz_diffs"] = 0 if all("diffs" in v for v in ev.values()) else None
        if "bench" in cfg:
            prev = prev_bench or (os.path.join(root, cfg["bench"]["baseline"]) if cfg["bench"].get("baseline") else None)
            bn = run("bench", lambda: check_bench(cfg, values, base_tree, work, prev, root))
            rec["bench"], rec["bench_mbps"], rec["bench_delta_pct"] = bn, bn.get("mbps"), bn["delta_pct"]
        rec["verdict"] = "ACCEPT"
        keep_dir = cfg.get("gate", {}).get("keep_artifacts")
        if art and keep_dir:
            os.makedirs(os.path.join(root, keep_dir), exist_ok=True)
            shutil.copy(art, os.path.join(root, keep_dir, commit))
    except Reject as e:
        rec["verdict"] = "REJECT"
        last = rec["checks"][-1] if rec["checks"] else {"name": "setup", "detail": scrub(str(e))}
        rec["reject_reason"] = f"{last['name']}: {last['detail']}"
    except Exception as e:  # the gate itself broke: never an accept
        rec["verdict"] = "ERROR"
        rec["reject_reason"] = scrub(f"gate error: {type(e).__name__}: {e}")[:800]
    done = [c["name"] for c in rec["checks"]]
    rec["checks"] += [{"name": s, "pass": None, "detail": "skipped", "seconds": 0} for s in steps if s not in done]
    if os.path.exists(proof_log):
        text = open(proof_log, errors="replace").read()
        with open(proof_log, "w") as f:
            f.write(scrub(text))
    with open(os.path.join(receipts, f"{rid}.json"), "w") as f:
        json.dump(rec, f, indent=2)
    with open(os.path.join(receipts, f"{rid}.md"), "w") as f:
        f.write(receipt_md(rec))
    if not keep:
        if backend and os.path.isdir(tree):
            backend.shutdown(tree, work)
        subprocess.run(["chmod", "-R", "u+w", work], capture_output=True)
        shutil.rmtree(work, ignore_errors=True)
    return rec


def main(argv=None):
    from .cli import main as cli_main
    return cli_main(argv)
