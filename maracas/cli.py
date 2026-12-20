"""`maracas` command line: init, lock, check, explain."""
import argparse
import json
import os
import sys

from .config import DEFAULT_FILE, ConfigError, parse
from .receipt import explain, receipt_md

INIT_TOML = '''# maracas.toml: the gate reads this file from the BASE commit, never from the change under review. See docs/CONFIG.md.
[gate]
base = "main"

[spec]
paths = ["spec/**"]          # human-owned: the contract and anything it depends on
lock  = "spec/SPEC.lock"     # written by `maracas lock`, in a human-reviewed commit

[paths]
editable  = ["{crate}/src/**/*.rt", "{crate}/proofs/**/*.antt"]   # the only files a change may touch
protected = ["spec/**", "maracas.toml", "{crate}/BUILD.bazel", ".github/**"]   # documentation; anything not editable is refused

[proof]
backend = "rattle"
targets = ["//spec/api"]      # the contract crate: wraps {crate}'s functions and restates the clauses (docs/WRITING_CONTRACTS.md)

[policy]
no_recursion = {{ crate = "{crate}" }}
deps_allowlist = {{ crate = "{crate}", allow = [] }}   # core only; list any crate {crate} may depend on
'''


def cmd_init(a):
    if os.path.exists(DEFAULT_FILE) and not a.force:
        sys.exit(f"{DEFAULT_FILE} exists (use --force)")
    text = INIT_TOML.format(crate=a.crate)
    parse(text)
    open(DEFAULT_FILE, "w").write(text)
    os.makedirs("spec", exist_ok=True)
    os.makedirs(os.path.join(".maracas", "decisions"), exist_ok=True)
    ign = ".maracasignore"
    if not os.path.exists(ign):
        open(ign, "w").write("# Files `maracas port` never sends to the model provider (gitignore-style globs).\n"
                             "*.pem\n*.key\n.env*\nsecrets/\n")
    if a.ci:
        from .ci import install
        for f in install(os.getcwd()):
            print(f"wrote {f}")
    print(f"wrote {DEFAULT_FILE}, .maracasignore and .maracas/decisions/. Next: put your contract under spec/ (or start from "
          f"templates/), review it, then run `maracas lock` and commit both.")
    return 0


def cmd_lock(a):
    from .gate import lock_text, repo_root
    root = repo_root()
    cfg = parse(open(os.path.join(root, a.config)).read(), a.config)
    text = lock_text(root, cfg)
    path = os.path.join(root, cfg["spec"]["lock"])
    if a.check:
        ok = os.path.exists(path) and open(path).read() == text
        print("lock matches" if ok else "lock differs from the spec files")
        return 0 if ok else 1
    open(path, "w").write(text)
    print(text, end="")
    return 0


def cmd_check(a):
    from .gate import check
    r = check(a.ref, a.base, a.id, a.receipts, a.fuzz_per_seed, a.shards, a.bench_rounds, a.prev_bench, a.tokens, a.cost,
              a.branch, a.keep, config=a.config)
    md = receipt_md(r)
    print(md)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write(md + "\n")
    return 0 if r["verdict"] == "ACCEPT" else 1


def cmd_explain(a):
    print(explain(json.load(open(a.receipt))))
    return 0


def port_artifact(cfg, root, given):
    if given:
        return os.path.abspath(given)
    pc = cfg["diff"]["port"]
    if pc.get("bazel_target"):
        import subprocess
        subprocess.run(["bazel", "build", pc["bazel_target"]], cwd=root, check=True)
        binp = subprocess.run(["bazel", "info", "bazel-bin"], cwd=root, check=True, capture_output=True, text=True).stdout.strip()
        return os.path.join(binp, pc["bazel_output"])
    return os.path.join(root, pc["artifact"]) if pc.get("artifact") else None


def cmd_diff(a):
    from .diff import DiffError, run
    from .gate import repo_root
    if a.root:
        root = os.path.abspath(a.root)
    else:
        try:
            root = repo_root()
        except Exception:   # an export of BASE (the gate's evidence step) has no .git
            root = os.getcwd()
    cfg = parse(open(os.path.join(root, a.config)).read(), a.config)
    seeds = a.seed or cfg.get("diff", {}).get("seeds") or [20261219, "fresh"]
    budget = a.budget or (cfg["diff"].get("ci_inputs") if a.ci else cfg["diff"].get("nightly_inputs") if a.nightly else None)
    out = a.out or os.path.join(root, "results", "diff", (a.label or "run") + ".json")
    try:
        rep = run(cfg, root, seeds, budget=budget, seconds=a.time, shards=a.shards, port_artifact=port_artifact(cfg, root, a.port),
                  out=out, label=a.label, workers=a.workers)
    except DiffError as e:
        print(f"maracas diff: {e}", file=sys.stderr)
        return 2
    print(f"{rep['inputs']} inputs, {rep['records']} records in {rep['seconds']} s: "
          f"{rep['undeclared']} undeclared divergences; declared {rep['declared']}")
    for k, v in rep["undeclared_by_class"].items():
        print(f"  UNDECLARED {k}: {v}")
    for c in rep["counterexamples"]:
        print(f"  minimized {c['kind']} {c['classes']}: cap {c['cap']} src {c['src'][:120]} ({c['minimized_len']} of {c['original_len']} bytes)")
    print(f"report: {os.path.relpath(out, root)}")
    return 0 if rep["undeclared"] == 0 else 1


