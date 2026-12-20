"""`maracas diff`: the original vs the port, on many generated inputs. See docs/DIFF.md.

Per input the runner picks capacities from the original's answer at a large one (large, exact n, n-1, and sometimes a random
one), runs both sides on every (capacity, input) record, and compares outcome class (accept / reject / crash / timeout) and, on
accept, the output bytes. A divergence is allowed only if `[diff.allow]` declares its kind (and, with a classifier, every class
the classifier gives it), and the declaration links to a decision a human answered. Port crashes and timeouts are never allowed.
"""
import concurrent.futures as cf
import datetime
import json
import os
import random
import secrets
import shlex
import subprocess
import tempfile
import time

from . import protocol
from .adapters import Side
from .gen import Inputs

KINDS_NEVER_ALLOWED = {"port_crash", "port_timeout"}
ALL_KINDS = ["orig_accept_port_reject", "orig_reject_port_accept", "bytes_differ", "orig_crash", "orig_timeout",
             "port_crash", "port_timeout"]


class DiffError(Exception):
    pass


def compare(o, p):
    (oc, ob), (pc, pb) = o, p
    if pc in ("crash", "timeout"):
        return "port_" + pc
    if oc in ("crash", "timeout"):
        return "orig_" + oc
    if oc == pc == "accept":
        return "agree_accept" if ob == pb else "bytes_differ"
    if oc == pc == "reject":
        return "agree_reject"
    return "orig_accept_port_reject" if oc == "accept" else "orig_reject_port_accept"


def check_allow(dcfg, root):
    """[diff.allow.NAME] kind = "...", class = "NAME" (optional), decision = "ID": the decision must be answered `accept`."""
    from ..decisions import DecisionError, Store
    store = Store(root)
    allow = {}
    for name, a in (dcfg.get("allow") or {}).items():
        kind = a.get("kind")
        if kind not in ALL_KINDS or kind in KINDS_NEVER_ALLOWED:
            raise DiffError(f"diff.allow.{name}: kind must be one of {sorted(set(ALL_KINDS) - KINDS_NEVER_ALLOWED)}")
        if not a.get("decision"):
            raise DiffError(f"diff.allow.{name}: needs decision = ID (the human decision that approved it)")
        try:
            d = store.get(a["decision"])
        except DecisionError as e:
            raise DiffError(f"diff.allow.{name}: {e}")
        if d["status"] != "answered" or d["answer"] != "accept" or d.get("answered_by") != "human":
            raise DiffError(f"diff.allow.{name}: decision {a['decision']} is not answered `accept` by a human")
        allow.setdefault(kind, set()).add(a.get("class", "*"))
    return allow


def declared(kind, classes, allow):
    ok = allow.get(kind)
    if not ok:
        return False
    if "*" in ok:
        return True
    return bool(classes) and set(classes) <= ok


def classify(dcfg, root, work, recs, orig):
    """Run the classifier on divergent records: `cmd {in} {orig} {out}` → one JSON list of class names per line."""
    if not dcfg.get("classifier") or not recs:
        return [[] for _ in recs]
    with tempfile.TemporaryDirectory(dir=work) as d:
        fi, fo, fx = (os.path.join(d, x) for x in ("in", "orig", "classes"))
        open(fi, "wb").write(protocol.encode(recs))
        ob = bytearray()
        for cls, out in orig:
            ob += protocol.U32.pack(1 if cls == "accept" else 0, len(out)) + out
        open(fo, "wb").write(bytes(ob))
        argv = [fi if t == "{in}" else fo if t == "{orig}" else fx if t == "{out}" else t for t in shlex.split(dcfg["classifier"])]
        subprocess.run(argv, cwd=root, check=True, capture_output=True, timeout=600)
        text = open(fx).read()
    try:   # one JSON list per line (documented), or one JSON document holding a list per record
        whole = json.loads(text)
        labels = whole if isinstance(whole, list) and all(isinstance(x, list) for x in whole) and len(whole) == len(recs) else None
    except ValueError:
        labels = None
    if labels is None:
        lines = text.splitlines()
        if len(lines) != len(recs):
            raise DiffError(f"classifier gave {len(lines)} answers for {len(recs)} records")
        labels = [json.loads(l) for l in lines]
    if not all(isinstance(x, list) and all(isinstance(c, str) for c in x) for x in labels):
        raise DiffError("classifier: every answer must be a list of class names")
    return labels


