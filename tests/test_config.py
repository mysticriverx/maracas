"""Unit tests for the parts of the gate that need no prover: config, globs, pass expressions, policies, scrubbing."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from maracas import policies  # noqa: E402
from maracas.config import ConfigError, eval_pass, matches, parse  # noqa: E402
from maracas.errors import Reject  # noqa: E402
from maracas.gate import scrubber  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIN = '''[spec]\npaths = ["spec/**"]\nlock = "spec/SPEC.lock"\n[paths]\neditable = ["c/src/*.rt"]\n[proof]\nbackend = "rattle"\ntargets = ["//spec/api"]\n'''


def tree(files):
    d = tempfile.mkdtemp()
    for p, text in files.items():
        os.makedirs(os.path.dirname(os.path.join(d, p)), exist_ok=True)
        open(os.path.join(d, p), "w").write(text)
    return d


class Config(unittest.TestCase):
    def test_examples_parse(self):
        for c in ("maracas.toml", "examples/hello-contract/maracas.toml"):
            p = os.path.join(ROOT, c)
            if os.path.exists(p):
                parse(open(p).read())

    def test_unknown_key_refused(self):
        with self.assertRaises(ConfigError):
            parse(MIN + "typo = 1\n")

    def test_lock_not_editable(self):
        with self.assertRaises(ConfigError):
            parse(MIN.replace('editable = ["c/src/*.rt"]', 'editable = ["spec/**"]'))

    def test_command_needs_run(self):
        with self.assertRaises(ConfigError):
            parse(MIN.replace('backend = "rattle"\ntargets = ["//spec/api"]', 'backend = "command"'))

    def test_no_stale_cache(self):
        with self.assertRaises(ConfigError):
            parse(MIN + "fresh_output_base = false\n")

    def test_pass_has_no_eval(self):
        with self.assertRaises(ConfigError):
            parse(MIN + '[evidence]\nrun = "x"\npass = "__import__(\'os\')"\n')


class Globs(unittest.TestCase):
    def test_star_stays_in_segment(self):
        self.assertTrue(matches("lz4rt/src/lib.rt", ["lz4rt/src/*.rt"]))
        self.assertFalse(matches("lz4rt/src/x/lib.rt", ["lz4rt/src/*.rt"]))
        self.assertFalse(matches("lz4rt/src/lib.rt.bak", ["lz4rt/src/*.rt"]))

    def test_double_star(self):
        self.assertTrue(matches("spec/a/b/c.antt", ["spec/**"]))
        self.assertTrue(matches("c/src/lib.rt", ["c/src/**/*.rt"]))
        self.assertFalse(matches("specx/a", ["spec/**"]))


class Pass(unittest.TestCase):
    def test_ops(self):
        self.assertTrue(eval_pass("diffs == 0", {"diffs": 0})[0])
        self.assertFalse(eval_pass("diffs == 0", {"diffs": 2})[0])
        self.assertFalse(eval_pass("diffs == 0", {})[0])          # missing key never passes
        self.assertTrue(eval_pass("a.b >= 3", {"a": {"b": 3}})[0])


class Policies(unittest.TestCase):
    def cfg(self, pol):
        c = parse(MIN)
        c["policy"] = pol
        return c

    def test_recursion_refused(self):
        t = tree({"c/src/lib.rt": "fn a(x: u8) -> u8 { b(x) }\nfn b(x: u8) -> u8 { a(x) }\n"})
        with self.assertRaises(Reject):
            policies.run(t, self.cfg({"no_recursion": {"crate": "c"}}))

    def test_fn_pointer_counts(self):
        t = tree({"c/src/lib.rt": "fn a(x: u8) -> u8 { let f = a; 0 }\n"})
        with self.assertRaises(Reject):
            policies.run(t, self.cfg({"no_recursion": {"crate": "c"}}))

    def test_acyclic_ok(self):
        t = tree({"c/src/lib.rt": "fn a(x: u8) -> u8 { b(x) }\n// a calls b\nfn b(x: u8) -> u8 { x }\n"})
        policies.run(t, self.cfg({"no_recursion": {"crate": "c"}}))

    def test_deps(self):
        t = tree({"c/BUILD.bazel": 'rattle_library(name = "c", deps = ["//spec/format:fmt", "@rattle//library/std"])\n'})
        with self.assertRaises(Reject):
            policies.run(t, self.cfg({"deps_allowlist": {"crate": "c", "allow": ["fmt"]}}))
        policies.run(t, self.cfg({"deps_allowlist": {"crate": "c", "allow": ["fmt", "std"]}}))

    def test_forbid(self):
        t = tree({"c/src/lib.rs": "fn f() { assume(false) }\n"})
        with self.assertRaises(Reject):
            policies.run(t, self.cfg({"forbid": [{"pattern": r"\bassume\(", "files": ["c/src/*.rs"]}]}))


class Scrub(unittest.TestCase):
    def test_paths_and_home(self):
        work = os.path.join(tempfile.gettempdir(), "gate-test-work")
        s = scrubber(work, "/srv/repo")
        out = s(work + "/tree/x and /srv/repo/y and " + os.path.expanduser("~") + "/z")
        self.assertNotIn(work, out)
        self.assertNotIn("/srv/repo", out)
        self.assertNotIn(os.path.expanduser("~") + "/", out)


if __name__ == "__main__":
    unittest.main()
