# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""
agents.py - the people and machines around the contract.

  NodeAgent      serves sessions and single requests off-chain, settles signed receipt
                 states, reveals sampled receipts, runs peer checks for others.
  UserAgent      opens sessions, chats directly with its node, checks each reply,
                 signs the cumulative receipt state, fails over when a node goes quiet.
  Computors      676 computors; a configurable set are faulty (random votes) and an
                 optional set "race" with junk votes to test the vote design.
  MinerAgent     hill-climbs lineage seeds with QGraft's evolve.py on public practice data.

Behaviour switches let a step plant cheaters: wrong answers, inflated token counts,
hidden receipts, lying or silent peers, withheld prompts, nodes going offline.
"""

import random

from .crypto import h, ZERO, make_signer
from .backends import output_hash, output_commit
from . import merkle
from . import contract as C


def session_input_hash(spec_hash, session_id, receipt_index, prompt_hash, lineage_id, seed_count, max_tokens):
    return h("session-input", spec_hash, session_id, receipt_index, prompt_hash, lineage_id, seed_count, max_tokens)


def count_tokens(backend_name, text, claimed):
    """What a user can check without running the model."""
    if backend_name == "ternary":
        return len(text)
    if backend_name == "fake":
        try:
            return int(text.rsplit("[", 1)[1].split(" ")[0])
        except (IndexError, ValueError):
            return 0
    return claimed            # openai: the user's own tokenizer would count; trusted here


def _corrupt(text):
    if text and text[0].isdigit():
        return str((int(text[0]) + 1) % 10) + text[1:]
    sp = text.find(" ")
    return ("made-up" + text[sp:]) if sp > 0 else text + "!"


class NodeAgent:
    def __init__(self, world, label, operator, behaviour=None, profile=None):
        self.world = world
        self.label = label
        self.id = h("node-id", label)
        self.operator = operator
        self.index = None
        self.b = {"wrong_rate": 0.0, "inflate": 0, "reveal": True, "peer": "honest",
                  "online": True, "withhold_prompt": False, "settle_every": 4}
        self.b.update(behaviour or {})
        self.profile = profile or {}
        self.rng = random.Random(h("node-rng", label))
        self.sessions = {}            # sid -> dict(leaves, receipts, state, sig)
        self.prompts = {}             # inputHash -> (prompt, modelId, seeds, maxTokens)
        self.requests = {}
        self.wrong_given = 0
        world.ledger.name(self.id, label)

    # ---------------------------------------------------------------- answering
    def _answer(self, mid, seeds, prompt, max_tokens, input_hash):
        backend = self.world.backends[mid]
        text, tokens = backend.run(prompt, max_tokens, seeds)
        if self.b["wrong_rate"] and self.rng.random() < self.b["wrong_rate"]:
            text = _corrupt(text)                             # a cheaper, wrong answer of the same length
            self.wrong_given += 1
        claimed = tokens + self.b["inflate"]
        oh = output_hash(backend.spec_hash, input_hash, text)
        self.prompts[input_hash] = (prompt, mid, tuple(seeds), max_tokens)
        return text, claimed, oh, output_commit(oh, claimed)

    def provide_prompt(self, input_hash):
        """Off-chain: the server hands the prompt to whoever must re-run it."""
        if self.b["withhold_prompt"] or not self.b["online"]:
            return None
        return self.prompts.get(input_hash)

    # ---------------------------------------------------------------- single requests
    def serve_request(self, rid, prompt):
        r = self.world.contract.requests[rid]
        seeds = self.world.lineage_seeds(r.lineageId, r.lineageSeedCount)
        text, tokens, oh, _ = self._answer(r.modelId, seeds, prompt, r.maxTokens, r.inputHash)
        if not self.b["online"]:
            return None
        out = self.world.contract.invoke("SubmitAnswer", self.id, requestId=rid, outputHash=oh, outputTokens=tokens)
        self.requests[rid] = (text, out)
        return text, out

    # ---------------------------------------------------------------- sessions
    def chat(self, sid, prompt, max_tokens):
        if not self.b["online"]:
            return None
        s = self.world.contract.sessions[sid]
        st = self.sessions.setdefault(sid, {"leaves": [], "receipts": [], "state": None, "sig": None,
                                            "settled_count": 0})
        idx = len(st["leaves"])
        spec = self.world.backends[s.modelId].spec_hash
        ih = session_input_hash(spec, sid, idx, h("prompt", prompt), s.lineageId, s.lineageSeedCount, max_tokens)
        seeds = self.world.lineage_seeds(s.lineageId, s.lineageSeedCount)
        text, tokens, oh, commit = self._answer(s.modelId, seeds, prompt, max_tokens, ih)
        return {"text": text, "tokens": tokens, "receiptIndex": idx, "inputHash": ih,
                "outputHash": oh, "outputCommit": commit}

    def accept_receipt(self, sid, reply, state, sig):
        st = self.sessions[sid]
        st["leaves"].append(merkle.leaf(sid, reply["receiptIndex"], reply["inputHash"],
                                        reply["outputCommit"], reply["tokens"]))
        st["receipts"].append(reply)
        st["state"], st["sig"] = state, sig
        if len(st["leaves"]) - st["settled_count"] >= self.b["settle_every"]:
            return self.settle(sid)
        return None

    def settle(self, sid):
        st = self.sessions.get(sid)
        if not st or st["state"] is None or not self.b["online"]:
            return None
        count, tokens, root = st["state"]
        if count <= st["settled_count"]:
            return None
        out = self.world.contract.invoke("SettleBatch", self.id, sessionId=sid, receiptCount=count,
                                         cumulativeTokens=tokens, receiptRoot=root, userSignature=st["sig"])
        if out["returnCode"] == C.OK:
            st["settled_count"] = count
            st.setdefault("roots", {})[root] = count      # keep each settled tree: older samples prove against it
            self.world.metrics["settles"] += 1
            # v8 node software reveals its samples at once: the contract won't let it settle again until it has
            if "node_caps" in self.world.contract.fixes and self.b.get("reveal_now", True):
                for smp_id in out.get("sampleIds", []):
                    smp = self.world.contract.samples.get(smp_id)
                    if smp is not None and smp.status == C.SAMPLE_AWAITING:
                        self.reveal(smp)
        elif out["returnCode"] == C.ERR_BUSY:
            self.world.metrics["settle_busy"] += 1      # v8: must reveal samples / wait for checks first
        return out

    def reveal(self, sample):
        if not self.b["reveal"] or not self.b["online"]:
            return None
        st = self.sessions[sample.sessionId]
        # the sample was drawn from the root settled at that time, covering exactly its first `count` leaves
        count = st["roots"][sample.receiptRoot]
        leaves = st["leaves"][:count]
        rc = st["receipts"][sample.receiptIndex]
        c = self.world.contract
        out = c.invoke("RevealReceipt", self.id, sampleId=sample.sampleId,
                       inputHash=rc["inputHash"], outputCommit=rc["outputCommit"],
                       outputTokens=rc["tokens"],
                       proof=merkle.proof(leaves, sample.receiptIndex))
        # v8 peers check as soon as they're picked: open checks hold the server back until they resolve
        if "node_caps" in c.fixes and out["returnCode"] == C.OK and out.get("checkId", C.NONE) != C.NONE:
            chk = c.checks.get(out["checkId"])
            if chk is not None and chk.status == C.CHECK_PEER:
                res = self.world.node_by_index[chk.checkerIndex].peer_check(chk)
                if res is not None:
                    self.world.metrics["prompt_peer_checks"] += 1
        return out

    # ---------------------------------------------------------------- peer checks
    def peer_check(self, check):
        mode = self.b["peer"]
        if mode == "silent" or not self.b["online"]:
            return None
        commit = self.world.recompute(check)
        if mode == "lie":
            commit = h("lie", commit)
        return self.world.contract.invoke("PeerCheck", self.id, checkId=check.checkId, outputCommit=commit)


class UserAgent:
    def __init__(self, world, label, sig_kind="ed25519"):
        self.world = world
        self.label = label
        self.signer = make_signer(sig_kind, label, world.seed)
        self.id = self.signer.public
        self.session = None
        self.leaves = []
        self.tokens = 0
        self.rejected = 0
        self.history = []
        world.ledger.name(self.id, label)

    def open_session(self, mid, budget, max_price, lineage=C.NO_LINEAGE, duration=50_000, exclude=C.NONE):
        out = self.world.contract.invoke("OpenSession", self.id, budget, modelId=mid, lineageId=lineage,
                                         maxPricePerKiloToken=max_price, durationTicks=duration,
                                         excludeNode=exclude)
        if out["returnCode"] == C.OK:
            self.session = out["sessionId"]
            self.leaves, self.tokens = [], 0
        return out

    def node(self):
        s = self.world.contract.sessions[self.session]
        remote = getattr(self.world, "user_view", {}).get(s.nodeIndex)     # live mode: HTTP only
        return remote or self.world.node_by_index[s.nodeIndex]

    def chat(self, prompt, max_tokens=256):
        """One message. Returns the reply text, or None if the node gave nothing usable."""
        sid = self.session
        s = self.world.contract.sessions[sid]
        node = self.node()
        reply = node.chat(sid, prompt, max_tokens)
        if reply is None:
            return None
        backend = self.world.backends[s.modelId]
        # the user re-derives everything it signs: input hash, commitment, token count
        ih = session_input_hash(backend.spec_hash, sid, len(self.leaves), h("prompt", prompt),
                                s.lineageId, s.lineageSeedCount, max_tokens)
        counted = count_tokens(backend.name, reply["text"], reply["tokens"])
        oh = output_hash(backend.spec_hash, ih, reply["text"])
        if (ih != reply["inputHash"] or oh != reply["outputHash"] or counted != reply["tokens"]
                or reply["receiptIndex"] != len(self.leaves)):
            self.rejected += 1
            return None                         # never sign a receipt that doesn't add up
        self.leaves.append(merkle.leaf(sid, reply["receiptIndex"], ih, reply["outputCommit"], reply["tokens"]))
        self.tokens += reply["tokens"]
        state = (len(self.leaves), self.tokens, merkle.root(self.leaves))
        digest = C.QGraft.receipt_state_digest(sid, *state)
        node.accept_receipt(sid, reply, state, self.signer.sign(digest))
        self.history.append((prompt, reply["text"]))
        return reply["text"]

    def close(self):
        if self.session is None:
            return None
        return self.world.contract.invoke("CloseSession", self.id, sessionId=self.session)


class Computors:
    def __init__(self, world, faulty_share=0.1, racers=0):
        self.world = world
        self.ids = [h("computor", i) for i in range(C.COMPUTORS)]
        rng = random.Random(h("computors", world.seed))
        order = list(range(C.COMPUTORS))
        rng.shuffle(order)
        n_faulty = int(round(faulty_share * C.COMPUTORS))
        self.faulty = set(order[:n_faulty])
        self.racers = list(order[n_faulty:n_faulty + racers])     # vote junk first, on purpose
        self.rng = rng
        self.tx = 0
        for i, cid in enumerate(self.ids):
            world.ledger.name(cid, f"computor-{i}")

    def _order(self):
        order = list(range(C.COMPUTORS))
        self.rng.shuffle(order)
        racers = [r for r in self.racers]
        return racers + [o for o in order if o not in self.racers]

    def vote_until_decided(self, proc, honest_value_fn, **inp):
        """Each computor recomputes and attests; stops once the contract reports a decision."""
        honest = honest_value_fn()
        for c in self._order():
            if c in self.racers:
                value = (h("junk", c, inp.get("checkId", 0), inp.get("submissionId", 0)),) + honest[1:]
            elif c in self.faulty and proc == "AttestShards":
                value = (honest[0], self.rng.random() < 0.5)
            elif c in self.faulty:
                value = (h("faulty", c, self.rng.getrandbits(62)),) + honest[1:]
            else:
                value = honest
            kw = dict(inp)
            kw.update(self._fields(proc, value))
            out = self.world.contract.invoke(proc, self.ids[c], computorIndex=c, **kw)
            self.tx += 1
            if out.get("decided"):
                return out
            if out["returnCode"] == C.ERR_WRONG_STATE:
                return out
        return {"decided": False}

    @staticmethod
    def _fields(proc, value):
        if proc == "AttestCheck":
            return {"outputCommit": value[0]}
        if proc == "CommitHiddenTests":
            return {"commitHash": value[0]}
        if proc == "AttestChampion":
            return {"outputsHash": value[0], "hiddenScore": value[1]}
        if proc == "AttestShards":
            return {"available": value[1]}
        if proc == "AttestEvolution":
            return {"outputsHash": value[0], "hiddenScore": value[1], "guardOk": value[2], "claimOk": value[3]}
        raise ValueError(proc)


class MinerAgent:
    def __init__(self, world, label, budget=40, cheat=False):
        self.world = world
        self.label = label
        self.id = h("miner", label)
        self.budget = budget
        self.cheat = cheat
        self.submission = None
        world.ledger.name(self.id, label)