def capacities(dcfg, rng, src, orig_big):
    mode = dcfg.get("capacity", "adaptive")
    big = big_cap(dcfg, src)
    if mode == "fixed":
        return [big]
    caps = [big]
    cls, out = orig_big
    if cls == "accept":
        caps.append(len(out))
        if out:
            caps.append(len(out) - 1)
    if rng.random() < 0.25:
        caps.append(rng.randrange(big + 1))
    return caps


def big_cap(dcfg, src):
    return min(dcfg.get("max_cap", 1 << 22), dcfg.get("cap_factor", 4) * len(src) + dcfg.get("cap_slack", 1024))


def run_shard(job):
    """One shard: generate, run both sides, compare. Runs in a worker process."""
    dcfg, root, work, seed, shard, count, port_artifact, chunk = job
    os.makedirs(work, exist_ok=True)
    t0 = time.time()
    orig = Side("original", dcfg["original"], root, work)
    port = Side("port", dcfg["port"], root, work, port_artifact)
    ct = dcfg.get("chunk_timeout_s", 60)
    inputs = Inputs(dcfg, root, work).shard(seed, shard, count)
    rng = random.Random(f"caps:{seed}:{shard}")
    res = {"inputs": len(inputs), "records": 0, "by_input_kind": {}, "outcomes": {}, "divergent": []}
    for k, _ in inputs:
        res["by_input_kind"][k] = res["by_input_kind"].get(k, 0) + 1
    for at in range(0, len(inputs), chunk):
        part = inputs[at:at + chunk]
        first = orig.run([(big_cap(dcfg, s), s) for _, s in part], ct)
        recs = []
        for (k, s), ob in zip(part, first):
            for c in capacities(dcfg, rng, s, ob):
                recs.append((k, c, s))
        plain = [(c, s) for _, c, s in recs]
        o_res, p_res = orig.run(plain, ct), port.run(plain, ct)
        res["records"] += len(recs)
        div = []
        for (k, c, s), o, p in zip(recs, o_res, p_res):
            kind = compare(o, p)
            res["outcomes"][kind] = res["outcomes"].get(kind, 0) + 1
            if not kind.startswith("agree"):
                div.append((kind, k, c, s, o, p))
        if div:
            classes = classify(dcfg, root, work, [(c, s) for _, _, c, s, _, _ in div], [o for *_, o, _ in div])
            for (kind, k, c, s, o, p), cl in zip(div, classes):
                res["divergent"].append({"kind": kind, "input_kind": k, "cap": c, "src": s.hex(), "classes": cl,
                                         "orig": [o[0], o[1][:256].hex(), len(o[1])], "port": [p[0], p[1][:256].hex(), len(p[1])]})
    res["seconds"] = round(time.time() - t0, 2)
    return res


