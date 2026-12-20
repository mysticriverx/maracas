"""Policy `no_recursion`: the call graph of the given Rattle sources has no cycle (gate v3). A Rattle verdict bounds neither stack
nor time, so a total function that recurses 2^64 deep on one input proves and still hangs (red-team round 10, docs/THREAT_MODEL.md).
Conservative: every `fn` must be at the top level (no impl, trait, mod or nested fn), and any mention of a function's name in a
body (comments, literals and ghost clauses removed) counts as a call, so passing one as a value counts too.
Config: no_recursion = { files = ["lz4rt/src/*.rt"] }  or  { crate = "lz4rt" } (= CRATE/src/**/*.rt)."""
import os
import re

from ..config import matches
from ..errors import Reject

GHOST_BLOCK = re.compile(r"\b(requires|ensures|ghost|invariant|decreases|variant)\s*\{")


def _code_only(text):
    """Rattle source with comments, literals and ghost blocks (`requires { … }` and the like) blanked out."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = re.sub(r"//[^\n]*", " ", text)
    text = re.sub(r'b?"(\\.|[^"\\])*"', '""', text)
    text = re.sub(r"b?'(\\.|[^'\\])'", "' '", text)
    out, i = [], 0
    while True:
        m = GHOST_BLOCK.search(text, i)
        if not m:
            break
        out.append(text[i:m.start()])
        depth, j = 1, m.end()
        while j < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            j += 1
        i = j
    out.append(text[i:])
    return "".join(out)


def check(tree, files):
    """The call graph of `files` must have no cycle (gate v3, after red-team round 10: a proved-total recursion 2^64 deep on one input
    size; a Rattle verdict doesn't rule out running out of stack, or bound time). Conservative: every `fn` must sit at the top
    level (no impl, trait, mod or nested fn), and any mention of a function's name in a body counts as a call, so passing
    one as a value counts too."""
    bodies = {}
    paths = sorted(os.path.relpath(os.path.join(d, f), tree) for d, _, fs in os.walk(tree) for f in fs)
    for f in (p for p in paths if matches(p, files)):
        code = _code_only(open(os.path.join(tree, f), encoding="utf-8", errors="replace").read())
        depth, starts = 0, []
        for k, ch in enumerate(code):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            elif code.startswith("fn", k) and (k == 0 or not (code[k - 1].isalnum() or code[k - 1] == "_")):
                m = re.match(r"fn\s+([A-Za-z_][A-Za-z0-9_]*)", code[k:])
                if m:
                    if depth != 0:
                        raise Reject(f"a fn that isn't at the top level: `{m.group(1)}` in {f}")
                    starts.append((k, m.group(1), k + m.end()))
        for n, (k, name, after) in enumerate(starts):
            end = starts[n + 1][0] if n + 1 < len(starts) else len(code)
            if name in bodies:
                raise Reject(f"fn `{name}` defined twice")
            bodies[name] = code[after:end]
    calls = {a: {b for b in bodies if re.search(r"(?<![A-Za-z0-9_])" + re.escape(b) + r"(?![A-Za-z0-9_])", body)}
             for a, body in bodies.items()}
    state = {}

    def visit(a, path):
        state[a] = 1
        for b in sorted(calls[a]):
            if state.get(b) == 1:
                raise Reject("recursion: " + " → ".join(path[path.index(b):] + [b]))
            if b not in state:
                visit(b, path + [b])
        state[a] = 2

    for a in sorted(bodies):
        if a not in state:
            visit(a, [a])
    return f"{len(bodies)} fns, no recursion"
