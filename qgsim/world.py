# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""
world.py - one simulated Qubic network around the QGraft contract mirror.

Holds the ledger, oracles, contract, computors and agents, moves ticks forward, and
runs everyone's off-chain duties (peers checking, servers revealing, computors
attesting, keepers expiring) the way independent parties would.
"""

from collections import Counter

from .crypto import h, ZERO
from .ledger import Ledger
from .oracles import Oracles
from .contract import QGraft
from . import contract as C
from .agents import Computors, NodeAgent, UserAgent
from .backends import make_backend, output_hash, output_commit


class World:
    def __init__(self, seed=b"qgsim", faulty_share=0.1, racers=0, sig_kind="ed25519",
                 shareholders=20, fixes=()):
        self.seed = seed if isinstance(seed, bytes) else str(seed).encode()
        self.sig_kind = sig_kind
        self.ledger = Ledger()
        self.oracles = Oracles(self.ledger)
        self.computors = Computors(self, faulty_share, racers)
        self.shareholder_ids = {h("shareholder", i): 676 // shareholders + (1 if i < 676 % shareholders else 0)
                                for i in range(shareholders)}
        for i, sid in enumerate(self.shareholder_ids):
            self.ledger.name(sid, f"shareholder-{i}")
        self.contract = QGraft(self.ledger, self.computors.ids, self.oracles,
                               shareholders=self.shareholder_ids, entropy_seed=self.seed,
                               fixes=fixes)
        self.ledger.mint(h("keeper"), 10_000_000)    # keepers pay v8's keeper fee on every call
        self.backends = {}                 # modelId -> backend
        self.nodes = []                    # NodeAgent list
        self.node_by_index = {}
        self.operators = {}                # label -> id
        self.users = []
        self.metrics = Counter()
        self.notes = []

    # ---------------------------------------------------------------- setup helpers
    def fund(self, who, amount):
        self.ledger.mint(who, amount)

    def operator(self, label, bond=None):
        oid = h("operator", label)
        self.ledger.name(oid, label)
        self.fund(oid, 10 ** 12)
        out = self.contract.invoke("RegisterOperator", oid, bond or self.contract.operatorBond, alias=label)
        self.operators[label] = oid
        return oid, out

    def add_node(self, label, operator_label, behaviour=None, bond=None, profile=None):
        agent = NodeAgent(self, label, operator_label, behaviour, profile)
        oid = self.operators[operator_label]
        out = self.contract.invoke("RegisterNode", oid, bond or self.contract.minBond, nodeKey=agent.id)
        if out["returnCode"] == C.OK:
            agent.index = out["nodeIndex"]
            self.nodes.append(agent)
            self.node_by_index[agent.index] = agent
        return agent, out

    def user(self, label, funds=10 ** 9, sig_kind=None):
        u = UserAgent(self, label, sig_kind or self.sig_kind)
        self.fund(u.id, funds)
        self.users.append(u)
        return u

    def lineage_seeds(self, lineage_id, seed_count):
        if lineage_id == C.NO_LINEAGE:
            return ()
        return tuple(self.contract.lineages[lineage_id].seeds[:seed_count])

    # ---------------------------------------------------------------- time
    def advance(self, ticks=1):
        for _ in range(ticks):
            self.contract.tick += 1
            self.oracles.deliver(self.contract.tick)

    def end_epoch(self):
        rep = self.contract.END_EPOCH()
        self.contract.BEGIN_EPOCH()
        return rep

    def shards_available(self, model_id):
        """What an honest computor finds when it downloads every shard and checks hash and size."""
        m = self.contract.models[model_id]
        return all(self.oracles.files.get(sha, C.SHARD_MAX_SIZE + 1) <= C.SHARD_MAX_SIZE for sha in m.shardSha256)

    def attest_shards(self, model_id):
        """v5: computors each download the whole model and vote until 451 agree."""
        m = self.contract.models[model_id]
        size = sum(min(self.oracles.files.get(sha, 0), C.SHARD_MAX_SIZE) for sha in m.shardSha256)
        tx0 = self.computors.tx
        out = self.computors.vote_until_decided("AttestShards", lambda: (b"", self.shards_available(model_id)),
                                                modelId=model_id)
        self.metrics["shard_bytes"] += size * (self.computors.tx - tx0)
        self.metrics["shard_max_per_computor"] = max(self.metrics["shard_max_per_computor"], size)
        return out

    def report_shards(self):
        """v6: every computor checks only the shard it is assigned this epoch, then reports it."""
        c = self.contract
        sent = 0
        for idx in range(C.COMPUTORS):
            a = c.shard_assignment(idx)
            if a is None:
                break
            size = self.oracles.files.get(a[2])
            ok = size is not None and size <= C.SHARD_MAX_SIZE
            if idx in self.computors.faulty:
                ok = self.computors.rng.random() < 0.5
            got = min(size or 0, C.SHARD_MAX_SIZE)
            self.metrics["shard_bytes"] += got
            self.metrics["shard_max_per_computor"] = max(self.metrics["shard_max_per_computor"], got)
            if c.invoke("ReportShard", self.computors.ids[idx], computorIndex=idx, available=ok)["returnCode"] == C.OK:
                sent += 1
        self.computors.tx += sent
        return sent

    def confirm_shards(self, model_id=None):
        """Whichever no-oracle check this contract version uses. v6 needs an epoch end to tally."""
        if "sampled_shards" in self.contract.fixes:
            self.report_shards()
            return None
        return self.attest_shards(model_id)

    # ---------------------------------------------------------------- re-running an answer
    def recompute(self, check):
        """Honest re-run of a checked answer: needs the prompt from the server (off-chain)."""
        server = self.node_by_index[check.serverIndex]
        got = server.provide_prompt(check.inputHash)
        if got is None:
            return ZERO                         # can't get the prompt: counts as disagreement
        prompt, mid, seeds, max_tokens = got
        backend = self.backends[mid]
        text, tokens = backend.run(prompt, max_tokens, seeds)
        return output_commit(output_hash(backend.spec_hash, check.inputHash, text), tokens)

    # ---------------------------------------------------------------- duties
    def run_duties(self, rounds=3):
        """Everyone does their job for open samples and checks. Returns a summary."""
        c = self.contract
        done = Counter()
        for _ in range(rounds):
            progressed = False
            for smp in list(c.samples.values()):
                if smp.status != C.SAMPLE_AWAITING:
                    continue
                server = self.node_by_index[c.sessions[smp.sessionId].nodeIndex]
                if c.tick <= smp.revealBy:
                    out = server.reveal(smp)
                    if out is not None:
                        done["revealed" if out["returnCode"] == C.OK else "reveal_failed"] += 1
                        progressed = True
                else:
                    out = c.invoke("ExpireSample", h("keeper"), reward=c.keeper_fee(), sampleId=smp.sampleId)
                    if out["returnCode"] == C.OK:
                        done["expired_samples"] += 1
                        progressed = True
            for chk in list(c.checks.values()):
                if chk.status == C.CHECK_PEER and c.tick <= chk.deadlineTick:
                    peer = self.node_by_index[chk.checkerIndex]
                    out = peer.peer_check(chk)
                    if out is not None:
                        done["peer_agreed" if out.get("agreed") else "peer_disputed"] += 1
                        progressed = True
                elif getattr(chk, "_undecided", False):
                    continue
                elif chk.status in (C.CHECK_COMPUTORS, C.CHECK_DISPUTED) or (
                        chk.status == C.CHECK_PEER and c.tick > chk.deadlineTick):
                    if chk.status == C.CHECK_PEER:
                        done["peer_silent"] += 1
                        if "second_peer" in c.fixes:     # v4: a keeper tries one more peer first
                            out = c.invoke("ReassignPeer", h("keeper"), reward=c.keeper_fee(), checkId=chk.checkId)
                            if out.get("reassigned"):
                                done["peer_reassigned"] += 1
                                progressed = True
                                continue
                    out = self.computors.vote_until_decided("AttestCheck", lambda ch=chk: (self.recompute(ch),),
                                                            checkId=chk.checkId)
                    if out.get("decided"):
                        done["server_right" if out.get("serverWasRight") else "server_slashed"] += 1
                    else:
                        done["undecided"] += 1
                        chk._undecided = True
                    progressed = True
            if not progressed:
                break
        for sid, s in list(c.sessions.items()):          # keepers finalize sessions whose grace period is over
            if s.status == C.SESSION_CLOSING and c.tick >= s.finalizeTick:
                if c.invoke("FinalizeSession", h("keeper"), reward=c.keeper_fee(), sessionId=sid)["returnCode"] == C.OK:
                    done["finalized"] += 1
        return done

    # ---------------------------------------------------------------- invariants
    def invariants(self):
        c = self.contract
        return {
            "QU conserved (minted = balances + burned)": self.ledger.conserved(),
            "no negative balances": self.ledger.no_negative(),
            "contract holds at least what it owes": c.solvent(),
            "contract holds exactly what it owes": c.balanced(),
            "shortfall": c.shortfall(),
            "shortfall explained by BEGIN_EPOCH re-check fees": c.shortfall() == c.recheck_fees,
        }
