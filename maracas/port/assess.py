"""P0: is this C function a good fit for a Rattle port today? Static and build-level facts only; no code is changed or sent anywhere.

It compiles the file with GCC's call-graph output (-fcallgraph-info=su), walks the graph from SYMBOL, and reports what the reachable
code does: external calls (I/O, threads, allocation, locale, time, randomness, environment), writable global state, indirect
calls, recursion, floating point (from the disassembly), stack use and size. The interface shape picks a contract template.
Blockers make it no-go; warnings cost score. The reasons are specific and name the function and the call.
"""
import json
import os
import re
import shlex
import subprocess
import tempfile

# External calls, by what they mean for a port. Anything else that is called and not defined is "unknown external".
EXTERNAL = {
    "network I/O": r"socket|connect|bind|listen|accept4?|send(to|msg)?|recv(from|msg)?|getaddrinfo|gethostbyname\w*|inet_\w+|poll|e?poll_\w+|select",
    "file I/O": r"f?open(at)?(64)?|fclose|fread|fwrite|fgets|fgetc|getc|fputs|fputc|putc|fprintf|vfprintf|fscanf|fseek\w*|ftell\w*|"
                r"read|write|pread|pwrite|close|lseek|stat|fstat|lstat|mmap|munmap|unlink|rename|mkdir|opendir|readdir|fflush|setvbuf|"
                r"ferror|feof|clearerr|fileno|rewind|tmpfile|remove",
    "console I/O": r"printf|puts|putchar|getchar|scanf|vprintf|perror",
    "threads": r"pthread_\w+|thrd_\w+|mtx_\w+|cnd_\w+|sem_\w+|__atomic_\w+|__sync_\w+",
    "allocation": r"malloc|calloc|realloc|free|aligned_alloc|posix_memalign|strdup|strndup|reallocarray",
    "locale": r"setlocale|localeconv|newlocale|uselocale|nl_langinfo|__ctype_b_loc|__ctype_tolower_loc|__ctype_toupper_loc|"
              r"strcoll|strxfrm|mbtowc|mbrtowc|wctomb|mbstowcs|towlower|towupper|is\w+_l",
    "time": r"time|clock|clock_gettime|gettimeofday|localtime\w*|gmtime\w*|mktime|strftime|nanosleep|sleep|usleep",
    "randomness": r"rand|random|srand|srandom|rand_r|drand48|lrand48|getrandom|arc4random\w*",
    "environment": r"getenv|secure_getenv|setenv|putenv|unsetenv",
    "process control": r"exit|_exit|abort|fork|exec\w*|system|popen|signal|sigaction|raise|kill|longjmp|setjmp|_setjmp|__longjmp_chk",
    "error state": r"__errno_location|strerror\w*",
    "floating-point math": r"sqrtf?l?|powf?l?|expf?l?|logf?l?|log2f?|log10f?|sinf?|cosf?|tanf?|floorf?|ceilf?|roundf?|fabsf?|fmodf?|ldexp|frexp|"
                           r"strtod|strtof|atof",
    "string parsing with locale": r"strtol|strtoul|strtoll|strtoull|atoi|atol|sscanf|strtoimax|strtoumax",
}
PURE = r"memcpy|memmove|memset|memcmp|memchr|strlen|strnlen|strcmp|strncmp|strchr|strrchr|strstr|strspn|strcspn|__stack_chk_fail|" \
       r"__memcpy_chk|__memmove_chk|__memset_chk|__strcpy_chk|strcpy|strncpy|__assert_fail|__builtin_\w+"
BLOCKERS = {"network I/O", "file I/O", "console I/O", "threads", "locale", "time", "randomness", "environment",
            "string parsing with locale"}
WARNINGS = {"allocation": 15, "process control": 10, "error state": 5, "floating-point math": 15}
FLOAT_INSN = re.compile(r"\b(v?(add|sub|mul|div|sqrt|min|max|cmp|ucomi|comi)[sp][sd]|cvt\w*(sd|ss|si2sd|si2ss)\w*|fld|fstp|fadd|fmul)\b")


def sh(*a, **k):
    return subprocess.run(a, capture_output=True, text=True, **k)


