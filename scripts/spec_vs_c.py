#!/usr/bin/env python3
"""Test the spec (spec/format/specs/Lz4.antt, evaluated by AnTT) against C lz4's LZ4_decompress_safe.

Usage: scripts/spec_vs_c.py [--seed N] [--lz4 v1.11.1]
  → results/spec_vs_c.json (summary) and results/spec_vs_c.jsonl (one line per block)

One-sided rule (docs/SPEC.md):
  - spec gives some(out): C at capacity len(out) and len(out)+64 must return exactly out, and C at len(out)-1 must fail.
    Anything else is a REVERSE diff, which stops for the human.
  - spec gives none: C at capacity 65536 may still accept (the doc allows a decoder to reject these). Counted as c_only, by class.
The class of a c_only block comes from a small Python mirror with the strict rules relaxed. It only labels; it decides nothing.
"""
import argparse, json, os, random, re, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANTT = os.path.join(ROOT, "third_party/rattle/rattle/build/cargo/release/antt")
SPEC = os.path.join(ROOT, "spec/format/specs/Lz4.antt")
BIG = 65536


def build_tool(work, version):
    lib = os.path.join(ROOT, f"third_party/lz4-{version}/lib")
    exe = os.path.join(work, "lz4tool")
    subprocess.run(["cc", "-O1", "-g", "-fsanitize=address", "-I", lib, os.path.join(ROOT, "scripts/spec_check/lz4tool.c"),
                    os.path.join(lib, "lz4.c"), os.path.join(lib, "lz4hc.c"), "-o", exe], check=True)
    return exe


def run_tool(exe, args, lines):
    r = subprocess.run([exe] + args, input="\n".join(lines) + "\n", capture_output=True, text=True)
    if r.returncode != 0 or "ERROR: AddressSanitizer" in r.stderr:
        sys.exit(f"lz4tool {args} failed: {r.stderr[:2000]}")
    return r.stdout.splitlines()


def hx(b):
    return b.hex() if b else "-"


def c_decode(exe, queries):
    out = []
    for line in run_tool(exe, ["decode"], [f"{hx(b)} {cap}" for b, cap in queries]):
        ret, data = line.split(" ")
        out.append((int(ret), b"" if data == "-" else bytes.fromhex(data)))
    return out


def inputs(rng):
    text = open(os.path.join(ROOT, "third_party/lz4-v1.11.1/doc/lz4_Block_format.md"), "rb").read()
    ins = [b"", b"a", b"ab", b"abcd", b"abcde"]
    ins += [b"a" * k for k in list(range(1, 41)) + [64, 100, 1000]]
    ins += [(b"abcdefghi"[:p] * 200)[: 20 + 37 * p] for p in range(1, 10)]          # overlapping matches, periods 1..9
    ins += [text[: k] for k in (12, 13, 20, 64, 200, 700, 2000)]
    ins += [text[o: o + 300] for o in range(0, 3000, 500)]
    ins += [bytes(rng.randrange(256) for _ in range(rng.randrange(1, 64))) for _ in range(20)]  # incompressible
    ins += [bytes(rng.choice(b"ab") for _ in range(rng.randrange(13, 200))) for _ in range(20)]  # 2-letter
    return ins


def probes():
    a = bytes([0xE0]) + bytes(range(97, 111)) + bytes([8, 0, 0x20]) + b"xy"
    b = bytes([0x40]) + b"abcd" + bytes([0, 0, 0x80]) + b"STUVWXYZ"
    c = bytes([0x40]) + b"abcd" + bytes([4, 0, 0x80]) + b"STUVWXYZ"
    return [("A", a), ("B", b), ("C", c), ("empty0", b"\x00"), ("empty0F", b"\x0f"), ("noinput", b""),
            ("F0", b"\xf0"), ("lit1", b"\x10a"), ("lit1_ml", b"\x1fa"), ("rule2_4lits", bytes([0x40]) + b"abcd" + bytes([4, 0, 0x40]) + b"wxyz"),
            ("rule3_11", bytes([0x40]) + b"abcd" + bytes([4, 0, 0x70]) + b"STUVWXY"), ("rule3_12", c),
            ("offset_beyond", bytes([0x40]) + b"abcd" + bytes([5, 0, 0x80]) + b"STUVWXYZ"),
            ("trailing_byte", c + b"\x00"), ("offset_1byte", bytes([0x40]) + b"abcd" + bytes([4]))]


