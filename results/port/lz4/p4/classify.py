#!/usr/bin/env python3
"""Classifier for `maracas diff` (lz4 / LZ4_decompress_safe). It labels records; it decides nothing.

    python3 classify.py IN ORIG OUT

IN   the records, batch format: per record `cap:u32le len:u32le src[len]`
ORIG the original's outputs, batch format: per record `ok:u32le n:u32le out[n]`
OUT  written as one JSON list with one entry per record: a list of class names, `[]` when no class explains it.

Classes:
  empty-block-nibble-at-zero-capacity  (decision lz4-q-empty-block-nibble-at-zero-capacity, answered follow-format)
      cap == 0, the block is one byte, a token with 0 literals and a nonzero low nibble (0x01..0x0f), and the
      original rejected it. lib/lz4.c's outputSize == 0 early return only accepts the byte 0x00; the contract
      (spec/format/specs/Ref.antt `after_literals ... [] = stop (finish ...)`) ignores the last token's low nibble,
      so the port returns Ok(0). This labels the original's side only; the port is expected to return Ok with
      empty output there.
"""
import json
import struct
import sys

QUIRK = "empty-block-nibble-at-zero-capacity"


def read_records(path):
    data = open(path, "rb").read()
    i, out = 0, []
    while i < len(data):
        cap, n = struct.unpack_from("<II", data, i)
        i += 8
        out.append((cap, data[i:i + n]))
        i += n
    return out


def read_outputs(path):
    data = open(path, "rb").read()
    i, out = 0, []
    while i < len(data):
        ok, n = struct.unpack_from("<II", data, i)
        i += 8
        out.append((ok, data[i:i + n]))
        i += n
    return out


def classify(cap, src, orig_ok):
    classes = []
    if cap == 0 and len(src) == 1 and 0x01 <= src[0] <= 0x0F and not orig_ok:
        classes.append(QUIRK)
    return classes


def main(argv):
    if len(argv) != 4:
        sys.stderr.write("usage: classify.py IN ORIG OUT\n")
        return 2
    recs = read_records(argv[1])
    origs = read_outputs(argv[2])
    if len(recs) != len(origs):
        sys.stderr.write("classify.py: %d records but %d original outputs\n" % (len(recs), len(origs)))
        return 1
    labels = [classify(cap, src, ok) for (cap, src), (ok, _) in zip(recs, origs)]
    with open(argv[3], "w") as f:
        json.dump(labels, f)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