def parse_ci(path):
    """GCC .ci (VCG): node titles and edges. Returns (nodes, edges) with edges as (src, dst)."""
    text = open(path).read()
    nodes = {}
    for m in re.finditer(r'node:\s*\{\s*title:\s*"([^"]+)"\s*label:\s*"([^"]*)"', text):
        nodes[m.group(1)] = m.group(2)
    edges = [(m.group(1), m.group(2)) for m in re.finditer(r'edge:\s*\{\s*sourcename:\s*"([^"]+)"\s*targetname:\s*"([^"]+)"', text)]
    return nodes, edges


def plain(title):
    """GCC titles look like `file.c:name` or `name`; indirect calls are `__indirect_call`."""
    return title.split(":")[-1]


def prototype(src, symbol):
    text = re.sub(r"/\*.*?\*/|//[^\n]*", " ", src, flags=re.S)
    m = re.search(r"([A-Za-z_][\w\s\*]*?)\b" + re.escape(symbol) + r"\s*\(([^)]*)\)\s*\{", text)
    if not m:
        return None, []
    params = [p.strip() for p in m.group(2).split(",") if p.strip() and p.strip() != "void"]
    return " ".join(m.group(1).split()), params


def shape(ret, params):
    """Classify the interface: which contract template fits, or why none does."""
    ptr = [p for p in params if "*" in p]
    out_ptr = [p for p in ptr if "const" not in p.split("*")[0]]
    in_ptr = [p for p in ptr if "const" in p.split("*")[0]]
    bad = [p for p in params if re.search(r"\(\s*\*|FILE\s*\*|\bstruct\b|\bunion\b|\.\.\.|void\s*\*\s*\w*\s*$", p)]
    sizes = [p for p in params if re.search(r"\b(size_t|int|unsigned|long|uint\d+_t|int\d+_t)\b", p) and "*" not in p]
    size_out = [p for p in out_ptr if re.search(r"size_t\s*\*|int\s*\*|long\s*\*", p)]
    if bad:
        return None, f"parameter(s) {bad} are not bytes or integers (function pointers, FILE*, structs, void*, varargs)"
    bufs_out = [p for p in out_ptr if p not in size_out]
    if in_ptr and bufs_out and sizes:
        return "decoder", "byte input, byte output with a capacity: Ok(n) iff valid and fits, output = reference(input)"
    if in_ptr and not bufs_out and re.search(r"\b(int|bool|_Bool)\b", ret or ""):
        return "validator", "byte input, a yes/no or status result"
    if not ptr:
        return "pure", "integers in, integer out"
    if in_ptr and bufs_out:
        return "decoder", "byte input and output, capacity implicit: needs an explicit capacity in the port's interface"
    return None, f"unrecognized interface {ret} ({', '.join(params)})"


