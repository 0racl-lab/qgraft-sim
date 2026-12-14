# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""Unit tests for the building blocks, plus a quick end-to-end run in both modes."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from qgsim import merkle, crypto                              # noqa: E402
from qgsim import contract as C                                # noqa: E402
from qgsim.world import World                                  # noqa: E402
from qgsim.steps import run_steps                              # noqa: E402
from qgsim.backends import TernaryBackend                      # noqa: E402

from qgsim.contract import VERSIONS                              # noqa: E402


class TestCrypto(unittest.TestCase):
    def test_ed25519_rfc8032_vector_1(self):
        sk = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
        signer = crypto.Ed25519Signer(sk)
        self.assertEqual(signer.public.hex(), "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
        sig = signer.sign(b"")
        self.assertEqual(sig.hex(), "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
                                    "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")
        self.assertTrue(crypto.ed25519_verify(signer.public, b"", sig))
        self.assertFalse(crypto.ed25519_verify(signer.public, b"x", sig))

    def test_fast_signer_rejects_other_messages(self):
        s = crypto.FastSigner(b"k" * 32)
        sig = s.sign(b"m")
        self.assertTrue(crypto.verify(s.public, b"m", sig))
        self.assertFalse(crypto.verify(s.public, b"n", sig))


class TestMerkle(unittest.TestCase):
    def test_every_leaf_proves_and_tampering_fails(self):
        for n in range(1, 18):
            leaves = [crypto.h("leaf", i) for i in range(n)]
            root = merkle.root(leaves)
            for i in range(n):
                p = merkle.proof(leaves, i)
                self.assertTrue(merkle.verify(leaves[i], i, p, root))
                self.assertFalse(merkle.verify(crypto.h("other"), i, p, root))


class TestEngine(unittest.TestCase):
    def test_ternary_answers_are_deterministic(self):
        a, b = TernaryBackend(), TernaryBackend()
        prompts = ["23+45=", "91-17=", "05+05=", "50-49="]
        self.assertEqual([a.run(p, 3) for p in prompts], [b.run(p, 3) for p in prompts])


class TestContractRules(unittest.TestCase):
    def setUp(self):
        self.w = World(seed="unit", sig_kind="fast")
        c = self.w.contract
        p = crypto.h("p")
        self.w.fund(p, 10 ** 12)
        sha = self.w.oracles.host_sized("x", 100)
        out = c.invoke("ProposeModel", p, c.modelDeposit + self.w.oracles.content_fee, shardSha256=[sha],
                       shardCount=1, specHash=crypto.h("spec"), creator=crypto.h("cr"), creatorBps=500,
                       licence=C.LICENCE_MIT, shortName="m")
        self.mid = out["modelId"]
        self.w.advance(3)
        c.SetShareholderProposal(C.VAR_ACTIVATE_MODEL, self.mid)
        c.END_EPOCH()

    def test_fee_split_adds_up(self):
        c = self.w.contract
        self.w.operator("op")
        n, _ = self.w.add_node("n", "op")
        c.invoke("SetHosting", n.id, modelId=self.mid, askPerKiloToken=1000)
        split = c._split_fee(12345, self.mid, C.NO_LINEAGE, n.index, False)
        self.assertEqual(sum(split.values()), 12345)
        self.assertEqual(split["toNode"], 12345 * 6000 // 10000)
        self.assertTrue(self.w.ledger.conserved())

    def test_operator_cap_spreads_sessions(self):
        c = self.w.contract
        self.w.operator("big")
        for k in range(6):
            n, _ = self.w.add_node(f"b{k}", "big")
            c.invoke("SetHosting", n.id, modelId=self.mid, askPerKiloToken=1000)
        for k in range(6):
            self.w.operator(f"s{k}")
            n, _ = self.w.add_node(f"s{k}", f"s{k}")
            c.invoke("SetHosting", n.id, modelId=self.mid, askPerKiloToken=1000)
        for k in range(20):
            u = self.w.user(f"u{k}", sig_kind="fast")
            u.open_session(self.mid, 100_000, 1000)
        big = c.operators[0].openSessions
        self.assertLessEqual(big, 20 // 4 + 1)

    def test_vote_stall_and_fix(self):
        for fixes, expect in (((), False), (("vote_evict",), True)):
            w = World(seed="vote", sig_kind="fast", fixes=fixes)
            c = w.contract
            honest = crypto.h("honest")
            for i in range(4):                       # four junk votes first
                c._cast_vote(C.VOTE_CHECK, 1, i, crypto.h("junk", i))
            decided = False
            for i in range(4, C.COMPUTORS):
                _, d, val, _ = c._cast_vote(C.VOTE_CHECK, 1, i, honest)
                decided = decided or (d and val == honest)
            self.assertEqual(decided, expect)


class TestEndToEnd(unittest.TestCase):
    def _run(self, fixes):
        cfg = {"backend": "fake", "fixes": fixes, "seed": "qgsim", "quick": True, "verbose": False,
               "scale": [66], "minutes": 4}
        return run_steps(cfg)

    def test_legacy_v3_run_passes_and_reports_findings(self):
        ctx = self._run(())
        failed = [(r.number, n) for r in ctx.results for n, ok, _ in r.checks if not ok]
        self.assertEqual(failed, [])
        for fid in ("F1", "F2", "F3", "F4", "F5", "F6", "F7", "F9", "F10", "T1", "T2", "T3", "T4", "T5", "T6", "T7",
                    "T8", "T9", "T10"):
            self.assertIn(fid, ctx.findings)

    def test_v4_to_v8_runs_pass_and_clear_contract_findings(self):
        for v in ("v4", "v5", "v6", "v7", "v8"):
            ctx = self._run(VERSIONS[v])
            failed = [(r.number, n) for r in ctx.results for n, ok, _ in r.checks if not ok]
            self.assertEqual(failed, [], v)
            for fid in ("F1", "F2", "F3", "F4", "F5", "F6", "F7", "F9", "F10"):
                self.assertNotIn(fid, ctx.findings, v)
            if v in ("v7", "v8"):
                for fid in ("T1", "T2", "T3", "T4", "T5", "T6", "T7"):
                    self.assertNotIn(fid, ctx.findings, v)
            if v == "v7":
                for fid in ("T8", "T9", "T10"):
                    self.assertIn(fid, ctx.findings, v)          # v7 still has the execution-fee issues
            if v == "v8":
                for fid in ("T8", "T9", "T10"):
                    self.assertNotIn(fid, ctx.findings, v)


if __name__ == "__main__":
    unittest.main()
