"""`maracas port`: port one C function to Rattle, prove it against a human-approved contract, diff it against the original, and
propose the guard (docs/PORTING.md). Phases P0–P6; resumable; state in .maracas/port/<name>/.

    maracas port PATH:SYMBOL --name N [--template T] [--crate C] [--budget USD] [--rattle DIR] [--gitleaks BIN]
    maracas port --resume N        continue after answering decisions (`maracas decisions`, `maracas decide`)
    maracas port --status N

Agents run only in the sandbox (sandbox.py). They write only the files their phase names; the orchestrator copies back only
those, and checks every claim itself: escape-hatch scan, policies and a cold proof here, `maracas diff` for behavior.
It never pushes, merges, opens PRs or changes CI: P6 leaves a local branch and a patch for the user to review.
"""
import argparse
import datetime
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

from ..config import ConfigError, parse
from ..decisions import Store
from ..errors import Reject

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.environ.get("MARACAS_TEMPLATES") or os.path.join(os.path.dirname(os.path.dirname(HERE)), "templates")
TEMPLATE_FN = {"decoder": "decode", "roundtrip": "decode", "parser": "parse", "validator": "validate", "pure": "compute"}
CAPS = {"P1": 8.0, "P2": 15.0, "P2w": 4.0, "P3": 35.0, "P4": 8.0}   # USD per phase; P3 is per phase, over its rounds
MIN_CALL = 0.5
NOTICE = ("Data disclosure: from P1 on, the target's source and the files of this repository that are not excluded by "
          ".maracasignore or .gitignore are sent to the model provider of your Claude login. A secret scan (gitleaks) runs "
          "on them first and stops the port on any finding.")
LIMITS = ("Limits: the proof covers the contract in spec/, nothing else. No bound on time or stack use; the Rattle front end, "
          "prover and compiler are trusted; `maracas diff` is evidence, not proof, and covers only the inputs it ran.")


def utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class PortError(Exception):
    pass