def assess(path, symbol=None, include=(), cflags=""):
    path = os.path.abspath(path)
    rep = {"target": path, "symbol": symbol, "language": None, "go": False, "score": 0, "blockers": [], "warnings": [],
           "facts": {}, "template": None, "narrow_candidates": []}
    if not path.endswith(".c"):
        rep["blockers"].append(f"language: only C sources (.c) are supported in v0.1, not {os.path.splitext(path)[1] or 'this file'}")
        return rep
    rep["language"] = "C"
    src = open(path, encoding="utf-8", errors="replace").read()
    with tempfile.TemporaryDirectory() as d:
        obj = os.path.join(d, "t.o")
        incs = [f"-I{os.path.dirname(path)}"] + [f"-I{os.path.abspath(i)}" for i in include]
        r = sh("gcc", "-c", "-O0", "-fno-inline", "-fcallgraph-info=su", "-fstack-usage", "-fdata-sections", *incs, *shlex.split(cflags), "-o", obj, path, cwd=d)
        if r.returncode:
            rep["blockers"].append("build: the file does not compile on its own (give include paths or flags): " + r.stderr.strip()[-600:])
            return rep
        cis = [f for f in os.listdir(d) if f.endswith(".ci")]
        nodes, edges = parse_ci(os.path.join(d, cis[0])) if cis else ({}, [])
        nm = sh("nm", obj).stdout.splitlines()
        defined = {l.split()[-1] for l in nm if len(l.split()) == 3 and l.split()[1] in "TtWw"}
        exported = {l.split()[-1] for l in nm if len(l.split()) == 3 and l.split()[1] in "TW"}
        data = [(l.split()[-1], l.split()[1]) for l in nm if len(l.split()) == 3 and l.split()[1] in "DdBbCcVv"]
        if not symbol:
            exported = sorted(s for s in defined if any(l.split()[1] == "T" and l.split()[-1] == s for l in nm if len(l.split()) == 3))
            rep["blockers"].append("no symbol given: pick one of " + ", ".join(exported[:30]))
            return rep
        if symbol not in defined:
            rep["blockers"].append(f"{symbol} is not defined in {os.path.basename(path)}")
            return rep
        graph = {}
        for a, b in edges:
            graph.setdefault(plain(a), set()).add(plain(b))
        reach, stack = set(), [symbol]
        while stack:
            f = stack.pop()
            if f in reach:
                continue
            reach.add(f)
            stack += [g for g in graph.get(f, ()) if g in defined or g == "__indirect_call"]
        internal = sorted(r_ for r_ in reach if r_ in defined)
        calls = {}
        for f in internal:
            for g in graph.get(f, ()):
                if g not in defined and g != "__indirect_call":
                    calls.setdefault(g, set()).add(f)
        # recursion: a cycle among reachable internal functions
        cyc = []
        color = {}

        def dfs(u, path_):
            color[u] = 1
            for v in graph.get(u, ()):
                if v in defined and v in reach:
                    if color.get(v) == 1:
                        cyc.append(path_[path_.index(v):] + [v] if v in path_ else [u, v])
                    elif not color.get(v):
                        dfs(v, path_ + [v])
            color[u] = 2
        dfs(symbol, [symbol])
        # floating point in the reachable code
        floats = []
        for f in internal:
            dis = sh("objdump", "-d", "--no-show-raw-insn", f"--disassemble={f}", obj).stdout
            if FLOAT_INSN.search(dis):
                floats.append(f)
        su = {}
        for f in os.listdir(d):
            if f.endswith(".su"):
                for line in open(os.path.join(d, f)):
                    parts = line.split("\t")
                    if len(parts) >= 2:
                        su[parts[0].split(":")[-1]] = int(parts[1])
        # writable globals referenced by reachable functions (relocations in their code)
        reloc = sh("objdump", "-dr", "--no-show-raw-insn", obj).stdout
        used_data = set()
        cur = None
        for line in reloc.splitlines():
            m = re.match(r"^[0-9a-f]+ <(.+)>:$", line)
            if m:
                cur = m.group(1)
                continue
            if cur in reach:
                for name, _ in data:
                    if re.search(r"R_X86_64_\w+\s+(\.(bss|data)(\.rel)?(\.local)?\.)?" + re.escape(name) + r"\b", line):
                        used_data.add(name)
    ret, params = prototype(src, symbol)
    tmpl, why = shape(ret, params) if ret is not None else (None, f"could not find the definition of {symbol}'s parameters")
    lines = len(src.splitlines())
    rep["facts"] = {"reachable_functions": internal, "external_calls": {k: sorted(v) for k, v in sorted(calls.items())},
                    "writable_globals_used": sorted(used_data), "recursion": cyc[:5], "floating_point_in": floats,
                    "indirect_calls_from": sorted(f for f in internal if "__indirect_call" in graph.get(f, ())),
                    "max_stack_frame_bytes": max((su.get(f, 0) for f in internal), default=0), "file_lines": lines,
                    "prototype": f"{ret} {symbol}({', '.join(params)})" if ret is not None else None}
    score = 100
    for ext, callers in sorted(calls.items()):
        if re.fullmatch(PURE, ext):
            continue
        cat = next((c for c, rx in EXTERNAL.items() if re.fullmatch(rx, ext)), None)
        where = ", ".join(sorted(callers))
        if cat in BLOCKERS:
            rep["blockers"].append(f"{cat}: {where} calls {ext}()")
        elif cat in WARNINGS:
            rep["warnings"].append(f"{cat}: {where} calls {ext}() (the port must do without it, or the contract must model it)")
            score -= WARNINGS[cat]
        else:
            rep["warnings"].append(f"unknown external: {where} calls {ext}(), defined in another file (include it in the target, or narrow scope)")
            score -= 10
    for g in sorted(used_data):
        rep["blockers"].append(f"global state: reachable code uses the writable global `{g}`")
    for f in rep["facts"]["indirect_calls_from"]:
        rep["blockers"].append(f"indirect call: {f} calls through a function pointer (callbacks are not byte-in/byte-out)")
    for c in cyc[:3]:
        rep["warnings"].append(f"recursion: {' → '.join(c)} (the port must be iterative: the gate's no_recursion policy)")
        score -= 10
    if floats:
        rep["warnings"].append(f"floating point in {', '.join(floats)} (Rattle models IEEE floats, but contracts over them are harder)")
        score -= 15
    if tmpl is None:
        rep["blockers"].append(f"interface: {why}")
    else:
        rep["template"] = {"name": tmpl, "why": why}
    if len(internal) > 25 or lines > 3000:
        rep["warnings"].append(f"size: {len(internal)} reachable functions, {lines} lines in the file (expect a long proof)")
        score -= 10
    rep["score"] = max(0, score - 40 * len(rep["blockers"]))
    rep["go"] = not rep["blockers"]
    # narrower targets: other defined functions whose own reachable code has none of the blockers above
    if rep["blockers"]:
        for f in sorted(defined - {symbol}):
            if f.startswith("_"):
                continue
            sub = assess_quick(f, graph, defined, calls_by=lambda g: g)
            if sub is not None:
                fr, fp = prototype(src, f)
                t, _ = shape(fr, fp) if fr is not None else (None, "")
                if t:
                    rep["narrow_candidates"].append({"symbol": f, "template": t, "prototype": f"{fr} {f}({', '.join(fp)})",
                                                     "exported": f in exported})
        rep["narrow_candidates"].sort(key=lambda c: (not c["exported"], c["symbol"]))
    return rep


