"""Inputs for a diff, deterministic per (seed, shard): random bytes, the user's corpus, valid inputs from the user's generator,
and mutations of valid inputs. Mutations know no format: bit flips, byte sets to boundary values, truncation, extension,
splices, inserted and deleted ranges, duplicated ranges, and runs of 0xFF / 0x00 (which hit most length fields)."""
import glob
import os
import random
import struct
import subprocess

BOUNDARY = [0x00, 0x01, 0x0F, 0x10, 0x7F, 0x80, 0xF0, 0xFE, 0xFF]


def loglen(rng, top):
    """Lengths spread over orders of magnitude, so short inputs are common."""
    if top <= 0:
        return 0
    return min(top, int(2 ** rng.uniform(0, max(1.0, top.bit_length()))) - 1)


def load_corpus(root, globs, max_input):
    files = []
    for g in globs or []:
        for p in sorted(glob.glob(os.path.join(root, g))):
            if os.path.isfile(p):
                files.append(open(p, "rb").read())
    return files


def run_generator(cmd, root, seed, count, work):
    """The user's generator: `cmd` with {seed} {count} {out}; writes records len:u32le data[len] (valid inputs)."""
    out = os.path.join(work, f"valid_{seed}.bin")
    argv = [a.replace("{seed}", str(seed)).replace("{count}", str(count)).replace("{out}", out) for a in cmd]
    subprocess.run(argv, cwd=root, check=True, capture_output=True, timeout=3600)
    data, at, res = open(out, "rb").read(), 0, []
    while at + 4 <= len(data):
        (n,) = struct.unpack_from("<I", data, at)
        res.append(data[at + 4:at + 4 + n])
        at += 4 + n
    os.unlink(out)
    return res


def mutate(rng, b, pool, max_input):
    b = bytearray(b)
    for _ in range(1 + loglen(rng, 8)):
        k = rng.randrange(10)
        n = len(b)
        if k == 0 and n:                                   # bit flip
            i = rng.randrange(n); b[i] ^= 1 << rng.randrange(8)
        elif k == 1 and n:                                 # boundary byte
            b[rng.randrange(n)] = rng.choice(BOUNDARY)
        elif k == 2 and n:                                 # truncate
            del b[rng.randrange(n):]
        elif k == 3:                                       # extend with random bytes
            b += rng.randbytes(loglen(rng, 64))
        elif k == 4 and pool:                              # splice with another valid input
            o = rng.choice(pool)
            i, j = rng.randrange(n + 1), rng.randrange(len(o) + 1)
            b = b[:i] + o[j:]
        elif k == 5 and n:                                 # delete a range
            i = rng.randrange(n); del b[i:i + loglen(rng, 32) + 1]
        elif k == 6:                                       # insert random bytes
            i = rng.randrange(n + 1); b[i:i] = rng.randbytes(loglen(rng, 32) + 1)
        elif k == 7 and n:                                 # duplicate a range
            i = rng.randrange(n); j = min(n, i + loglen(rng, 64) + 1); b[j:j] = b[i:j]
        elif k == 8 and n:                                 # a run of 0xFF or 0x00 (length fields)
            i = rng.randrange(n); b[i:i + 1] = bytes([rng.choice([0xFF, 0x00])]) * (loglen(rng, 300) + 1)
        elif k == 9 and n >= 2:                            # swap two bytes
            i, j = rng.randrange(n), rng.randrange(n); b[i], b[j] = b[j], b[i]
    return bytes(b[:max_input])


class Inputs:
    def __init__(self, cfg, root, work):
        self.cfg, self.root, self.work = cfg, root, work
        self.max_input = cfg.get("max_input", 1 << 16)
        self.mix = cfg.get("mix", {"random": 0.2, "mutated": 0.5, "valid": 0.3})
        self.corpus = load_corpus(root, cfg.get("corpus"), self.max_input)

    def shard(self, seed, shard, count):
        """→ list of (kind, bytes), `count` of them."""
        rng = random.Random(f"{seed}:{shard}")
        valid = []
        if self.cfg.get("generator"):
            gen = self.cfg["generator"]
            import shlex
            valid = run_generator(shlex.split(gen), self.root, (seed * 1009 + shard) & 0x7FFFFFFF,
                                  max(16, int(count * (self.mix.get("valid", 0) + self.mix.get("mutated", 0)) / 4) + 1), self.work)
        for c in self.corpus:                              # corpus slices count as valid-looking inputs too
            for _ in range(4):
                i = rng.randrange(len(c) + 1)
                valid.append(c[i:i + loglen(rng, self.max_input)])
        kinds = [k for k in ("random", "mutated", "valid") if self.mix.get(k)]
        weights = [self.mix[k] for k in kinds]
        out = []
        for _ in range(count):
            k = rng.choices(kinds, weights)[0]
            if k == "random" or not valid:
                out.append(("random", rng.randbytes(loglen(rng, min(4096, self.max_input)))))
            elif k == "valid":
                out.append(("valid", rng.choice(valid)[:self.max_input]))
            else:
                out.append(("mutated", mutate(rng, rng.choice(valid), valid, self.max_input)))
        return out