def cmd_decisions(a):
    from .decisions import Store, summary_line
    ds = Store().all()
    if not a.all:
        ds = [d for d in ds if d["status"] == "open"]
    for d in ds:
        print(summary_line(d))
        if a.verbose:
            print("   ", d["_path"])
    if not ds:
        print("no open decisions" if not a.all else "no decisions")
    return 0


def cmd_decide(a):
    from .decisions import DecisionError, Store
    try:
        d = Store().decide(a.id, a.option, a.note or "")
    except DecisionError as e:
        print(f"maracas: {e}", file=sys.stderr)
        return 2
    print(f"{d['id']} → {d['answer']}. Continue with `maracas port --resume`.")
    return 0


DELEGATE = {"port": "maracas.port", "assess": "maracas.port.assess", "ci": "maracas.ci"}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in DELEGATE:   # commands with their own parsers
        import importlib
        return importlib.import_module(DELEGATE[argv[0]]).main(argv[1:])
    ap = argparse.ArgumentParser(prog="maracas", description="A merge gate that accepts a change only if it's proven.",
                                 epilog="Also: `maracas port`, `maracas assess`, `maracas ci install` (each has --help).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init", help="write a starter maracas.toml for a Rattle crate")
    i.add_argument("--crate", required=True)
    i.add_argument("--force", action="store_true")
    i.add_argument("--ci", action="store_true", help="also write CI files (as `maracas ci install`)")
    i.set_defaults(fn=cmd_init)
    lk = sub.add_parser("lock", help="(human) write the spec lock from the spec files; --check to verify")
    lk.add_argument("--check", action="store_true")
    lk.add_argument("--config", default=DEFAULT_FILE)
    lk.set_defaults(fn=cmd_lock)
    c = sub.add_parser("check", help="gate a candidate commit or branch; exit 0 iff ACCEPT")
    c.add_argument("ref")
    c.add_argument("--base", help="trusted base ref (default: gate.base from maracas.toml, else main)")
    c.add_argument("--config", default=DEFAULT_FILE)
    c.add_argument("--id")
    c.add_argument("--receipts")
    c.add_argument("--fuzz-per-seed", type=int, default=1_000_000)
    c.add_argument("--shards", type=int, default=32)
    c.add_argument("--bench-rounds", type=int, default=3)
    c.add_argument("--prev-bench", help="a receipt or bench JSON whose bench.metric the delta is against")
    c.add_argument("--tokens", type=int)
    c.add_argument("--cost", type=float)
    c.add_argument("--branch")
    c.add_argument("--keep", action="store_true", help="keep the work directory")
    c.set_defaults(fn=cmd_check)
    e = sub.add_parser("explain", help="say why a receipt has its verdict")
    e.add_argument("receipt")
    e.set_defaults(fn=cmd_explain)
    df = sub.add_parser("diff", help="original vs port on generated inputs; exit 0 iff no undeclared divergence")
    df.add_argument("--budget", type=int, help="inputs per seed")
    df.add_argument("--time", type=float, help="stop submitting shards after this many seconds")
    df.add_argument("--seed", action="append", help="a number or 'fresh' (repeatable; default from [diff] seeds)")
    df.add_argument("--shards", type=int)
    df.add_argument("--workers", type=int)
    df.add_argument("--port", help="the port's batch program (default: from [diff.port])")
    df.add_argument("--ci", action="store_true", help="use diff.ci_inputs as the budget")
    df.add_argument("--nightly", action="store_true", help="use diff.nightly_inputs as the budget")
    df.add_argument("--label")
    df.add_argument("--out")
    df.add_argument("--config", default=DEFAULT_FILE)
    df.add_argument("--root", help="the tree to run in (default: the git repo, else the current directory)")
    df.set_defaults(fn=cmd_diff)
    ds = sub.add_parser("decisions", help="list open decisions (blocking first)")
    ds.add_argument("--all", action="store_true", help="answered ones too")
    ds.add_argument("-v", "--verbose", action="store_true")
    ds.set_defaults(fn=cmd_decisions)
    dc = sub.add_parser("decide", help="answer one decision")
    dc.add_argument("id")
    dc.add_argument("option")
    dc.add_argument("--note")
    dc.set_defaults(fn=cmd_decide)
    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except ConfigError as err:
        print(f"maracas: {err}", file=sys.stderr)
        return 2
