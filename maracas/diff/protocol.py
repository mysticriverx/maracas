"""The batch protocol both sides of a diff speak (the LZ4 fuzz driver's, generalized):

    PROGRAM batch IN OUT
    IN : records  cap:u32le len:u32le src[len]
    OUT: per record  ok:u32le n:u32le out[n]      (ok = 1 accept, 0 reject; out is the first n bytes written)

A program that exits non-zero, dies on a signal, or exceeds the time limit has crashed or timed out on some record in the batch;
the runner splits the batch to find which.
"""
import struct

U32 = struct.Struct("<II")


def encode(records):
    """records: list of (cap, src bytes) → bytes"""
    out = bytearray()
    for cap, src in records:
        out += U32.pack(cap, len(src))
        out += src
    return bytes(out)


def decode_out(data, count):
    """→ list of (ok bool, out bytes); raises ValueError if short or malformed"""
    res, at = [], 0
    for _ in range(count):
        if at + 8 > len(data):
            raise ValueError("short output")
        ok, n = U32.unpack_from(data, at)
        at += 8
        if ok not in (0, 1) or at + n > len(data):
            raise ValueError("malformed output")
        res.append((ok == 1, bytes(data[at:at + n])))
        at += n
    if at != len(data):
        raise ValueError("trailing output")
    return res


def decode_in(data):
    res, at = [], 0
    while at < len(data):
        cap, n = U32.unpack_from(data, at)
        at += 8
        res.append((cap, bytes(data[at:at + n])))
        at += n
    return res