def assess_quick(f, graph, defined, calls_by):
    """None if f reaches a blocking external call or an indirect call, else True. (Global state is checked by a full assess.)"""
    seen, st = set(), [f]
    while st:
        u = st.pop()
        if u in seen:
            continue
        seen.add(u)
        for v in graph.get(u, ()):
            if v == "__indirect_call":
                return None
            if v in defined:
                st.append(v)
            elif not re.fullmatch(PURE, v):
                cat = next((c for c, rx in EXTERNAL.items() if re.fullmatch(rx, v)), None)
                if cat in BLOCKERS or cat is None:
                    return None
    return True


def report_md(rep):
    verdict = "GO" if rep["go"] else "NO-GO"
    out = [f"# Fit for a Rattle port: **{verdict}** (score {rep['score']}/100)", "",
           f"- target: `{os.path.basename(rep['target'])}`" + (f", function `{rep['symbol']}`" if rep["symbol"] else "")]
    f = rep.get("facts") or {}
    if f.get("prototype"):
        out.append(f"- interface: `{f['prototype']}`")
    if rep.get("template"):
        out.append(f"- contract template: **{rep['template']['name']}** ({rep['template']['why']})")
    if f:
        out.append(f"- reachable: {len(f['reachable_functions'])} functions ({', '.join(f['reachable_functions'][:12])}); "
                   f"largest stack frame {f['max_stack_frame_bytes']} bytes")
    if rep["blockers"]:
        out += ["", "## Why not (blockers)"] + [f"- {b}" for b in rep["blockers"]]
    if rep["warnings"]:
        out += ["", "## Costs and risks (warnings)"] + [f"- {w}" for w in rep["warnings"]]
    if rep.get("narrow_candidates"):
        out += ["", "## Narrower targets with none of those blockers"] + \
               [f"- `{c['prototype']}` ({c['template']}{'' if c['exported'] else ', static: an internal helper'})"
                for c in rep["narrow_candidates"][:10]]
    out += ["", "This report is static: it reads the build, not the behavior. P1 probes the behavior."]
    return "\n".join(out) + "\n"


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="maracas assess")
    ap.add_argument("target", help="PATH[:SYMBOL]")
    ap.add_argument("-I", dest="include", action="append", default=[])
    ap.add_argument("--cflags", default="")
    ap.add_argument("--json", help="also write the report as JSON here")
    a = ap.parse_args(argv)
    path, _, sym = a.target.partition(":")
    rep = assess(path, sym or None, a.include, a.cflags)
    print(report_md(rep), end="")
    if a.json:
        with open(a.json, "w") as f:
            json.dump(rep, f, indent=2)
    return 0 if rep["go"] else 3
