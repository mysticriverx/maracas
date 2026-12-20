"""Proof backends. Each exposes `scan(tree, cfg)` (static checks on the candidate's files; may raise Reject) and
`prove(tree, work, log, cfg, env)` → (artifact path or None, detail, seconds), raising Reject on failure."""
from . import command, rattle

BACKENDS = {"rattle": rattle, "command": command}
