"""maracas.toml: load and validate. The gate reads it from the BASE commit (`git show BASE:maracas.toml`), never from the candidate,
so a change under review can't alter its own checks or inject commands. See docs/CONFIG.md."""
import re
import subprocess
import tomllib

DEFAULT_FILE = "maracas.toml"


class ConfigError(Exception):
    pass


def glob_re(pattern):
    """A path glob: `*` and `?` stay within one path segment, `**` spans segments (`a/**` matches everything under a/)."""
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?"); i += 3
        elif pattern.startswith("**", i):
            out.append(".*"); i += 2
        elif pattern[i] == "*":
            out.append("[^/]*"); i += 1
        elif pattern[i] == "?":
            out.append("[^/]"); i += 1
        else:
            out.append(re.escape(pattern[i])); i += 1
    return re.compile("^" + "".join(out) + "$")


def matches(path, patterns):
    return any(glob_re(p).match(path) for p in patterns)


SCHEMA = {
    "gate": {"name": str, "base": str, "links": list, "keep_artifacts": str},
    "spec": {"paths": list, "lock": str},
    "paths": {"editable": list, "protected": list},
    "proof": {"backend": str, "targets": list, "verdict": str, "artifact": str, "axioms_absent": list, "scan": list,
              "fresh_output_base": bool, "run": str, "timeout_minutes": (int, float)},
    "policy": {"no_recursion": dict, "deps_allowlist": dict, "forbid": list},
    "evidence": {"name": str, "run": str, "pass": str, "seeds": list, "inputs_key": str, "timeout_minutes": (int, float)},
    "bench": {"run": str, "metric": str, "report": dict, "baseline": str, "timeout_minutes": (int, float)},
    "diff": {"original": dict, "port": dict, "allow": dict, "inputs": int, "ci_inputs": int, "nightly_inputs": int, "seeds": list,
             "shard_inputs": int, "chunk_records": int, "workers": int, "max_input": int, "mix": dict, "corpus": list,
             "generator": str, "classifier": str, "capacity": str, "max_cap": int, "cap_factor": int, "cap_slack": int,
             "chunk_timeout_s": (int, float), "minimize": int},
    "port": {"name": str, "target": str, "language": str, "model": str, "budget_usd": (int, float), "phase_budget_usd": dict,
             "notify": str, "sandbox": str, "template": str, "crate": str},
}
REQUIRED = {"spec": ["paths", "lock"], "paths": ["editable"], "proof": ["backend"]}
DIFF_SIDE = {"adapter", "run", "artifact", "sources", "include", "headers", "call", "ok", "n", "cflags", "ldflags", "cc", "sanitize",
             "timeout_ms", "bazel_target", "bazel_output"}


def parse(text, where="maracas.toml"):
    try:
        cfg = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{where}: {e}")
    for sec, body in cfg.items():
        if sec not in SCHEMA:
            raise ConfigError(f"{where}: unknown section [{sec}]")
        for k, v in body.items():
            if k not in SCHEMA[sec]:
                raise ConfigError(f"{where}: unknown key {sec}.{k}")
            if not isinstance(v, SCHEMA[sec][k]):
                raise ConfigError(f"{where}: {sec}.{k} has the wrong type")
    d = cfg.get("diff", {})
    for side in ("original", "port"):
        for k in d.get(side, {}):
            if k not in DIFF_SIDE:
                raise ConfigError(f"{where}: unknown key diff.{side}.{k}")
    for name, a in d.get("allow", {}).items():
        if not isinstance(a, dict) or set(a) - {"kind", "class", "decision", "note"}:
            raise ConfigError(f"{where}: diff.allow.{name} takes kind, class, decision, note")
    for sec, keys in REQUIRED.items():
        for k in keys:
            if k not in cfg.get(sec, {}):
                raise ConfigError(f"{where}: {sec}.{k} is required")
    b = cfg["proof"]["backend"]
    if b not in ("rattle", "command"):
        raise ConfigError(f"{where}: proof.backend must be 'rattle' or 'command'")
    if b == "rattle" and not cfg["proof"].get("targets"):
        raise ConfigError(f"{where}: the rattle backend needs proof.targets")
    if b == "rattle" and cfg["proof"].get("fresh_output_base") is False:
        raise ConfigError(f"{where}: the rattle backend always proves in a fresh output base (a cache could fake a proof)")
    pol = cfg.get("policy", {})
    if "no_recursion" in pol and not (pol["no_recursion"].get("files") or pol["no_recursion"].get("crate")):
        raise ConfigError(f"{where}: policy.no_recursion needs files or crate")
    if "deps_allowlist" in pol and "crate" not in pol["deps_allowlist"]:
        raise ConfigError(f"{where}: policy.deps_allowlist needs crate")
    if b == "command" and not cfg["proof"].get("run"):
        raise ConfigError(f"{where}: the command backend needs proof.run")
    if "evidence" in cfg and not ("run" in cfg["evidence"] and "pass" in cfg["evidence"]):
        raise ConfigError(f"{where}: [evidence] needs run and pass")
    if "evidence" in cfg:
        parse_pass(cfg["evidence"]["pass"])
    lock = cfg["spec"]["lock"]
    if matches(lock, cfg["paths"]["editable"]):
        raise ConfigError(f"{where}: the spec lock may not be editable")
    return cfg


def load_from_ref(root, ref, name=DEFAULT_FILE):
    r = subprocess.run(["git", "show", f"{ref}:{name}"], cwd=root, capture_output=True, text=True)
    if r.returncode:
        raise ConfigError(f"no {name} at {ref}")
    return parse(r.stdout, f"{ref}:{name}")


PASS_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_.]*)\s*(==|!=|<=|>=|<|>)\s*(-?\d+(?:\.\d+)?)\s*$")


def parse_pass(expr):
    """`KEY OP NUMBER` over the evidence command's JSON output, e.g. `diffs == 0`. No eval."""
    m = PASS_RE.match(expr)
    if not m:
        raise ConfigError(f"evidence.pass must look like 'diffs == 0', not {expr!r}")
    return m.group(1), m.group(2), float(m.group(3))


def get_path(obj, dotted):
    for part in dotted.split("."):
        if not isinstance(obj, dict) or part not in obj:
            return None
        obj = obj[part]
    return obj


def eval_pass(expr, data):
    key, op, num = parse_pass(expr)
    v = get_path(data, key)
    if not isinstance(v, (int, float)):
        return False, f"{key} missing from the evidence output"
    ok = {"==": v == num, "!=": v != num, "<=": v <= num, ">=": v >= num, "<": v < num, ">": v > num}[op]
    return ok, f"{key} = {v} ({expr})"
