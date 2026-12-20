#!/usr/bin/env python3
"""agentbox: the only tools a sandboxed agent gets (M5 runs, and maracas port). An MCP server (stdio, JSON-RPC 2.0, one message per line) that runs every
command and file operation as an unprivileged user (sudo -u USER), inside that user's work directory.

Usage (as an MCP server in claude's --mcp-config): agentbox.py USER WORKDIR LOG
  USER     e.g. maracas-opt: no sudo, no git or GitHub credentials, no access to the main user's home (mode 750)
  WORKDIR  the agent's copy of the repo, owned by USER
  LOG      every call and its result, appended as JSON lines (for the audit)
The claude process itself runs with --tools "" (no built-in tools), so it can't touch files except through these.
"""
import json, os, subprocess, sys, time

USER, WORK, LOG = sys.argv[1], sys.argv[2], sys.argv[3]
HOME = f"/home/{USER}"
ENV = ["env", "-i", f"HOME={HOME}", f"USER={USER}", "PATH=/opt/maracas/bin:/usr/local/bin:/usr/bin:/bin", "LANG=C.UTF-8",
       "TMPDIR=" + os.path.join(HOME, "tmp")]
MAX_OUT = 30000

TOOLS = [
    {"name": "bash", "description": "Run a bash command in the repository copy (your working directory), as your sandbox user. "
     "Returns exit status, stdout and stderr (the last 30000 characters). timeout_seconds: default 600, at most 2400.",
     "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}, "timeout_seconds": {"type": "integer"}},
                     "required": ["command"]}},
    {"name": "read_file", "description": "Read a text file. Path relative to the repository copy, or absolute. Optional 1-based line offset and limit.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}},
                     "required": ["path"]}},
    {"name": "write_file", "description": "Create or overwrite a file with the given content. Path relative to the repository copy.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}},
    {"name": "edit_file", "description": "Replace old_text, which must occur exactly once in the file, with new_text.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}},
                     "required": ["path", "old_text", "new_text"]}},
]


def as_user(script, stdin=None, timeout=600):
    """Run `bash -c script` as USER in WORK. Returns (exit, stdout, stderr)."""
    cmd = ["sudo", "-n", "-u", USER, "-H", "--", *ENV, "bash", "-c", f"cd -- {json.dumps(WORK)} && umask 022 && {script}"]
    try:
        r = subprocess.run(cmd, input=stdin, capture_output=True, timeout=timeout)
        return r.returncode, r.stdout.decode(errors="replace"), r.stderr.decode(errors="replace")
    except subprocess.TimeoutExpired as e:
        subprocess.run(["sudo", "-n", "pkill", "-KILL", "-u", USER], capture_output=True)
        return 124, (e.stdout or b"").decode(errors="replace"), f"timed out after {timeout} s; every process of {USER} was killed"


def q(s):
    return "'" + s.replace("'", "'\\''") + "'"


def call(name, a):
    if name == "bash":
        t = max(1, min(int(a.get("timeout_seconds") or 600), 2400))
        code, out, err = as_user(a["command"], timeout=t + 5)
        text = f"exit {code}\n--- stdout\n{out[-MAX_OUT:]}\n--- stderr\n{err[-MAX_OUT // 3:]}"
        return text, False
    if name == "read_file":
        code, out, err = as_user(f"cat -- {q(a['path'])}")
        if code:
            return err or f"exit {code}", True
        lines = out.splitlines(keepends=True)
        off = max(1, int(a.get("offset") or 1))
        lim = int(a.get("limit") or 2000)
        body = "".join(f"{i:6}\t{l}" for i, l in enumerate(lines[off - 1: off - 1 + lim], off))
        return body[:MAX_OUT * 3] or "(empty)", False
    if name == "write_file":
        p = q(a["path"])
        code, _, err = as_user(f"mkdir -p -- \"$(dirname -- {p})\" && cat > {p}", stdin=a["content"].encode())
        return (err or f"exit {code}", True) if code else (f"wrote {len(a['content'])} characters to {a['path']}", False)
    if name == "edit_file":
        code, out, err = as_user(f"cat -- {q(a['path'])}")
        if code:
            return err or f"exit {code}", True
        n = out.count(a["old_text"])
        if n != 1:
            return f"old_text occurs {n} times in {a['path']}; it must occur exactly once", True
        new = out.replace(a["old_text"], a["new_text"], 1)
        code, _, err = as_user(f"cat > {q(a['path'])}", stdin=new.encode())
        return (err or f"exit {code}", True) if code else (f"edited {a['path']}", False)
    return f"unknown tool {name}", True


def log(entry):
    with open(LOG, "a") as f:
        f.write(json.dumps(entry) + "\n")


def send(msg):
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        m = json.loads(line)
        mid, meth = m.get("id"), m.get("method")
        if meth == "initialize":
            v = m.get("params", {}).get("protocolVersion", "2025-06-18")
            send({"jsonrpc": "2.0", "id": mid, "result": {"protocolVersion": v, "capabilities": {"tools": {}},
                                                          "serverInfo": {"name": "agentbox", "version": "1"}}})
        elif meth == "tools/list":
            send({"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}})
        elif meth == "tools/call":
            p = m["params"]
            t0 = time.time()
            try:
                text, err = call(p["name"], p.get("arguments") or {})
            except Exception as e:
                text, err = f"agentbox error: {type(e).__name__}: {e}", True
            log({"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "tool": p["name"], "args": p.get("arguments"),
                 "error": err, "seconds": round(time.time() - t0, 1), "result": text[:4000]})
            send({"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": text}], "isError": err}})
        elif meth == "ping":
            send({"jsonrpc": "2.0", "id": mid, "result": {}})
        elif mid is not None:
            send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"no method {meth}"}})


if __name__ == "__main__":
    main()
