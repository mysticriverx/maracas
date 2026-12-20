"""Run one agent session in the sandbox, and copy back only what the phase may produce.

Mode "user:NAME" (default "user:maracas-port"): the agent's tools run as an unprivileged local user through agentbox (stdio MCP),
in that user's copy of the branch; the claude client itself runs with no built-in tools (--tools ""), so it reaches files only
through agentbox. The user has no sudo, no git or GitHub credentials, and can't read the caller's home (agents/sandbox_setup.sh).
The toolchain is read-only at /opt/maracas/third_party (linked as third_party/ in the copy).
The user has no network (owner-match firewall rules; checked before every session). A container mode is not implemented.
"""
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

AGENTBOX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "agentbox.py")
TOOLS = ["mcp__agentbox__bash", "mcp__agentbox__read_file", "mcp__agentbox__write_file", "mcp__agentbox__edit_file"]


def sudo(*a, **k):
    return subprocess.run(["sudo", "-n", *a], check=True, capture_output=True, **k)


class Sandbox:
    def __init__(self, mode="user:maracas-port", toolchain="/opt/maracas/third_party"):
        kind, _, arg = mode.partition(":")
        if kind != "user":
            raise NotImplementedError(f"sandbox mode {kind!r}: only user:NAME runs in this version (docs/PORTING.md)")
        self.user, self.toolchain = arg or "maracas-port", toolchain
        self.home = f"/home/{self.user}"
        if subprocess.run(["id", self.user], capture_output=True).returncode:
            raise RuntimeError(f"sandbox user {self.user} does not exist: run scripts/port_sandbox_setup.sh (or agents/sandbox_setup.sh here)")
        for ipt in ("iptables", "ip6tables"):   # the sandbox user has no network (agents/sandbox_setup.sh)
            r = subprocess.run(["sudo", "-n", ipt, "-C", "OUTPUT", "-m", "owner", "--uid-owner", self.user, "!", "-o", "lo",
                                "-j", "REJECT"], capture_output=True)
            if r.returncode:
                raise RuntimeError(f"{self.user} has network ({ipt} rule missing, e.g. after a reboot): run scripts/port_sandbox_setup.sh (or agents/sandbox_setup.sh here)")

    def prepare(self, repo, name):
        """A fresh copy of the repo's working tree (tracked files, honoring .maracasignore), owned by the sandbox user."""
        work = f"{self.home}/work/{name}"
        subprocess.run(["sudo", "-n", "pkill", "-KILL", "-u", self.user], capture_output=True)
        sudo("rm", "-rf", work, f"{self.home}/tmp")
        self.clear_outputs()
        sudo("-u", self.user, "mkdir", "-p", work, f"{self.home}/tmp")
        files = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=repo, check=True,
                               capture_output=True, text=True).stdout.split("\0")
        ignore = read_ignore(repo)
        files = [f for f in files if f and not ignored(f, ignore) and not f.startswith("third_party/") and os.path.isfile(os.path.join(repo, f))]
        tarb = subprocess.run(["tar", "-C", repo, "--null", "-T", "-", "-cf", "-"], input="\0".join(files).encode(),
                              capture_output=True, check=True).stdout
        subprocess.run(["sudo", "-n", "-u", self.user, "tar", "-x", "-C", work], input=tarb, check=True)
        sudo("-u", self.user, "ln", "-sfn", self.toolchain, f"{work}/third_party")
        return work, files

    def collect(self, work, repo, allowed):
        """Copy back files under `allowed` globs that the agent created or changed. Returns (copied, refused)."""
        tarb = subprocess.run(["sudo", "-n", "-u", self.user, "tar", "-C", work, "--exclude=./third_party", "--exclude=./bazel-*",
                               "--exclude=__pycache__", "-cf", "-", "."], capture_output=True).stdout
        if len(tarb) > 256 << 20:
            raise RuntimeError(f"agent tree is {len(tarb) >> 20} MiB")
        snap = tempfile.mkdtemp(prefix="maracas-collect-")
        copied, refused = [], []
        try:
            subprocess.run(["tar", "-x", "-C", snap, "--no-same-owner", "--no-same-permissions"], input=tarb, check=True)
            for d, _, fs in os.walk(snap):
                for f in fs:
                    p = os.path.join(d, f)
                    rel = os.path.relpath(p, snap)
                    if os.path.islink(p) or not os.path.isfile(p):
                        continue
                    dst = os.path.join(repo, rel)
                    same = os.path.exists(dst) and open(dst, "rb").read() == open(p, "rb").read()
                    if same:
                        continue
                    if any(fnmatch.fnmatchcase(rel, g) for g in allowed):
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        shutil.copyfile(p, dst)
                        copied.append(rel)
                    else:
                        refused.append(rel)
            # Deletions: a file the agent was given, under an allowed glob, that is gone from its copy (e.g. a template proof
            # file it replaced). Files never sent (.maracasignore, third_party) are absent by design and are left alone.
            ignore = read_ignore(repo)
            given = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=repo,
                                   capture_output=True, text=True, check=True).stdout.split("\0")
            for rel in given:
                if not rel or ignored(rel, ignore) or rel.startswith("third_party/") or not os.path.isfile(os.path.join(repo, rel)):
                    continue
                if os.path.lexists(os.path.join(snap, rel)) or not any(fnmatch.fnmatchcase(rel, g) for g in allowed):
                    continue
                os.remove(os.path.join(repo, rel))
                copied.append(rel + " (deleted)")
        finally:
            shutil.rmtree(snap, ignore_errors=True)
        return sorted(copied), sorted(refused)

    def agent(self, work, prompt, budget, logdir, model=None, minutes=120):
        os.makedirs(logdir, exist_ok=True)
        cfgp = os.path.join(logdir, "mcp.json")
        json.dump({"mcpServers": {"agentbox": {"command": sys.executable,
                                               "args": [AGENTBOX, self.user, work, os.path.join(logdir, "tools.jsonl")]}}}, open(cfgp, "w"))
        empty = tempfile.mkdtemp(prefix="agent-cwd-")
        cmd = ["claude", "-p", prompt, "--output-format", "json", "--max-budget-usd", f"{budget:.2f}", "--tools", "",
               "--mcp-config", cfgp, "--strict-mcp-config", "--allowedTools", *TOOLS, "--setting-sources", ""]
        if model:
            cmd += ["--model", model]
        t0 = time.time()
        try:
            r = subprocess.run(cmd, cwd=empty, capture_output=True, text=True, timeout=minutes * 60)
            out, err, code = r.stdout, r.stderr, r.returncode
        except subprocess.TimeoutExpired as e:
            out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
            err, code = "timeout", 124
        subprocess.run(["sudo", "-n", "pkill", "-KILL", "-u", self.user], capture_output=True)
        shutil.rmtree(empty, ignore_errors=True)
        open(os.path.join(logdir, "agent.err"), "w").write(err[-20000:])
        open(os.path.join(logdir, "agent.json"), "w").write(out)
        meta = {"exit": code, "seconds": round(time.time() - t0, 1), "budget": budget}
        json.dump(meta, open(os.path.join(logdir, "agent.meta.json"), "w"))
        return parse_result(out, meta)

    def clear_outputs(self):
        """Delete the sandbox user's Bazel output bases (one per work copy; they are 3-8 GB each). Keeps `install`."""
        base = f"{self.home}/.cache/bazel/_bazel_{self.user}"
        r = subprocess.run(["sudo", "-n", "find", base, "-mindepth", "1", "-maxdepth", "1", "-type", "d", "!", "-name", "install"],
                           capture_output=True, text=True)
        for d in r.stdout.split():
            if re.fullmatch(re.escape(base) + r"/[0-9a-f]{32}", d):
                sudo("chmod", "-R", "u+w", d)
                sudo("rm", "-rf", d)

    def run_as(self, work, script, timeout=3600):
        """A command as the sandbox user in its copy (used by the orchestrator to re-check, never trusting the agent's word)."""
        env = ["env", "-i", f"HOME={self.home}", f"USER={self.user}", "PATH=/opt/maracas/bin:/usr/local/bin:/usr/bin:/bin",
               "LANG=C.UTF-8", f"TMPDIR={self.home}/tmp"]
        r = subprocess.run(["sudo", "-n", "-u", self.user, "-H", "--", *env, "bash", "-c", f"cd -- {json.dumps(work)} && {script}"],
                           capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout[-20000:], r.stderr[-20000:]


def parse_result(out, meta):
    try:
        res = json.loads(out)
    except ValueError:
        res = {}
    cost = res.get("total_cost_usd")
    return {"exit": meta["exit"], "seconds": meta["seconds"], "cost_usd": cost if cost is not None else meta["budget"],
            "cost_reported": cost is not None, "models": sorted((res.get("modelUsage") or {}).keys()),
            "turns": res.get("num_turns"), "result": res.get("result") or ""}


def read_ignore(repo):
    p = os.path.join(repo, ".maracasignore")
    if not os.path.exists(p):
        return []
    return [l.strip() for l in open(p) if l.strip() and not l.startswith("#")]


def ignored(path, pats):
    return any(fnmatch.fnmatchcase(path, p) or fnmatch.fnmatchcase(path, p.rstrip("/") + "/*") for p in pats)


def field(text, key):
    """The last `KEY: value` line of an agent's final message."""
    m = re.findall(rf"^{key}:\s*(.*)$", text, re.M)
    return m[-1].strip() if m else None