class Port:
    def __init__(self, root, name, opts=None):
        self.root, self.name = root, name
        self.dir = os.path.join(root, ".maracas", "port", name)
        self.rel = os.path.relpath(self.dir, root)
        self.sp = os.path.join(self.dir, "state.json")
        self.st = json.load(open(self.sp)) if os.path.exists(self.sp) else None
        self.opts = opts or {}
        self.store = Store(root)

    # ---- state
    def save(self):
        os.makedirs(self.dir, exist_ok=True)
        tmp = self.sp + ".tmp"
        json.dump(self.st, open(tmp, "w"), indent=2)
        os.replace(tmp, self.sp)

    def event(self, what, **kw):
        self.st["events"].append({"t": utc(), "phase": self.st["phase"], "what": what, **kw})
        self.save()
        print(f"[{self.st['phase']}] {what}", flush=True)

    def spent(self, phase=None):
        c = self.st["costs"]
        return sum(c.values()) if phase is None else c.get(phase, 0.0)

    def cap(self, phase):
        return self.st["caps"].get(phase, CAPS.get(phase, 5.0))

    def allowance(self, phase):
        left_phase = self.cap(phase) - self.spent(phase)
        left_run = self.st["budget_usd"] - self.spent()
        return round(min(left_phase, left_run), 2)

    def decision(self, suffix, phase, kind, question, options, rec, body, evidence=(), blocking=True):
        return self.store.open(f"{self.name}-{suffix}", phase, kind, question, options, rec, body=body, evidence=evidence,
                               blocking=blocking, cost_so_far=self.spent(), notify=self.st.get("notify"))

    def answer(self, suffix):
        try:
            d = self.store.get(f"{self.name}-{suffix}")
        except Exception:
            return None
        return d if d["status"] == "answered" else None

    # ---- start
    def start(self, target, symbol, a):
        if self.st:
            raise PortError(f"port {self.name} exists ({self.rel}); use --resume {self.name}")
        self.st = {"name": self.name, "target": os.path.relpath(os.path.abspath(target), self.root), "symbol": symbol,
                   "include": [os.path.relpath(os.path.abspath(i), self.root) for i in a.include], "cflags": a.cflags, "template": a.template, "crate": a.crate or re.sub(r"\W", "_", self.name).lower() + "_port",
                   "phase": "P0", "budget_usd": a.budget, "caps": dict(CAPS), "costs": {}, "agent_runs": [], "events": [],
                   "started_utc": utc(), "phase_seconds": {}, "model": a.model, "sandbox": a.sandbox, "notify": a.notify,
                   "gitleaks": a.gitleaks, "rattle": os.path.abspath(a.rattle) if a.rattle else None,
                   "diff_inputs": a.diff_inputs, "skip_weakness": a.skip_weakness, "p3_round": 0, "p2_round": 0, "p4_round": 0}
        if not re.fullmatch(r"[a-z][a-z0-9_]*", self.st["crate"]):
            raise PortError(f"crate name {self.st['crate']!r}: lowercase letters, digits and _")
        self.save()
        print(NOTICE)

    def run(self):
        """Run phases until a blocking decision, an error, or the end."""
        repeats = {}
        while True:
            ph = self.st["phase"]
            if ph in ("done", "stopped"):
                print(f"port {self.name}: {ph}")
                return 0
            pend = self.store.pending_blocking(self.name + "-")
            if pend:
                print(f"port {self.name} waits for {len(pend)} decision(s) (answer with `maracas decide ID OPTION`, then "
                      f"`maracas port --resume {self.name}`):")
                for d in pend:
                    print(f"  {d['id']}: {d['question']} [{'/'.join(o['key'] for o in d['options'])}] "
                          f"recommended: {d['recommendation']}")
                return 4
            t0 = time.time()
            nxt = getattr(self, "phase_" + ph)()
            self.st["phase_seconds"][ph] = round(self.st["phase_seconds"].get(ph, 0) + time.time() - t0, 1)
            if nxt == ph and not self.store.pending_blocking(self.name + "-"):
                repeats[ph] = repeats.get(ph, 0) + 1
                if repeats[ph] >= self.opts.get("max_rounds", 8):
                    self.save()
                    print(f"port {self.name}: {ph} ran {repeats[ph]} rounds in this invocation without finishing; "
                          f"see {self.rel}/state.json, then --resume")
                    return 5
            self.st["phase"] = nxt
            self.save()

    # ---- P0
    def phase_P0(self):
        from .assess import assess, report_md
        ans = self.answer(f"p0-{self.st.get('p0_round', 0)}")
        if ans is None:
            rep = assess(os.path.join(self.root, self.st["target"]), self.st["symbol"],
                         [os.path.join(self.root, i) for i in self.st["include"]], self.st["cflags"])
            json.dump(rep, open(os.path.join(self.dir, "assess.json"), "w"), indent=2)
            md = report_md(rep).replace(os.path.dirname(rep["target"]) + "/", "")
            open(os.path.join(self.dir, "assess.md"), "w").write(md)
            tmpl = self.st["template"] or (rep.get("template") or {}).get("name")
            self.st["template_suggested"] = (rep.get("template") or {}).get("name")
            if rep["go"]:
                rec = "proceed"
            else:
                rec = "narrow" if any(c["exported"] for c in rep.get("narrow_candidates", [])) else "stop"
            opts = [{"key": "proceed", "label": f"port {self.st['symbol']} with the {tmpl} template"},
                    {"key": "narrow", "label": "port a narrower function instead (note: symbol=NAME [template=T])"},
                    {"key": "stop", "label": "stop here"}]
            q = (f"P0: {self.st['symbol']} is {'GO' if rep['go'] else 'NO-GO'} for a Rattle port (score {rep['score']}). "
                 f"Proceed, narrow the scope, or stop?")
            self.event("assessed", go=rep["go"], score=rep["score"], blockers=len(rep["blockers"]))
            self.decision(f"p0-{self.st.get('p0_round', 0)}", "P0", "proceed", q, opts, rec, md + "\n" + NOTICE + "\n",
                          [os.path.join(self.rel, "assess.md")])
            return "P0"
        if ans["answer"] == "stop":
            self.event("stopped by decision")
            return "stopped"
        if ans["answer"] == "narrow":
            kv = dict(re.findall(r"(\w+)=(\S+)", ans["note"]))
            if "symbol" not in kv:
                raise PortError(f"{ans['id']}: narrow needs a note `symbol=NAME`")
            self.st["symbol"] = kv["symbol"]
            if "template" in kv:
                self.st["template"] = kv["template"]
            self.st["p0_round"] = self.st.get("p0_round", 0) + 1
            self.event(f"scope narrowed to {kv['symbol']}")
            return "P0"
        self.st["template"] = self.st["template"] or self.st.get("template_suggested")
        if self.st["template"] not in TEMPLATE_FN:
            raise PortError(f"no template for this interface ({self.st['template']}); pass --template")
        return "P1"

    # ---- sandbox plumbing
    def sandbox(self):
        from .sandbox import Sandbox
        return Sandbox(self.st["sandbox"])

    def disclosure_scan(self, files):
        gl = self.st.get("gitleaks") or shutil.which("gitleaks")
        if not gl:
            raise PortError("gitleaks not found: pass --gitleaks BIN (the secret scan runs before anything is sent)")
        with tempfile.TemporaryDirectory() as d:
            for f in files:
                os.makedirs(os.path.dirname(os.path.join(d, f)), exist_ok=True)
                shutil.copyfile(os.path.join(self.root, f), os.path.join(d, f))
            rp = os.path.join(d, "..", f"gl-{os.getpid()}.json")
            r = subprocess.run([gl, "dir", d, "--no-banner", "--redact", "--report-format", "json", "--report-path", rp],
                               capture_output=True, text=True)
            found = json.load(open(rp)) if os.path.exists(rp) else []
            if os.path.exists(rp):
                os.remove(rp)
        if r.returncode not in (0, 1) or found:
            locs = sorted({x.get("File", "?").replace(d + "/", "") for x in found})
            raise PortError(f"secret scan: {len(found)} finding(s) in {locs[:10]} (gitleaks exit {r.returncode}); nothing was sent. "
                            "Remove the secret or exclude the file in .maracasignore.")
        return len(files)

    def prompt_vals(self, extra=None):
        vals = {"target": self.st["target"], "symbol": self.st["symbol"], "template": self.st["template"],
                "state": self.rel, "crate": self.st["crate"], "fn": TEMPLATE_FN.get(self.st["template"] or "", "?"),
                "decisions": "", "revision": "", "feedback": ""}
        vals.update(extra or {})
        return vals

    def agent(self, phase, prompt_name, allowed, extra=None, budget_phase=None):
        """One sandboxed agent session. Returns (result dict, copied files, refused files)."""
        bp = budget_phase or phase
        budget = self.allowance(bp)
        if budget < MIN_CALL:
            return None, [], []
        sb = self.sandbox()
        k = len([r for r in self.st["agent_runs"] if r["phase"] == bp]) + 1
        logdir = os.path.join(self.dir, "logs", f"{bp}-{k}")
        pend = self.st.get("agent_pending")
        if pend and pend["logdir"] == os.path.relpath(logdir, self.dir) and os.path.exists(os.path.join(logdir, "agent.json")):
            # The session finished but its files were not collected (e.g. a crash): collect it, don't pay for it again.
            from .sandbox import parse_result
            meta = json.load(open(os.path.join(logdir, "agent.meta.json"))) if os.path.exists(os.path.join(logdir, "agent.meta.json")) \
                else {"exit": None, "seconds": None, "budget": pend["budget"]}
            res = parse_result(open(os.path.join(logdir, "agent.json")).read(), meta)
            self.event(f"agent {prompt_name}: recovered the finished session from {os.path.relpath(logdir, self.dir)}")
            return self.finish_agent(sb, pend["work"], bp, prompt_name, allowed, extra, res, recovered=True)
        work, files = sb.prepare(self.root, f"{self.name}-{phase}")
        n = self.disclosure_scan(files)
        vals = self.prompt_vals(extra)
        prompt = open(os.path.join(HERE, "prompts", "common.md")).read() + "\n" + \
            open(os.path.join(HERE, "prompts", prompt_name)).read().format(**vals)
        self.event(f"agent {prompt_name} (budget ${budget:.2f}, {n} files sent after a clean secret scan)")
        self.st["agent_pending"] = {"logdir": os.path.relpath(logdir, self.dir), "work": work, "budget": budget}
        self.save()
        res = sb.agent(work, prompt, budget, logdir, model=self.st.get("model"), minutes=self.opts.get("agent_minutes", 150))
        return self.finish_agent(sb, work, bp, prompt_name, allowed, extra, res)

    def finish_agent(self, sb, work, bp, prompt_name, allowed, extra, res, recovered=False):
        vals = self.prompt_vals(extra)
        copied, refused = sb.collect(work, self.root, [a.format(**vals) for a in allowed])
        self.st["costs"][bp] = round(self.spent(bp) + res["cost_usd"], 4)
        rec = {"phase": bp, "prompt": prompt_name, "cost_usd": res["cost_usd"], "cost_reported": res["cost_reported"],
               "seconds": res["seconds"], "turns": res["turns"], "exit": res["exit"], "models": res["models"],
               "copied": copied, "refused": refused[:50], "said": (re.findall(r"^RESULT:\s*(\S+)", res["result"], re.M) or ["?"])[-1],
               "summary": (re.findall(r"^SUMMARY:\s*(.*)$", res["result"], re.M) or [""])[-1][:400]}
        rec["recovered"] = recovered
        self.st["agent_runs"].append(rec)
        self.st["agent_pending"] = None
        with open(os.path.join(self.dir, "costs.jsonl"), "a") as f:
            f.write(json.dumps({"t": utc(), **rec}) + "\n")
        self.event(f"agent done: {rec['said']}, ${res['cost_usd']:.2f}, {len(copied)} files copied back, {len(refused)} refused")
        return res, copied, refused

    def budget_decision(self, phase, why):
        k = len([e for e in self.st["events"] if e["what"].startswith(f"budget stop {phase}")])
        self.event(f"budget stop {phase}: {why}")
        self.decision(f"budget-{phase}-{k}", phase, "raise-budget",
                      f"{phase} used its budget (${self.spent(phase):.2f} of ${self.cap(phase):.2f}; run total ${self.spent():.2f} "
                      f"of ${self.st['budget_usd']:.2f}). Raise it, narrow the scope, or stop?",
                      [{"key": "raise", "label": "raise (note: phase=USD and/or total=USD)"},
                       {"key": "stop", "label": "stop the port here"}], "stop", why)
        self.st["await_budget"] = f"budget-{phase}-{k}"
        return phase

    def budget_answered(self, phase):
        key = self.st.get("await_budget")
        if not key:
            return None
        ans = self.answer(key)
        if not ans:
            return None
        self.st["await_budget"] = None
        if ans["answer"] == "stop":
            return "stopped"
        kv = dict(re.findall(r"(\w+)=([0-9.]+)", ans["note"]))
        if "phase" in kv:
            self.st["caps"][phase] = float(kv["phase"])
        if "total" in kv:
            self.st["budget_usd"] = float(kv["total"])
        self.event(f"budget raised: {phase} ${self.cap(phase):.2f}, total ${self.st['budget_usd']:.2f}")
        return phase

    # ---- scaffolding and checks
    def template_dir(self):
        d = os.path.join(TEMPLATES, self.st["template"])
        if not os.path.isdir(d):
            raise PortError(f"contract template {self.st['template']} not found in {TEMPLATES}: install Maracas from a clone "
                            "(`pip install -e .`), or set MARACAS_TEMPLATES to the clone's templates/ (docs/PORTING.md step 3)")
        return d

    def rename(self, text):
        c = self.st["crate"]
        for a, b in (("Rattle.worked.", f"Rattle.{c}."), ("worked::", f"{c}::"), ('"//worked"', f'"//{c}"'),
                     ('name = "worked"', f'name = "{c}"'), ('crate = "worked"', f'crate = "{c}"'), ("worked/", f"{c}/")):
            text = text.replace(a, b)
        return text

    def scaffold(self):
        """Copy the template into the repo root (crate renamed). Refuses to overwrite files that are not this port's."""
        src = self.template_dir()
        made = []
        for d, _, fs in os.walk(src):
            for f in fs:
                rel = os.path.relpath(os.path.join(d, f), src)
                if rel.startswith(("third_party", "bazel-")) or f == "README.md" and d == src:
                    continue
                dst_rel = self.rename(rel)
                dst = os.path.join(self.root, dst_rel)
                text = open(os.path.join(d, f), encoding="utf-8").read()
                if f in (".gitignore", ".bazelignore") and os.path.exists(dst):
                    have = open(dst).read().splitlines()
                    add = [l for l in text.splitlines() if l and l not in have]
                    if add:
                        open(dst, "a").write(("\n" if have and have[-1] else "") + "\n".join(add) + "\n")
                    continue
                if os.path.exists(dst):
                    raise PortError(f"{dst_rel} exists: the port needs a repository root without it (one port per repo in v0.1)")
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                open(dst, "w", encoding="utf-8").write(self.rename(text))
                made.append(dst_rel)
        link = os.path.join(self.root, "third_party")
        if self.st.get("rattle") and not os.path.lexists(link):
            os.symlink(self.st["rattle"], link)
        self.st["scaffolded"] = made
        self.event(f"scaffolded {len(made)} files from template {self.st['template']}")

    def cfg(self):
        return parse(open(os.path.join(self.root, "maracas.toml")).read(), "maracas.toml")

    def check_tree(self, targets, label, artifact=False):
        """Hatch scan, policies and a cold proof of `targets` on a copy of the working tree. Returns (ok, detail, artifact)."""
        from ..backends.rattle import prove, scan, shutdown
        from ..policies import run as policies
        cfg = self.cfg()
        cfg["proof"] = dict(cfg["proof"], targets=targets)
        if not artifact:
            cfg["proof"].pop("verdict", None)
            cfg["proof"].pop("artifact", None)
        cfg["proof"]["scan"] = ["spec/**", f"{self.st['crate']}/**"]
        drift = self.driver_drift()
        if drift:
            return False, f"driver/ differs from the template ({drift}); it is not the agents' to change", None
        work = tempfile.mkdtemp(prefix=f"maracas-port-{label}-")
        tree = os.path.join(work, "tree")
        files = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=self.root,
                               capture_output=True, text=True, check=True).stdout.split("\0")
        for f in files:
            if f and not f.startswith(("third_party/", ".maracas/")) and os.path.isfile(os.path.join(self.root, f)):
                os.makedirs(os.path.dirname(os.path.join(tree, f)), exist_ok=True)
                shutil.copy2(os.path.join(self.root, f), os.path.join(tree, f))
        os.symlink(os.path.realpath(os.path.join(self.root, "third_party")), os.path.join(tree, "third_party"))
        log = os.path.join(self.dir, f"{label}.log")
        t0 = time.time()
        try:
            scan(tree, cfg)
            pol = policies(tree, cfg)
            art, detail, _ = prove(tree, work, log, cfg)
            keep = None
            if art:
                keep = os.path.join(self.dir, "build", "driver")
                os.makedirs(os.path.dirname(keep), exist_ok=True)
                shutil.copy(art, keep)
            return True, f"{detail}; policies: {pol}; {round(time.time() - t0, 1)} s", keep
        except Reject as e:
            with open(log, "a") as f:   # the agent's feedback (failing_goals) reads this log, also for a rejection before bazel ran
                f.write(f"\nerror: rejected: {e}\n")
            return False, str(e), None
        finally:
            shutdown(tree, work)
            subprocess.run(["chmod", "-R", "u+w", work], capture_output=True)
            shutil.rmtree(work, ignore_errors=True)

    def driver_drift(self):
        src = os.path.join(self.template_dir(), "driver")
        for d, _, fs in os.walk(src):
            for f in fs:
                rel = os.path.relpath(os.path.join(d, f), self.template_dir())
                mine = os.path.join(self.root, rel)
                if not os.path.exists(mine) or open(mine).read() != self.rename(open(os.path.join(d, f)).read()):
                    return rel
        return None

    def failing_goals(self, label, n=60):
        p = os.path.join(self.dir, f"{label}.log")
        if not os.path.exists(p):
            return ""
        lines = [l for l in open(p, errors="replace").read().splitlines() if l.startswith("error") or re.match(r"\s+goal ", l)
                 or l.startswith(" -->")]
        return "\n".join(lines[:n])

    # ---- P1
    def phase_P1(self):
        b = self.budget_answered("P1")
        if b:
            return b
        tdir = os.path.join(self.dir, "template")
        if not os.path.isdir(tdir):
            shutil.copytree(self.template_dir(), tdir, ignore=shutil.ignore_patterns("third_party", "bazel-*"))
        res, copied, _ = self.agent("P1", "p1.md", ["{state}/p1/*", "{state}/p1/**/*"])
        if res is None:
            return self.budget_decision("P1", "no budget left to characterize the original")
        qp = os.path.join(self.dir, "p1", "quirks.json")
        try:
            quirks = json.load(open(qp))
            assert isinstance(quirks, list)
            import tomllib
            from ..config import DIFF_SIDE
            tbl = tomllib.loads(open(os.path.join(self.dir, "p1", "diff.toml")).read())
            orig = tbl.get("diff", {}).get("original") or tbl.get("original")
            assert isinstance(orig, dict) and orig.get("adapter") in ("cshim", "cli", "batch"), "no [diff.original] with an adapter"
            bad = set(orig) - DIFF_SIDE
            assert not bad, f"unknown keys {sorted(bad)}"
        except Exception as e:
            self.event(f"P1 outputs incomplete ({type(e).__name__}: {str(e)[:200]})")
            if self.allowance("P1") >= MIN_CALL:
                return "P1"
            return self.budget_decision("P1", "P1 did not produce quirks.json and diff.toml")
        for q in quirks:
            qid = re.sub(r"[^a-z0-9-]", "-", str(q.get("id", "quirk")).lower())[:40]
            opts = [{"key": k, "label": {"match-original": "the contract matches the original",
                                         "follow-format": "the contract follows the documented format; declare the divergence",
                                         "reject": "the contract rejects these inputs"}.get(k, k)} for k in q.get("options", [])]
            if not opts:
                continue
            rec = q.get("recommendation") if q.get("recommendation") in [o["key"] for o in opts] else opts[0]["key"]
            self.decision(f"q-{qid}", "P1", "accept-divergence", f"Quirk {qid}: {q.get('summary', '')}", opts, rec,
                          f"{q.get('why', '')}\n\nEvidence: {q.get('evidence', '')}\n",
                          [os.path.join(self.rel, "p1", "quirks.json"), os.path.join(self.rel, "p1", "characterize.md")])
        self.st["quirks"] = [re.sub(r"[^a-z0-9-]", "-", str(q.get("id", "")).lower())[:40] for q in quirks]
        self.event(f"characterized: {len(quirks)} quirk(s)")
        return "P2"

    # ---- P2
    def phase_P2(self):
        b = self.budget_answered("P2")
        if b:
            return b
        rnd = self.st["p2_round"]
        if rnd and self.st.get("await_contract"):
            ans = self.answer(self.st["await_contract"])
            if ans:
                self.st["await_contract"] = None
                if ans["answer"] == "approve":
                    from ..gate import lock_text
                    cfg = self.cfg()
                    open(os.path.join(self.root, cfg["spec"]["lock"]), "w").write(lock_text(self.root, cfg))
                    self.event("contract approved and locked (spec/SPEC.lock)")
                    return "P3"
                if ans["answer"] == "stop":
                    return "stopped"
                self.st["revision_note"] = ans["note"]
        if not self.st.get("scaffolded"):
            self.scaffold()
            self.write_config()
        answered = []
        for q in self.st.get("quirks", []):
            d = self.answer(f"q-{q}")
            if d:
                answered.append(f"- {d['id']}: {d['question']} → **{d['answer']}**" + (f" ({d['note']})" if d["note"] else ""))
        api_before = self.api_signature()
        res, copied, refused = self.agent("P2", "p2.md",
                                          ["spec/format/specs/*.antt", "spec/format/proofs/*.antt", "spec/api/src/lib.rt",
                                           "{state}/p2/*"],
                                          {"decisions": "Quirk decisions:\n" + ("\n".join(answered) or "- none"),
                                           "revision": (f"The human asked for a revision: {self.st['revision_note']}"
                                                        if self.st.get("revision_note") else "")})
        if res is None:
            return self.budget_decision("P2", "no budget left to draft the contract")
        if self.api_signature() != api_before:
            self.restore_api()
            self.event("P2 changed the public signature: restored (an interface change is a human decision)")
        ok, detail, _ = self.check_tree(["//spec/format:reference"], f"p2-{rnd}")
        self.event(f"contract check: {'proved' if ok else 'FAILED'}: {detail[:300]}")
        if not ok:
            self.st["p2_round"] = rnd + 1
            return "P2" if self.allowance("P2") >= MIN_CALL else self.budget_decision("P2", "the contract does not prove: " + detail[:300])
        weak = self.weakness() if not self.st.get("skip_weakness") else "skipped (--skip-weakness)"
        self.st.setdefault("weakness", []).append(weak)
        self.event("spec-weakness check: " + weak[:200])
        self.st["p2_round"] = rnd + 1
        summ = os.path.join(self.dir, "p2", "CONTRACT.md")
        text = open(summ).read() if os.path.exists(summ) else "(the agent wrote no CONTRACT.md)"
        sizes = {p: sum(1 for _ in open(os.path.join(self.root, p))) for p in self.spec_files()}
        body = (f"{text}\n\n## Files ({sum(sizes.values())} lines)\n" + "".join(f"- `{p}`: {n}\n" for p, n in sizes.items()) +
                f"\n## Decisions it encodes\n" + ("\n".join(answered) or "- none") +
                f"\n\n## Spec-weakness check\n{weak}\n\n## Checks\n- `bazel build //spec/format:reference` from cold: {detail}\n"
                f"\n{LIMITS}\n")
        sfx = f"contract-{rnd}"
        self.decision(sfx, "P2", "contract-approval", f"Approve the contract for {self.st['symbol']} (spec/, "
                      f"{sum(sizes.values())} lines)? On approval it is locked.",
                      [{"key": "approve", "label": "approve and lock"}, {"key": "revise", "label": "revise (note: what to change)"},
                       {"key": "stop", "label": "stop"}], "approve", body,
                      [os.path.join(self.rel, "p2", "CONTRACT.md")] + list(sizes))
        self.st["await_contract"] = f"{sfx}"
        return "P2"

    def spec_files(self):
        out = []
        for d, _, fs in os.walk(os.path.join(self.root, "spec")):
            for f in fs:
                if f.endswith((".antt", ".rt")):
                    out.append(os.path.relpath(os.path.join(d, f), self.root))
        return sorted(out)

    def api_signature(self):
        p = os.path.join(self.root, "spec/api/src/lib.rt")
        return [l.strip() for l in open(p) if l.strip() and not l.strip().startswith("//")]

    def restore_api(self):
        p = os.path.join(self.root, "spec/api/src/lib.rt")
        open(p, "w").write(self.rename(open(os.path.join(self.template_dir(), "spec/api/src/lib.rt")).read()))

    def weakness(self):
        """A short agent tries to write a proving but wrong port; any such port is run through `maracas diff`."""
        snapshot = {}
        crate = self.st["crate"]
        for d, _, fs in os.walk(os.path.join(self.root, crate)):
            for f in fs:
                p = os.path.join(d, f)
                snapshot[p] = open(p, "rb").read()
        try:
            res, copied, _ = self.agent("P2w", "p2w.md", ["{crate}/src/*.rt", "{crate}/proofs/*.antt", "{state}/p2/weakness.md"])
            if res is None:
                return "not run: no budget"
            if not any(c.startswith(crate + "/") for c in copied):
                return f"The agent wrote no implementation (${res['cost_usd']:.2f}). Its notes: {self.rel}/p2/weakness.md"
            ok, detail, art = self.check_tree(["//spec/api", "//driver"], "p2w", artifact=True)
            if not ok:
                return f"The agent's attempt does not prove ({detail[:200]}); no weakness shown (${res['cost_usd']:.2f})."
            rep = self.diff(art, "p2w", budget=200000)
            if rep["undeclared"]:
                return (f"**WEAKNESS FOUND**: an implementation that proves the contract differs from the original on "
                        f"{rep['undeclared']} input(s) ({', '.join(rep['undeclared_by_class'])}); see {self.rel}/diff-p2w.json "
                        f"and {self.rel}/p2/weakness.md. Revise the contract before approving it.")
            return (f"The agent's implementation proves and agrees with the original on {rep['records']} records "
                    f"(${res['cost_usd']:.2f}); no weakness shown.")
        finally:
            # the weakness attempt never stays in the port
            for d, _, fs in os.walk(os.path.join(self.root, crate)):
                for f in fs:
                    p = os.path.join(d, f)
                    if p not in snapshot:
                        os.remove(p)
            for p, b in snapshot.items():
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, "wb").write(b)

    def write_config(self):
        t = os.path.join(self.root, "maracas.toml")
        text = self.rename(open(os.path.join(self.template_dir(), "maracas.toml")).read())
        import tomllib
        from ..decisions import _toml_value
        tomlp = os.path.join(self.dir, "p1", "diff.toml")
        tbl = tomllib.loads(open(tomlp).read()) if os.path.exists(tomlp) else {}
        o = tbl.get("diff", {}).get("original") or tbl.get("original") or {}
        orig = "[diff.original]\n" + "".join(f"{k} = {_toml_value(v)}\n" for k, v in o.items())
        run = "{artifact} batch {in} {out}"
        text += f"""
# `maracas diff`: the original vs the port's proved driver (docs/DIFF.md). Proposed by P1, checked in P4.
[diff]
seeds = [1, "fresh"]
inputs = {self.st['diff_inputs']}
ci_inputs = 200000
nightly_inputs = 10000000

{orig}

[diff.port]
adapter = "batch"
run = "{run}"
bazel_target = "//driver"
bazel_output = "driver/driver"

# On every change, after the proof: the CI diff on the proved driver (gate evidence; docs/CONFIG.md).
[evidence]
name = "diff"
run = "python3 -m maracas diff --ci --port {{artifact}} --seed {{seed}} --out {{out}}"
seeds = [1, "fresh"]
pass = "undeclared == 0"
"""
        open(t, "w").write(text)
        try:
            self.cfg()
        except ConfigError as e:
            raise PortError(f"maracas.toml from P1's diff.toml does not parse: {e}")

    # ---- P3
    def phase_P3(self):
        b = self.budget_answered("P3")
        if b:
            return b
        rnd = self.st["p3_round"]
        fb = ""
        if rnd:
            fb = ("The last attempt does not prove yet. Its failing goals and errors (from a cold build):\n```\n" +
                  self.failing_goals(f"p3-{rnd - 1}") + "\n```\nContinue from the files as they are.")
        if self.st.get("p4_feedback"):
            fb += "\n" + self.st["p4_feedback"]
        res, copied, refused = self.agent("P3", "p3.md", ["{crate}/src/*.rt", "{crate}/proofs/*.antt", "{state}/p3/*"],
                                          {"feedback": fb})
        if res is None:
            return self.budget_decision("P3", "no budget left; last failing goals:\n```\n" + self.failing_goals(f"p3-{rnd - 1}") + "\n```")
        ok, detail, art = self.check_tree(["//spec/api", "//driver"], f"p3-{rnd}", artifact=True)
        self.st["p3_round"] = rnd + 1
        self.event(f"proof check: {'PROVED' if ok else 'not yet'}: {detail[:300]}")
        if ok:
            self.st["proof"] = {"detail": detail, "round": rnd, "utc": utc()}
            self.st["artifact"] = os.path.relpath(art, self.root)
            self.st["p4_feedback"] = None
            return "P4"
        return "P3" if self.allowance("P3") >= MIN_CALL else self.budget_decision("P3", "the port does not prove yet:\n```\n" +
                                                                                   self.failing_goals(f"p3-{rnd}") + "\n```")

    # ---- P4
    def diff(self, artifact, label, budget=None):
        from ..diff import run as drun
        cfg = self.cfg()
        out = os.path.join(self.dir, f"diff-{label}.json")
        seeds = cfg["diff"].get("seeds") or [1, "fresh"]
        return drun(cfg, self.root, seeds, budget=budget or cfg["diff"].get("inputs"), port_artifact=artifact, out=out, label=label)

    def phase_P4(self):
        rnd = self.st["p4_round"]
        if self.st.get("await_divergence"):
            pend = [x for x in self.st["await_divergence"] if not self.answer(x)]
            if pend:
                return "P4"
            for x in self.st["await_divergence"]:
                d = self.answer(x)
                if d["answer"] == "stop":
                    return "stopped"
                if d["kind"] == "weaken-contract" and d["answer"] == "change":
                    self.st["revision_note"] = f"P4 found a spec gap ({d['id']}): {d['note'] or d['question']}"
                    self.st["await_divergence"] = None
                    self.st["p2_round"] += 1
                    return "P2"
                if d["kind"] == "accept-divergence" and d["answer"] == "accept":
                    self.allow(d)
                if d["kind"] == "protected-paths" and d["answer"] == "apply":
                    self.fix_adapter(d)
            self.st["await_divergence"] = None
        art = os.path.join(self.root, self.st["artifact"])
        rep = self.diff(art, f"p4-{rnd}")
        self.st["p4_round"] = rnd + 1
        self.st["diff"] = {k: rep[k] for k in ("inputs", "records", "outcomes", "declared", "undeclared", "undeclared_by_class", "seconds")}
        self.event(f"diff: {rep['inputs']} inputs, {rep['undeclared']} undeclared, declared {rep['declared']}")
        if rep["undeclared"] == 0:
            return "P6"
        os.makedirs(os.path.join(self.dir, "p4"), exist_ok=True)
        json.dump(rep["counterexamples"][:20], open(os.path.join(self.dir, "p4", "undeclared.json"), "w"), indent=2)
        res, copied, _ = self.agent("P4", "p4.md", ["{state}/p4/triage.json", "{state}/p4/classify.py", "{state}/p4/notes.md"])
        if res is None:
            return self.budget_decision("P4", f"{rep['undeclared']} undeclared divergences and no budget to triage them")
        try:
            tri = json.load(open(os.path.join(self.dir, "p4", "triage.json")))
        except Exception:
            tri = []
        waits = []
        for i, t in enumerate(tri):
            v = t.get("verdict")
            cls = re.sub(r"[^a-z0-9-]", "-", str(t.get("class", f"c{i}")).lower())[:30]
            if v == "intended":
                waits.append(self.decision(f"div-{rnd}-{cls}", "P4", "accept-divergence",
                    f"Declare the divergence `{cls}` ({t.get('kind')}) as intended" + (f" (quirk {t['decision']})" if t.get("decision") else "") + "?",
                    [{"key": "accept", "label": "declare it in [diff.allow], with the classifier"}, {"key": "stop", "label": "stop"}],
                    "accept", f"{t.get('explanation', '')}\n\nClassifier to review: {self.rel}/p4/classify.py\n",
                    [os.path.join(self.rel, "p4", "triage.json"), os.path.join(self.rel, "p4", "classify.py"),
                     os.path.join(self.rel, f"diff-p4-{rnd}.json")]) and f"div-{rnd}-{cls}")
            elif v == "spec-gap":
                waits.append(self.decision(f"gap-{rnd}-{cls}", "P4", "weaken-contract",
                    f"Spec gap `{cls}`: change the contract (back to P2 and a new approval)?",
                    [{"key": "change", "label": "revise the contract (note: how)"}, {"key": "stop", "label": "stop"}], "change",
                    f"{t.get('explanation', '')}\n\nProposed: {t.get('fix', '')}\n", [os.path.join(self.rel, "p4", "triage.json")]) and f"gap-{rnd}-{cls}")
            elif v == "adapter":
                waits.append(self.decision(f"adapter-{rnd}-{cls}", "P4", "protected-paths",
                    f"Fix the diff adapter for `{cls}` (maracas.toml [diff.original])?",
                    [{"key": "apply", "label": "apply the proposed table"}, {"key": "stop", "label": "stop"}], "apply",
                    f"{t.get('explanation', '')}\n\n```toml\n{t.get('fix', '')}\n```\n", [os.path.join(self.rel, "p4", "triage.json")]) and f"adapter-{rnd}-{cls}")
            else:
                self.st["p4_feedback"] = f"maracas diff found port bugs: {t.get('explanation', '')}"
        self.st["await_divergence"] = waits or None
        if not waits:
            return "P3" if self.st.get("p4_feedback") else self.budget_decision("P4", "triage gave no verdicts")
        self.event(f"triage opened {len(waits)} decision(s); the human applies accepted changes to maracas.toml (protected)")
        return "P4"

    def allow(self, d):
        """A human accepted a divergence: declare it in [diff.allow], labelled by the reviewed classifier."""
        cls = d["id"][len(self.name) + 1:].split("-", 2)[-1]   # NAME-div-ROUND-CLASS
        tri = {re.sub(r"[^a-z0-9-]", "-", str(t.get("class", "")).lower())[:30]: t
               for t in json.load(open(os.path.join(self.dir, "p4", "triage.json")))}
        t = tri.get(cls, {})
        path = os.path.join(self.root, "maracas.toml")
        text = open(path).read()
        clf = f'classifier = "python3 {self.rel}/p4/classify.py {{in}} {{orig}} {{out}}"'
        if "\nclassifier = " not in text:
            text = text.replace("\n[diff.original]", f"\n{clf}\n\n[diff.original]", 1)
        if f'\n[diff.allow.{cls.replace("-", "_")}]\n' not in text:   # idempotent: a resume after a crash must not add it twice
            text += (f'\n[diff.allow.{cls.replace("-", "_")}]\nkind = "{t.get("kind", "orig_accept_port_reject")}"\n'
                     f'class = "{t.get("class", cls)}"\ndecision = "{d["id"]}"\n')
        open(path, "w").write(text)
        self.cfg()
        self.event(f"declared divergence {cls} (decision {d['id']})")

    def fix_adapter(self, d):
        fix = re.search(r"```toml\n(.*?)\n```", d["_body"], re.S)
        if not fix:
            raise PortError(f"{d['id']}: no TOML table in the decision")
        path = os.path.join(self.root, "maracas.toml")
        text = open(path).read()
        i = text.index("[diff.original]")
        j = text.index("\n[", i + 1)
        table = fix.group(1).strip()
        if not table.startswith("[diff.original]"):
            table = "[diff.original]\n" + table
        open(path, "w").write(text[:i] + table + "\n" + text[j:])
        self.cfg()
        self.event(f"diff adapter fixed (decision {d['id']})")

    # ---- P6 (P5, optimizing, is off in this version)
    def phase_P6(self):
        from ..ci import install
        crate = self.st["crate"]
        files = install(self.root, github=True, gitlab=True, nightly=True, owner="@OWNER", dry=False)
        md = os.path.join(self.root, "MARACAS.md")
        decisions = [d for d in self.store.all() if d["id"].startswith(self.name + "-")]
        open(md, "w").write(
            f"# {self.st['symbol']}: a proved Rattle port\n\nThis repository has a Rattle port of `{self.st['symbol']}` "
            f"(`{self.st['target']}`) in `{crate}/`, proved against the contract in `spec/` on every change by `maracas check`.\n\n"
            f"- The contract: `spec/format/specs/` (reference model and contract), `spec/api/src/lib.rt` (the public function). "
            f"Human-owned: hash-pinned in `spec/SPEC.lock`; changing it needs a new approval.\n"
            f"- Behavior against the original: `maracas diff` on every change ({self.cfg()['diff'].get('ci_inputs')} inputs per "
            f"seed) and nightly ({self.cfg()['diff'].get('nightly_inputs')} per seed).\n"
            f"- Decisions ({len(decisions)}): `.maracas/decisions/` ({', '.join(d['id'] + '=' + (d['answer'] or 'open') for d in decisions)}).\n\n"
            f"{LIMITS}\n")
        files.append("MARACAS.md")
        br = f"maracas/port-{self.name}"
        patch = os.path.join(self.dir, "guard.patch")
        paths = sorted(set(self.st.get("scaffolded", []) + ["maracas.toml", "spec/SPEC.lock", "MARACAS.md"] + files +
                           [os.path.relpath(p, self.root) for p in self.glob(f"{crate}/**")] +
                           [os.path.relpath(p, self.root) for p in self.glob(".maracas/decisions/*.md")]))
        paths = [p for p in paths if os.path.isfile(os.path.join(self.root, p))]
        wt = tempfile.mkdtemp(prefix="maracas-guard-")
        try:
            head = subprocess.run(["git", "rev-parse", "--verify", "-q", "HEAD"], cwd=self.root, capture_output=True, text=True).stdout.strip()
            if head:
                subprocess.run(["git", "worktree", "add", "-q", "-B", br, wt, head], cwd=self.root, check=True, capture_output=True)
            else:
                raise PortError("the repository has no commit to branch from: commit once, then --resume")
            for p in paths:
                os.makedirs(os.path.dirname(os.path.join(wt, p)), exist_ok=True)
                shutil.copy2(os.path.join(self.root, p), os.path.join(wt, p))
            subprocess.run(["git", "add", "-A", "--", *paths], cwd=wt, check=True, capture_output=True)
            subprocess.run(["git", "-c", "user.name=maracas port", "-c", "user.email=port@maracas.invalid", "commit", "-q", "-m",
                            f"maracas port {self.name}: proved Rattle port of {self.st['symbol']}, contract, decisions and guard\n\n"
                            f"Proposed by `maracas port`; review before merging. {LIMITS}"], cwd=wt, check=True, capture_output=True)
            open(patch, "w").write(subprocess.run(["git", "format-patch", "-1", "--stdout"], cwd=wt, capture_output=True, text=True, check=True).stdout)
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", wt], cwd=self.root, capture_output=True)
            shutil.rmtree(wt, ignore_errors=True)
        self.st["guard"] = {"branch": br, "patch": os.path.relpath(patch, self.root), "files": len(paths)}
        self.event(f"guard proposed on local branch {br} and in {os.path.relpath(patch, self.root)} ({len(paths)} files); "
                   "nothing was pushed")
        self.report()
        return "done"

    def glob(self, pat):
        out = []
        for d, _, fs in os.walk(self.root):
            if "/.git" in d or "/third_party" in d:
                continue
            for f in fs:
                p = os.path.join(d, f)
                if fnmatch.fnmatchcase(os.path.relpath(p, self.root), pat):
                    out.append(p)
        return out

    def report(self):
        ds = [d for d in self.store.all() if d["id"].startswith(self.name + "-")]
        human = [d for d in ds if d.get("answered_by") == "human" or d.get("human_only")]
        rep = {"name": self.name, "target": self.st["target"], "symbol": self.st["symbol"], "template": self.st["template"],
               "phase": self.st["phase"], "started_utc": self.st["started_utc"], "report_utc": utc(),
               "phase_seconds": self.st["phase_seconds"], "cost_usd": round(self.spent(), 4), "costs_by_phase": self.st["costs"],
               "cost_all_reported": all(r["cost_reported"] for r in self.st["agent_runs"]), "agent_runs": len(self.st["agent_runs"]),
               "models": sorted({m for r in self.st["agent_runs"] for m in r["models"]}),
               "decisions_asked": len(human), "decisions": [{k: d[k] for k in ("id", "kind", "answer", "answered_by")} for d in ds],
               "proof": self.st.get("proof"), "diff": self.st.get("diff"), "guard": self.st.get("guard"),
               "weakness": self.st.get("weakness"), "p2_rounds": self.st["p2_round"], "p3_rounds": self.st["p3_round"], "p4_rounds": self.st["p4_round"]}
        json.dump(rep, open(os.path.join(self.dir, "report.json"), "w"), indent=2)
        return rep


