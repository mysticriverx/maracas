"""Decisions, [diff.allow] and decisions, `maracas assess`, `maracas ci install`: the parts of M8 that need no prover."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from maracas.decisions import DecisionError, Store  # noqa: E402
from maracas.diff import DiffError, check_allow, declared  # noqa: E402

OPTS = [{"key": "accept", "label": "yes"}, {"key": "reject", "label": "no"}]


class Decisions(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.s = Store(self.d)

    def test_open_is_idempotent_and_blocks(self):
        a = self.s.open("x-1", "P1", "accept-divergence", "q?", OPTS, "accept", body="why")
        b = self.s.open("x-1", "P1", "accept-divergence", "other?", OPTS, "reject")
        self.assertEqual(a["question"], b["question"])
        self.assertEqual([d["id"] for d in self.s.pending_blocking("x-")], ["x-1"])

    def test_human_only(self):
        self.s.open("x-2", "P2", "contract-approval", "approve?", OPTS, "accept")
        with self.assertRaises(DecisionError):
            self.s.decide("x-2", "accept", by="agent")
        d = self.s.decide("x-2", "accept", note="read it")
        self.assertEqual((d["answer"], d["answered_by"]), ("accept", "human"))
        self.assertEqual(self.s.pending_blocking(), [])
        with self.assertRaises(DecisionError):
            self.s.decide("x-2", "reject")   # answered once

    def test_bad_option_and_id(self):
        self.s.open("x-3", "P1", "proceed", "go?", OPTS, "accept")
        with self.assertRaises(DecisionError):
            self.s.decide("x-3", "maybe")
        with self.assertRaises(DecisionError):
            self.s.open("../evil", "P1", "proceed", "q", OPTS, "accept")

    def test_round_trip_of_the_file(self):
        self.s.open("x-4", "P1", "accept-divergence", 'quotes " and \\ and ünïcode', OPTS, "accept", evidence=["a.txt"])
        self.assertEqual(self.s.get("x-4")["question"], 'quotes " and \\ and ünïcode')


class Allow(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.s = Store(self.d)
        self.s.open("d-1", "P4", "accept-divergence", "declare?", OPTS, "accept")
        self.cfg = {"allow": {"c": {"kind": "orig_accept_port_reject", "class": "c", "decision": "d-1"}}}

    def test_open_decision_declares_nothing(self):
        with self.assertRaises(DiffError):
            check_allow(self.cfg, self.d)

    def test_rejected_decision_declares_nothing(self):
        self.s.decide("d-1", "reject")
        with self.assertRaises(DiffError):
            check_allow(self.cfg, self.d)

    def test_accepted_decision_declares_its_class_only(self):
        self.s.decide("d-1", "accept")
        allow = check_allow(self.cfg, self.d)
        self.assertTrue(declared("orig_accept_port_reject", ["c"], allow))
        self.assertFalse(declared("orig_accept_port_reject", ["other"], allow))
        self.assertFalse(declared("orig_accept_port_reject", [], allow))
        self.assertFalse(declared("bytes_differ", ["c"], allow))

    def test_port_crash_never_declarable(self):
        self.s.decide("d-1", "accept")
        cfg = {"allow": {"c": {"kind": "port_crash", "decision": "d-1"}}}
        with self.assertRaises(DiffError):
            check_allow(cfg, self.d)


@unittest.skipUnless(shutil.which("gcc") and shutil.which("objdump"), "needs gcc and binutils")
class Assess(unittest.TestCase):
    SRC = r'''#include <stdio.h>
#include <string.h>
static int calls;
int load(const char *path, unsigned char *out, size_t cap) { FILE *f = fopen(path, "rb"); calls++; size_t n = fread(out, 1, cap, f); fclose(f); return (int)n; }
int sum(const unsigned char *s, size_t n) { int t = 0; for (size_t i = 0; i < n; i++) t += s[i]; return t; }
int fact(int n) { return n <= 1 ? 1 : n * fact(n - 1); }
static int (*hook)(int);
int callit(int x) { return hook(x); }
int dec(const unsigned char *s, size_t n, unsigned char *d, size_t cap) { if (n > cap) return -1; memcpy(d, s, n); return (int)n; }
'''

    def setUp(self):
        from maracas.port.assess import assess
        self.assess = assess
        self.p = os.path.join(tempfile.mkdtemp(), "t.c")
        open(self.p, "w").write(self.SRC)

    def test_io_and_globals_are_blockers(self):
        r = self.assess(self.p, "load")
        self.assertFalse(r["go"])
        text = " ".join(r["blockers"])
        for want in ("file I/O", "fopen", "global state", "calls"):
            self.assertIn(want, text)
        self.assertIn("sum", [c["symbol"] for c in r["narrow_candidates"]])

    def test_callback_is_a_blocker(self):
        r = self.assess(self.p, "callit")
        self.assertFalse(r["go"])
        self.assertTrue(any("indirect call" in b for b in r["blockers"]))

    def test_recursion_is_a_warning(self):
        r = self.assess(self.p, "fact")
        self.assertTrue(r["go"])
        self.assertTrue(any("recursion" in w for w in r["warnings"]))

    def test_decoder_shape(self):
        r = self.assess(self.p, "dec")
        self.assertTrue(r["go"])
        self.assertEqual(r["template"]["name"], "decoder")


class CiInstall(unittest.TestCase):
    def test_writes_and_never_overwrites(self):
        from maracas.ci import install
        d = tempfile.mkdtemp()
        w = install(d, owner="@someone")
        self.assertIn(".github/workflows/maracas.yml", w)
        self.assertIn(".gitlab/maracas.gitlab-ci.yml", w)
        gate = open(os.path.join(d, ".github/workflows/maracas.yml")).read()
        self.assertIn("pull_request:", gate)
        code = "\n".join(l.split("#")[0] for l in gate.splitlines())
        self.assertNotIn("pull_request_target", code)
        self.assertIn("contents: read", gate)
        self.assertIn("@someone", open(os.path.join(d, ".github/CODEOWNERS")).read())
        open(os.path.join(d, ".github/workflows/maracas.yml"), "w").write("mine\n")
        w2 = install(d)
        self.assertIn(".github/workflows/maracas.yml.maracas-proposed", w2)
        self.assertEqual(open(os.path.join(d, ".github/workflows/maracas.yml")).read(), "mine\n")

    def test_bare_owner_gets_at(self):
        from maracas.ci import install
        d = tempfile.mkdtemp()
        install(d, github=True, gitlab=False, owner="someone")
        self.assertIn(" @someone", open(os.path.join(d, ".github/CODEOWNERS")).read())


if __name__ == "__main__":
    unittest.main()


class Regressions(unittest.TestCase):
    def test_cflags_list_or_string(self):
        from maracas.diff.adapters import words
        self.assertEqual(words(["-O1", "-g"]), ["-O1", "-g"])
        self.assertEqual(words("-O1 -g"), ["-O1", "-g"])
        self.assertEqual(words(None, "-O2"), ["-O2"])

    def test_recovered_result_without_output_counts_the_budget(self):
        from maracas.port.sandbox import parse_result
        r = parse_result("", {"exit": None, "seconds": None, "budget": 35.0})
        self.assertEqual((r["cost_usd"], r["cost_reported"]), (35.0, False))
        r = parse_result('{"total_cost_usd": 1.5, "result": "RESULT: done"}', {"exit": 0, "seconds": 3, "budget": 35.0})
        self.assertEqual((r["cost_usd"], r["cost_reported"]), (1.5, True))
