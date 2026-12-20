#!/usr/bin/env python3
"""Valid LZ4 blocks for `maracas diff` (the [diff] generator): slices of the corpus compressed by C lz4 v1.11.1 (fast and HC
levels), plus synthetic data with long runs. Writes records len:u32le block[len].

  fuzz/gen_valid_lz4.py --seed S --count N --out FILE"""
import argparse, ctypes, glob, os, random, struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
lib = ctypes.CDLL(os.path.join(ROOT, "third_party/lz4-v1.11.1/lib/liblz4.so"))
lib.LZ4_compressBound.restype = ctypes.c_int


def compress(data, how):
    cap = lib.LZ4_compressBound(len(data))
    out = ctypes.create_string_buffer(cap)
    if how == 0:
        n = lib.LZ4_compress_default(data, out, len(data), cap)
    elif how < 4:
        n = lib.LZ4_compress_fast(data, out, len(data), cap, how * 8)
    else:
        n = lib.LZ4_compress_HC(data, out, len(data), cap, how)
    return out.raw[:n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--count", type=int, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    files = [open(p, "rb").read() for p in sorted(glob.glob(os.path.join(ROOT, "third_party/corpus/silesia/*")))]
    with open(a.out, "wb") as f:
        for _ in range(a.count):
            if files and rng.random() < 0.85:
                c = rng.choice(files)
                n = min(len(c), int(2 ** rng.uniform(0, 16)))
                i = rng.randrange(len(c) - n + 1)
                data = c[i:i + n]
            else:   # runs and short periods: long matches, offsets < 8
                period = rng.choice([1, 2, 3, 4, 7, 8, 9, 16])
                unit = rng.randbytes(period)
                data = (unit * (int(2 ** rng.uniform(0, 14)) // period + 1)) + rng.randbytes(rng.randrange(16))
            b = compress(data, rng.choice([0, 0, 1, 2, 3, 4, 9, 12]))
            f.write(struct.pack("<I", len(b)) + b)


if __name__ == "__main__":
    main()