def mutants(rng, blocks, per):
    out = []
    for b in blocks:
        if not b:
            continue
        for _ in range(per):
            m = bytearray(b)
            kind = rng.randrange(4)
            if kind == 0:
                i = rng.randrange(len(m)); m[i] ^= 1 << rng.randrange(8)
            elif kind == 1:
                i = rng.randrange(len(m)); m[i] = rng.randrange(256)
            elif kind == 2:
                m = m[: rng.randrange(len(m))]
            else:
                m.insert(rng.randrange(len(m) + 1), rng.randrange(256))
            out.append(bytes(m))
    return out


def spec_eval(blocks, work):
    """Evaluate `decode` on each block with AnTT. Returns bytes or None per block."""
    proj = os.path.join(work, "spec")
    os.makedirs(os.path.join(proj, "src"), exist_ok=True)
    lib = os.path.join(ROOT, "third_party/rattle/antt/lib")
    json.dump({"name": "spec", "mounts": {"std": lib, "native": os.path.join(lib, "native")}, "native-extensions": ["nat"]},
              open(os.path.join(proj, "antt-project.json"), "w"))
    open(os.path.join(proj, "src/Lz4.antt"), "w").write(open(SPEC).read())
    open(os.path.join(proj, "src/Lib.antt"), "w").write("pub mod Lz4\npub mod V\n")
    with open(os.path.join(proj, "src/V.antt"), "w") as f:
        f.write("from Prim.Native.Nat use ℕ\nfrom std.List use List, [], ◌∷◌\nfrom std.Option use Option\nfrom spec.Lz4 use decode\n")
        for i, b in enumerate(blocks):
            lst = f"[ {', '.join(map(str, b))} ]" if b else "[]"
            f.write(f"pub v{i} : Option (List ℕ)\nv{i} = decode {lst}\n")
    chk = subprocess.run([ANTT, "check", "src"], cwd=proj, capture_output=True, text=True)
    if chk.returncode != 0:
        sys.exit(f"antt check failed: {chk.stdout[-3000:]}{chk.stderr[-3000:]}")
    res = []
    for i in range(len(blocks)):
        r = subprocess.run([ANTT, "nf", "--whole", "src/V.antt", f"v{i}"], cwd=proj, capture_output=True, text=True)
        val = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
        if r.returncode != 0 or not val.startswith("std.Option."):
            sys.exit(f"antt nf v{i} failed ({r.returncode}): {r.stdout[-500:]}{r.stderr[-500:]}")
        if val == "std.Option.none":
            res.append(None)
        else:
            assert val.startswith("std.Option.some "), val
            res.append(bytes(int(x) for x in re.findall(r"\d+", val[len("std.Option.some "):])))
    return res


def mirror(b, end_rules=True, offset0_zero=False):
    """Untrusted Python mirror of the spec, used only to label c_only blocks."""
    out, i, last = bytearray(), 0, None
    def field(bits, i):
        if bits != 15:
            return bits, i
        n = 15
        while True:
            if i >= len(b):
                return None, i
            n += b[i]; i += 1
            if b[i - 1] != 255:
                return n, i
    if not b:
        return None
    while True:
        if i >= len(b):
            return None
        tok = b[i]; i += 1
        n, i = field(tok >> 4, i)
        if n is None or i + n > len(b):
            return None
        out += b[i: i + n]; i += n
        if i == len(b):
            if end_rules:
                if last is None and not out and tok != 0:
                    return None
                if last is not None and (n < 5 or last + 12 > len(out)):
                    return None
            return bytes(out)
        if i + 2 > len(b):
            return None
        off = b[i] | b[i + 1] << 8; i += 2
        ml, i = field(tok & 15, i)
        if ml is None or off > len(out) or (off == 0 and not offset0_zero):
            return None
        last = len(out)
        for _ in range(ml + 4):
            out.append(out[len(out) - off] if off else 0)


