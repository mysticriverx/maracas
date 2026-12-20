#!/usr/bin/env python3
"""The [diff] classifier for LZ4: labels a divergence by which relaxation of the spec explains C's answer.
An UNTRUSTED mirror (it only labels; it decides nothing): the same rules as fuzz/fuzz.c `mirror`/`classify`.

  fuzz/classify_lz4.py IN ORIG OUT      IN: diff records; ORIG: the original's outputs; OUT: one JSON list per record
Labels: ["end_rules"], ["offset0"], ["end_rules", "offset0"], or [] (unexplained: never declared)."""
import json, struct, sys

LIMIT = 1 << 24


def mirror(b, end_rules, offset0_zero):
    o, i, last, n = bytearray(), 0, -1, len(b)
    if n == 0:
        return None
    while True:
        if i >= n:
            return None
        tok = b[i]; i += 1
        lit = tok >> 4
        if lit == 15:
            while True:
                if i >= n:
                    return None
                lit += b[i]; i += 1
                if b[i - 1] != 255:
                    break
        if i + lit > n or len(o) + lit > LIMIT:
            return None
        o += b[i:i + lit]; i += lit
        if i == n:
            if end_rules:
                if last < 0 and len(o) == 0 and tok != 0:
                    return None
                if last >= 0 and (lit < 5 or last + 12 > len(o)):
                    return None
            return bytes(o)
        if i + 2 > n:
            return None
        off = b[i] | b[i + 1] << 8; i += 2
        ml = tok & 15
        if ml == 15:
            while True:
                if i >= n:
                    return None
                ml += b[i]; i += 1
                if b[i - 1] != 255:
                    break
        if off > len(o) or (off == 0 and not offset0_zero):
            return None
        if len(o) + ml + 4 > LIMIT:
            return None
        last = len(o)
        for _ in range(ml + 4):
            o.append(o[-off] if off else 0)


def classify(src, ok, out):
    if not ok or mirror(src, True, False) is not None:
        return []   # C rejected, or the strict spec accepts (then any difference is unexplained)
    for e, z, label in ((False, False, ["end_rules"]), (True, True, ["offset0"]), (False, True, ["end_rules", "offset0"])):
        if mirror(src, e, z) == out:
            return label
    return []


def main():
    fin, forig, fout = sys.argv[1:4]
    a, b = open(fin, "rb").read(), open(forig, "rb").read()
    i = j = 0
    with open(fout, "w") as f:
        while i < len(a):
            cap, n = struct.unpack_from("<II", a, i); src = a[i + 8:i + 8 + n]; i += 8 + n
            ok, m = struct.unpack_from("<II", b, j); out = b[j + 8:j + 8 + m]; j += 8 + m
            f.write(json.dumps(classify(src, ok == 1, out)) + "\n")


if __name__ == "__main__":
    main()