def main(argv=None):
    ap = argparse.ArgumentParser(prog="maracas port", description=__doc__.split("\n\n")[0])
    ap.add_argument("target", nargs="?", help="PATH:SYMBOL, a C file and the function to port")
    ap.add_argument("--name")
    ap.add_argument("--resume", metavar="NAME")
    ap.add_argument("--status", metavar="NAME")
    ap.add_argument("--template", choices=sorted(TEMPLATE_FN))
    ap.add_argument("--crate")
    ap.add_argument("--budget", type=float, default=60.0, help="USD cap for the whole port (default 60)")
    ap.add_argument("--model")
    ap.add_argument("--sandbox", default="user:maracas-port")
    ap.add_argument("--notify", help="shell command run when a blocking decision opens ($MARACAS_DECISION, $MARACAS_QUESTION)")
    ap.add_argument("--gitleaks")
    ap.add_argument("--rattle", help="a Rattle checkout's parent dir, linked as third_party/ (holds rattle/)")
    ap.add_argument("--diff-inputs", type=int, default=1000000)
    ap.add_argument("--skip-weakness", action="store_true")
    ap.add_argument("-I", dest="include", action="append", default=[])
    ap.add_argument("--cflags", default="")
    a = ap.parse_args(argv)
    from ..gate import repo_root
    root = repo_root()
    try:
        if a.status:
            p = Port(root, a.status)
            if not p.st:
                print(f"no port {a.status}")
                return 2
            print(json.dumps(p.report(), indent=2))
            return 0
        if a.resume:
            p = Port(root, a.resume)
            if not p.st:
                raise PortError(f"no port {a.resume}")
            return p.run()
        if not a.target or not a.name:
            ap.error("give PATH:SYMBOL and --name, or --resume NAME")
        path, _, sym = a.target.partition(":")
        p = Port(root, a.name)
        p.start(path, sym or None, a)
        return p.run()
    except PortError as e:
        print(f"maracas port: {e}", file=sys.stderr)
        return 2
