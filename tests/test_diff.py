"""maracas diff on a toy component: the original reverses its input (reject if it doesn't fit); the port has a planted bug.
The diff must find it, call it undeclared, and minimize it to the one byte that triggers it."""
import os
import shutil
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from maracas.diff import run  # noqa: E402

ORIG_C = r'''
#include <stddef.h>
int rev(const unsigned char *s, size_t n, unsigned char *d, size_t cap) {
  if (n > cap) return -1;
  for (size_t i = 0; i < n; i++) d[i] = s[n - 1 - i];
  return (int)n;
}
'''
PORT_PY = r'''#!/usr/bin/env python3
import struct, sys
data = open(sys.argv[2], "rb").read(); out = bytearray(); i = 0
while i < len(data):
    cap, n = struct.unpack_from("<II", data, i); s = data[i + 8:i + 8 + n]; i += 8 + n
    if n > cap:
        out += struct.pack("<II", 0, 0); continue
    r = bytes(reversed(s))
    if BUG and b"B" in s:          # the planted bug: a 'B' anywhere flips the first output byte
        r = bytes([r[0] ^ 1]) + r[1:]
    out += struct.pack("<II", 1, len(r)) + r
open(sys.argv[3], "wb").write(out)
'''


def setup(bug):
    d = tempfile.mkdtemp()
    open(os.path.join(d, "rev.c"), "w").write(ORIG_C)
    p = os.path.join(d, "port.py")
    open(p, "w").write(PORT_PY.replace("BUG", str(bug)))
    os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
    cfg = {"diff": {"max_input": 64, "cap_factor": 1, "cap_slack": 2, "shard_inputs": 500, "workers": 2,
                    "mix": {"random": 1.0},
                    "original": {"adapter": "cshim", "sources": ["rev.c"], "call": "rev(src, len, dst, cap)", "ok": "r >= 0", "n": "r",
                                 "headers": ["<stddef.h>"], "cflags": "-O1",
                                 "sanitize": [] if not shutil.which("cc") else ["address"]},
                    "port": {"adapter": "batch", "run": f"python3 {p} batch {{in}} {{out}}"}}}
    # a prototype, so the shim compiles
    open(os.path.join(d, "proto.h"), "w").write("#include <stddef.h>\nint rev(const unsigned char*, size_t, unsigned char*, size_t);\n")
    cfg["diff"]["original"]["cflags"] = "-O1 -include " + os.path.join(d, "proto.h")
    return d, cfg


@unittest.skipUnless(shutil.which("cc"), "needs a C compiler")
class Diff(unittest.TestCase):
    def test_clean_port_agrees(self):
        d, cfg = setup(False)
        rep = run(cfg, d, [1], budget=1000)
        self.assertEqual(rep["undeclared"], 0)
        self.assertEqual(rep["inputs"], 1000)
        self.assertGreater(rep["outcomes"].get("agree_accept", 0), 0)

    def test_bug_found_and_minimized(self):
        d, cfg = setup(True)
        rep = run(cfg, d, [1], budget=1000)
        self.assertGreater(rep["undeclared"], 0)
        self.assertIn("bytes_differ", rep["undeclared_by_class"])
        cex = rep["counterexamples"][0]
        self.assertEqual(cex["kind"], "bytes_differ")
        self.assertEqual(bytes.fromhex(cex["src"]), b"B")       # delta debugging reached the trigger

    def test_deterministic_per_seed(self):
        d, cfg = setup(True)
        a, b = run(cfg, d, [7], budget=600), run(cfg, d, [7], budget=600)
        self.assertEqual((a["records"], a["undeclared"]), (b["records"], b["undeclared"]))


if __name__ == "__main__":
    unittest.main()
