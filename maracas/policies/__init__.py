"""Optional checks from [policy], run after the paths check. Each raises Reject."""
import os
import re

from ..config import matches
from ..errors import Reject
from . import deps_allowlist, no_recursion


def run(tree, cfg):
    pol = cfg.get("policy", {})
    out = []
    if "no_recursion" in pol:
        nr = pol["no_recursion"]
        files = nr.get("files") or [f"{nr['crate']}/src/**/*.rt"]
        out.append(no_recursion.check(tree, files))
    if "deps_allowlist" in pol:
        da = pol["deps_allowlist"]
        out.append(deps_allowlist.check(tree, da["crate"], da.get("allow", [])))
    for rule in pol.get("forbid", []):
        # forbid = [{ pattern = "regex", files = ["src/**/*.rs"], message = "why" }]
        rx = re.compile(rule["pattern"])
        for d, _, fs in os.walk(tree):
            for f in fs:
                rel = os.path.relpath(os.path.join(d, f), tree)
                if matches(rel, rule.get("files", ["**"])):
                    text = open(os.path.join(d, f), encoding="utf-8", errors="replace").read()
                    m = rx.search(text)
                    if m:
                        line = text[: m.start()].count("\n") + 1
                        raise Reject(f"forbidden `{m.group(0)}` in {rel}:{line}" + (f" ({rule['message']})" if rule.get("message") else ""))
        out.append(f"forbid /{rule['pattern']}/ clean")
    return "; ".join(out) or "none configured"
