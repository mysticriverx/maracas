"""Policy `deps_allowlist`: the crate's Rattle BUILD file names only allowed deps (by target name), so it can't pull in
an allocator, foreign code or another unreviewed crate. Rattle adds `core` itself. Gate v2 enforced this by protecting
lz4rt/BUILD.bazel; this states the rule, so it also holds where BUILD files are editable.
Config: deps_allowlist = { crate = "lz4rt", allow = ["lz4format"] }"""
import os
import re

from ..errors import Reject


def check(tree, crate, allow):
    p = os.path.join(tree, crate, "BUILD.bazel")
    if not os.path.exists(p):
        p = os.path.join(tree, crate, "BUILD")
    if not os.path.exists(p):
        raise Reject(f"no BUILD file for crate {crate}")
    text = re.sub(r"#[^\n]*", "", open(p, encoding="utf-8", errors="replace").read())
    deps = []
    for m in re.finditer(r"\bdeps\s*=\s*\[([^\]]*)\]", text):
        deps += re.findall(r'"([^"]+)"', m.group(1))
    if re.search(r"\bdeps\s*=(?!\s*\[)", text):
        raise Reject(f"{crate}: deps must be a literal list")
    for d in deps:
        name = d.rsplit(":", 1)[1] if ":" in d else d.rstrip("/").rsplit("/", 1)[-1]
        if name not in allow:
            raise Reject(f"{crate} depends on {d}, which is not in deps_allowlist {allow}")
    return f"{crate} deps {[d for d in deps] or 'none'} allowed"