def classify(b, c_out):
    if mirror(b, end_rules=False) == c_out:
        return "end_rules"
    if mirror(b, end_rules=True, offset0_zero=True) == c_out:
        return "offset0"
    if mirror(b, end_rules=False, offset0_zero=True) == c_out:
        return "end_rules+offset0"
    return "other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261219)
    ap.add_argument("--lz4", default="v1.11.1")
    ap.add_argument("--mutants", type=int, default=4)
    ap.add_argument("--random", type=int, default=200)
    a = ap.parse_args()
    t0 = time.time()
    rng = random.Random(a.seed)
    with tempfile.TemporaryDirectory() as work:
        exe = build_tool(work, a.lz4)
        ins = inputs(rng)
        named = [(n, b) for n, b in probes()]
        comp = []
        for level in (0, 9, 12):
            for raw, h in zip(ins, run_tool(exe, ["compress", str(level)], [hx(x) for x in ins])):
                comp.append((f"compress{level}", bytes.fromhex(h) if h != "-" else b"", raw))
        cases = [(n, b, None) for n, b in named] + comp
        cases += [("mutant", m, None) for m in mutants(rng, [c[1] for c in comp], a.mutants)]
        cases += [("random", bytes(rng.randrange(256) for _ in range(rng.randrange(1, 41))), None) for _ in range(a.random)]
        # dedupe, keep the first label
        seen, uniq = set(), []
        for c in cases:
            if c[1] not in seen:
                seen.add(c[1]); uniq.append(c)
        cases = uniq
        spec = spec_eval([c[1] for c in cases], work)
        q = []
        for (_, b, _), s in zip(cases, spec):
            q.append((b, BIG))
            if s is not None:
                q += [(b, len(s)), (b, len(s) + 64)] + ([(b, len(s) - 1)] if s else [])
        cres = iter(c_decode(exe, q))
        rows, summ = [], {"blocks": 0, "spec_ok": 0, "spec_none": 0, "agree_reject": 0, "reverse_diffs": 0,
                          "c_only": 0, "c_only_by_class": {}, "roundtrip_mismatch": 0}
        for (label, b, raw), s in zip(cases, spec):
            big = next(cres)
            row = {"label": label, "block": hx(b), "spec": None if s is None else hx(s), "c_big": big[0]}
            summ["blocks"] += 1
            if s is not None:
                summ["spec_ok"] += 1
                exact, more = next(cres), next(cres)
                less = next(cres) if s else None
                bad = [why for ok, why in [(exact == (len(s), s) or (not s and exact[0] == 0), "exact"),
                                           (more == (len(s), s) or (not s and more[0] == 0), "larger"),
                                           (big == (len(s), s) or (not s and big[0] == 0), "big"),
                                           (less is None or less[0] < 0, "smaller")] if not ok]
                if bad:
                    summ["reverse_diffs"] += 1; row["reverse"] = bad
                if raw is not None and s != raw:
                    summ["roundtrip_mismatch"] += 1; row["roundtrip_mismatch"] = True
            else:
                summ["spec_none"] += 1
                if big[0] >= 0:
                    cls = classify(b, big[1])
                    summ["c_only"] += 1; summ["c_only_by_class"][cls] = summ["c_only_by_class"].get(cls, 0) + 1
                    row["c_only"] = cls
                else:
                    summ["agree_reject"] += 1
                if raw is not None:
                    summ["roundtrip_mismatch"] += 1; row["roundtrip_mismatch"] = True
            rows.append(row)
        summ.update({"generated_by": "scripts/spec_vs_c.py", "seed": a.seed, "lz4": a.lz4,
                     "spec_sha256": subprocess.run(["sha256sum", SPEC], capture_output=True, text=True).stdout.split()[0],
                     "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seconds": round(time.time() - t0, 1),
                     "probes": {n: next(r["spec"] for r in rows if r["block"] == hx(b)) for n, b in named}})
    with open(os.path.join(ROOT, "results/spec_vs_c.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    json.dump(summ, open(os.path.join(ROOT, "results/spec_vs_c.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in summ.items() if k != "probes"}, indent=1))
    print("probes:", json.dumps(summ["probes"]))
    sys.exit(1 if summ["reverse_diffs"] or summ["roundtrip_mismatch"] else 0)


if __name__ == "__main__":
    main()
