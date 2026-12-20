"""Decisions: questions that belong to a human (or, when allowed, to an agent), kept as files in the repo.

Each decision is `.maracas/decisions/<id>.md`: TOML front matter between `+++` lines, then a Markdown body with the context.
  id, phase, blocking, question, options = [{key, label}], recommendation, evidence = [paths], cost_so_far,
  human_only, status ("open" | "answered"), answer, note, answered_at, answered_by
The answer is written back into the same file, so `git log` on `.maracas/decisions/` is the audit trail.
"""
import datetime
import json
import os
import re
import subprocess
import tomllib

DIR = os.path.join(".maracas", "decisions")
# Plan §4: these kinds are always decided by a human, never by an agent.
HUMAN_ONLY = {"contract-approval", "weaken-contract", "accept-divergence", "interface-change", "narrow-scope", "raise-budget",
              "protected-paths", "proceed"}


class DecisionError(Exception):
    pass


def _toml_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, list):
        return "[" + ", ".join(_toml_value(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{k} = {_toml_value(x)}" for k, x in v.items()) + " }"
    if v is None:
        return '""'
    raise TypeError(type(v))


def dump(meta, body):
    lines = ["+++"] + [f"{k} = {_toml_value(v)}" for k, v in meta.items()] + ["+++", "", body.rstrip(), ""]
    return "\n".join(lines)


def load_file(path):
    text = open(path, encoding="utf-8").read()
    m = re.match(r"\+\+\+\n(.*?)\n\+\+\+\n?(.*)", text, re.S)
    if not m:
        raise DecisionError(f"{path}: no +++ front matter")
    meta = tomllib.loads(m.group(1))
    meta["_body"] = m.group(2)
    meta["_path"] = path
    return meta


class Store:
    def __init__(self, root="."):
        self.root = root
        self.dir = os.path.join(root, DIR)

    def path(self, did):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", did):
            raise DecisionError(f"bad decision id {did!r}")
        return os.path.join(self.dir, did + ".md")

    def all(self):
        if not os.path.isdir(self.dir):
            return []
        out = [load_file(os.path.join(self.dir, f)) for f in sorted(os.listdir(self.dir)) if f.endswith(".md")]
        return sorted(out, key=lambda d: (d["status"] != "open", not d["blocking"], d["id"]))

    def get(self, did):
        p = self.path(did)
        if not os.path.exists(p):
            raise DecisionError(f"no decision {did}")
        return load_file(p)

    def open(self, did, phase, kind, question, options, recommendation, body="", evidence=(), blocking=True, cost_so_far=0.0,
             notify=None):
        """Create a decision (idempotent: an existing one is returned unchanged)."""
        p = self.path(did)
        if os.path.exists(p):
            return load_file(p)
        keys = [o["key"] for o in options]
        if recommendation and recommendation not in keys:
            raise DecisionError(f"recommendation {recommendation} is not an option")
        meta = {"id": did, "phase": phase, "kind": kind, "blocking": blocking, "human_only": kind in HUMAN_ONLY,
                "question": question, "options": options, "recommendation": recommendation or "",
                "evidence": list(evidence), "cost_so_far": round(cost_so_far, 4), "status": "open",
                "opened_at": now(), "answer": "", "note": "", "answered_at": "", "answered_by": ""}
        os.makedirs(self.dir, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(dump(meta, body))
        if blocking and notify:
            subprocess.run(notify, shell=True, env=dict(os.environ, MARACAS_DECISION=did, MARACAS_QUESTION=question))
        return load_file(p)

    def decide(self, did, option, note="", by="human"):
        d = self.get(did)
        if d["status"] != "open":
            raise DecisionError(f"{did} is already answered ({d['answer']})")
        if option not in [o["key"] for o in d["options"]]:
            raise DecisionError(f"{did}: option must be one of {[o['key'] for o in d['options']]}")
        if by != "human" and d["human_only"]:
            raise DecisionError(f"{did} ({d['kind']}) can only be answered by a human")
        body = d.pop("_body")
        d.pop("_path")
        d.update(status="answered", answer=option, note=note, answered_at=now(), answered_by=by)
        with open(self.path(did), "w", encoding="utf-8") as f:
            f.write(dump(d, body))
        return d

    def pending_blocking(self, prefix=""):
        return [d for d in self.all() if d["status"] == "open" and d["blocking"] and d["id"].startswith(prefix)]


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def summary_line(d):
    opts = "/".join(o["key"] for o in d["options"])
    rec = f" (recommended: {d['recommendation']})" if d.get("recommendation") else ""
    state = "BLOCKING" if d["blocking"] and d["status"] == "open" else d["status"]
    return f"[{state}] {d['id']}: {d['question']} [{opts}]{rec}" + (f" → {d['answer']}" if d["answer"] else "")