def ddmin(src, still_fails, limit=300):
    """Zeller's delta debugging on bytes: a smaller input for which still_fails() holds."""
    n, tests = 2, 0
    while len(src) >= 2 and tests < limit:
        size = max(1, len(src) // n)
        parts = [src[i:i + size] for i in range(0, len(src), size)]
        reduced = False
        for i in range(len(parts)):
            cand = b"".join(parts[:i] + parts[i + 1:])
            tests += 1
            if still_fails(cand):
                src, n, reduced = cand, max(n - 1, 2), True
                break
            if tests >= limit:
                break
        if not reduced:
            if n >= len(src):
                break
            n = min(len(src), n * 2)
    return src, tests


def minimize(dcfg, root, work, d, allow, port_artifact):
    orig = Side("original", dcfg["original"], root, work)
    port = Side("port", dcfg["port"], root, work, port_artifact)
    cap = d["cap"]

    def outcome(s):
        o, p = orig.run([(cap, s)], 30)[0], port.run([(cap, s)], 30)[0]
        k = compare(o, p)
        cl = classify(dcfg, root, work, [(cap, s)], [o])[0] if not k.startswith("agree") else []
        return k, cl, o, p

    def still(s):
        k, cl, _, _ = outcome(s)
        return k == d["kind"] and not declared(k, cl, allow) if k not in KINDS_NEVER_ALLOWED else k == d["kind"]

    small, tests = ddmin(bytes.fromhex(d["src"]), still)
    k, cl, o, p = outcome(small)
    return {"kind": k, "classes": cl, "cap": cap, "src": small.hex(), "original_len": len(bytes.fromhex(d["src"])),
            "minimized_len": len(small), "tests": tests,
            "original_side": {"outcome": o[0], "out": o[1].hex()}, "port_side": {"outcome": p[0], "out": p[1].hex()}}


def run(cfg, root, seeds, budget=None, seconds=None, shards=None, port_artifact=None, out=None, label=None, workers=None):
    dcfg = cfg.get("diff")
    if not dcfg:
        raise DiffError("maracas.toml has no [diff] section")
    for side in ("original", "port"):
        if side not in dcfg:
            raise DiffError(f"[diff.{side}] is missing")
    allow = check_allow(dcfg, root)
    budget = budget or dcfg.get("inputs", 100_000)
    shard_size = dcfg.get("shard_inputs", 20_000)
    chunk = dcfg.get("chunk_records", 4096)
    workers = workers or dcfg.get("workers") or os.cpu_count()
    work = tempfile.mkdtemp(prefix="maracas-diff-")
    seeds = [secrets.randbits(31) if s == "fresh" else int(s) for s in seeds]
    t0 = time.time()
    total = {"inputs": 0, "records": 0, "by_input_kind": {}, "outcomes": {}}
    divergent = []
    per_seed = {}
    # compile the shim once before forking
    Side("original", dcfg["original"], root, work)
    with cf.ProcessPoolExecutor(max_workers=workers) as ex:
        for seed in seeds:
            n_shards = shards or max(1, -(-budget // shard_size))
            per = -(-budget // n_shards)
            jobs = [(dcfg, root, work, seed, i, per, port_artifact, chunk) for i in range(n_shards)]
            futs = []
            for j in jobs:
                if seconds and time.time() - t0 > seconds:
                    break
                futs.append(ex.submit(run_shard, j))
            s_in = 0
            for f in cf.as_completed(futs):
                r = f.result()
                s_in += r["inputs"]
                total["inputs"] += r["inputs"]
                total["records"] += r["records"]
                for k, v in r["by_input_kind"].items():
                    total["by_input_kind"][k] = total["by_input_kind"].get(k, 0) + v
                for k, v in r["outcomes"].items():
                    total["outcomes"][k] = total["outcomes"].get(k, 0) + v
                for d in r["divergent"]:
                    d["seed"] = seed
                divergent += r["divergent"]
            per_seed[str(seed)] = {"inputs": s_in, "shards": len(futs)}
    by_class, undeclared = {}, []
    for d in divergent:
        name = d["kind"] + (":" + "+".join(sorted(d["classes"])) if d["classes"] else "")
        ok = d["kind"] not in KINDS_NEVER_ALLOWED and declared(d["kind"], d["classes"], allow)
        key = ("declared" if ok else "undeclared")
        by_class.setdefault(key, {})[name] = by_class.setdefault(key, {}).get(name, 0) + 1
        if not ok:
            undeclared.append(d)
    cex = [minimize(dcfg, root, work, d, allow, port_artifact) for d in undeclared[:dcfg.get("minimize", 5)]]
    rep = {"generated_by": "maracas diff", "label": label, "date_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "seeds": per_seed, "inputs": total["inputs"], "records": total["records"], "by_input_kind": total["by_input_kind"],
           "outcomes": total["outcomes"], "declared": by_class.get("declared", {}), "undeclared_by_class": by_class.get("undeclared", {}),
           "undeclared": len(undeclared), "diffs": len(undeclared), "counterexamples": cex,
           "undeclared_examples": undeclared[:20], "allow": {k: sorted(v) for k, v in allow.items()},
           "seconds": round(time.time() - t0, 1), "workers": workers}
    subprocess.run(["rm", "-rf", work])
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w") as f:
            json.dump(rep, f, indent=2)
    return rep
