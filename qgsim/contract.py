# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""
contract.py - a Python mirror of contracts/QGraft.h.

Each public procedure keeps the C++ name, inputs, return codes and money movements,
so a run here exercises the same rules the Qubic contract would. Differences on purpose:
  * dicts instead of fixed-size rings (capacity limits are still checked where they
    change behaviour);
  * K12 and signatures are stand-ins (see crypto.py);
  * oracles are local stubs (see oracles.py) with the same fee and callback shape.

invoke(name, invocator, reward, **inputs) behaves like a Qubic transaction: the reward
moves into the contract first, the procedure runs, and every refund is a transfer back.
"""

from dataclasses import dataclass, field

from .crypto import h, ZERO, verify as sig_verify
from . import merkle

# ------------------------------------------------------------------ constants (QGraft.h)
QUORUM = 451
COMPUTORS = 676
MAX_MODELS = 16
MAX_SHARDS = 16
SHARD_MAX_SIZE = 67108864
MAX_LINEAGES = 16
NO_LINEAGE = 255
MAX_SEEDS = 512
MAX_SUBMIT_SEEDS = 32
MAX_SUBMISSIONS = 256
MAX_NODES = 1024
MAX_OPERATORS = 512
NONE = 0xFFFFFFFFFFFFFFFF
VOTE_CANDIDATES = 4

ANSWER_DEADLINE_TICKS = 30
PEER_WINDOW_TICKS = 60
CHECK_WINDOW_TICKS = 600
REVEAL_WINDOW_TICKS = 120
SESSION_GRACE_TICKS = 120
MAX_SESSION_TICKS = 200000
MAX_SAMPLES_PER_BATCH = 4
MERKLE_DEPTH = 16
DEFAULT_MAX_SESSIONS_PER_NODE = 16
MAX_CREATOR_BPS = 1000

LICENCE_MIT, LICENCE_APACHE2, LICENCE_OTHER_APPROVED = 1, 2, 3
MODEL_VERIFYING, MODEL_CANDIDATE, MODEL_ACTIVE, MODEL_RETIRED = 1, 2, 3, 4
NODE_ACTIVE, NODE_EXITING, NODE_SUSPENDED = 1, 2, 3
REQ_AWAITING_DATA, REQ_ASSIGNED, REQ_SETTLED, REQ_REFUNDED = 1, 2, 3, 4
SESSION_OPEN, SESSION_CLOSING, SESSION_CLOSED = 1, 2, 3
SAMPLE_AWAITING, SAMPLE_REVEALED, SAMPLE_EXPIRED = 1, 2, 3
CHECK_PEER, CHECK_COMPUTORS, CHECK_DISPUTED, CHECK_VERIFIED, CHECK_SLASHED = 1, 2, 3, 4, 5
SUB_OPEN, SUB_VERIFIED, SUB_REJECTED, SUB_GRAFTED = 1, 2, 3, 4
VOTE_CHECK, VOTE_TEST_COMMIT, VOTE_CHAMPION, VOTE_EVOLUTION = 1, 2, 3, 4

VAR_ACTIVATE_MODEL, VAR_RETIRE_MODEL, VAR_OPEN_LINEAGE, VAR_CLOSE_LINEAGE = 1, 2, 3, 4
VAR_MIN_ASK, VAR_MIN_FEE, VAR_MIN_BOND, VAR_NODE_BPS, VAR_VERIFIER_BPS = 5, 6, 7, 8, 9
VAR_ROYALTY_BPS, VAR_SHAREHOLDER_BPS, VAR_BASE_CHECK_BPS, VAR_SLASH_MULTIPLE = 10, 11, 12, 13
VAR_PEER_CHECK_FEE, VAR_MAX_OPERATOR_SHARE_BPS, VAR_OPERATOR_BOND = 14, 15, 16
VAR_CONTENTREAD, VAR_HTTPREAD = 17, 18
VAR_KEEPER_FEE = 19
VOTE_SHARDS = 5

(OK, ERR_BAD_INPUT, ERR_PAYMENT, ERR_FULL, ERR_NO_MODEL, ERR_NO_HOSTS, ERR_WRONG_STATE,
 ERR_NOT_ALLOWED, ERR_NOT_FOUND, ERR_TOO_LATE, ERR_NOT_COMPUTOR, ERR_ALREADY_VOTED,
 ERR_BAD_REVEAL, ERR_ORACLE_REFUSED, ERR_BAD_SIGNATURE, ERR_BAD_PROOF, ERR_INSUFFICIENT) = range(17)

ERR_BUSY = 17                                       # v8: node has 4 unrevealed samples or 4 open checks
ERR_NAMES = {v: k for k, v in globals().items() if k.startswith("ERR_") or k == "OK"}

NODE_GONE = 4
RING_PROBE = 32
# ring sizes: v3-v6, then v7
SIZES_V6 = {"requests": 4096, "sessions": 8192, "checks": 4096, "samples": 4096, "votes": 2048}
SIZES_V7 = {"requests": 4096, "sessions": 16384, "checks": 16384, "samples": 16384, "votes": 4096}
SIZES_V8 = {"requests": 512, "sessions": 8192, "checks": 4096, "samples": 4096, "votes": 1024}
MAX_OPEN_SAMPLES_PER_NODE = 4                      # v8 per-node caps
MAX_OPEN_CHECKS_PER_NODE = 4
DEFAULT_KEEPER_FEE = 100                           # v8: burned on keeper calls
LOW_RESERVE = 50_000_000                            # v8: below this END_EPOCH runs the safety valve
KEEPER_PROCS = ("ExpireRequest", "ExpireSample", "FinalizeSession", "ReassignPeer")


class Ring:
    """A fixed-size table indexed by id mod size, like the arrays in QGraft.h."""

    def __init__(self, size, idattr, live):
        self.size, self.idattr, self.live = size, idattr, live
        self.slots = {}
        self.overwritten_live = 0

    def get(self, id_, default=None):
        r = self.slots.get(id_ % self.size)
        return r if r is not None and getattr(r, self.idattr) == id_ else default

    def __getitem__(self, id_):
        r = self.get(id_)
        if r is None:
            raise KeyError(id_)
        return r

    def __contains__(self, id_):
        return self.get(id_) is not None

    def __delitem__(self, id_):
        if self.get(id_) is not None:
            del self.slots[id_ % self.size]

    def busy(self, id_):
        old = self.slots.get(id_ % self.size)
        return old is not None and self.live(old)

    def put(self, rec):
        id_ = getattr(rec, self.idattr)
        if self.busy(id_):
            self.overwritten_live += 1               # a live entry is lost (v3-v6 checks and samples)
        self.slots[id_ % self.size] = rec

    def values(self):
        return list(self.slots.values())

    def items(self):
        return [(getattr(r, self.idattr), r) for r in self.slots.values()]

    def __len__(self):
        return len(self.slots)


def ceil_div(a, b):
    return (a + b - 1) // b


# ------------------------------------------------------------------ records
@dataclass
class Model:
    shardSha256: list
    specHash: bytes
    creator: bytes
    proposer: bytes
    deposit: int
    shortName: str
    shardCount: int
    creatorBps: int
    licence: int
    status: int = MODEL_VERIFYING
    proposedEpoch: int = 0
    shardsVerified: int = 0
    failedChecks: int = 0
    hostCount: int = 0


@dataclass
class Operator:
    key: bytes
    bond: int
    alias: str
    nodes: int = 0
    openSessions: int = 0


@dataclass
class Node:
    owner: bytes
    operatorIndex: int
    bond: int
    checkBps: int
    status: int = NODE_ACTIVE
    maxSessions: int = DEFAULT_MAX_SESSIONS_PER_NODE
    openSessions: int = 0
    ask: dict = field(default_factory=dict)
    served: int = 0
    passed: int = 0
    failed: int = 0
    peerChecks: int = 0
    peerEarnings: int = 0
    exitTick: int = 0
    openSamples: int = 0                             # v8: unrevealed samples
    openChecks: int = 0                              # v8: open checks against this node


@dataclass
class Request:
    requestId: int
    requester: bytes
    promptHash: bytes
    escrow: int
    maxPrice: int
    modelId: int
    lineageId: int
    lineageSeedCount: int
    maxTokens: int
    status: int = 0
    oracleQueryId: int = -1
    oracleReplyHash: bytes = ZERO
    inputHash: bytes = ZERO
    nodeIndex: int = NONE
    ask: int = 0
    deadlineTick: int = 0
    outputCommit: bytes = ZERO
    outputTokens: int = 0
    charged: int = 0
    checkId: int = NONE


@dataclass
class Session:
    sessionId: int
    user: bytes
    modelId: int
    lineageId: int
    lineageSeedCount: int
    nodeIndex: int
    ask: int
    budget: int
    openTick: int
    expiresTick: int
    status: int = SESSION_OPEN
    paid: int = 0
    receiptsSettled: int = 0
    tokensSettled: int = 0
    receiptRoot: bytes = ZERO
    finalizeTick: int = 0


@dataclass
class Sample:
    sampleId: int
    sessionId: int
    receiptIndex: int
    receiptRoot: bytes
    revealBy: int
    status: int = SAMPLE_AWAITING
    checkId: int = NONE
    nodeIndex: int = NONE


@dataclass
class Check:
    checkId: int
    inputHash: bytes
    outputCommit: bytes
    payer: bytes
    charged: int
    modelId: int
    serverIndex: int
    requestId: int
    sessionId: int
    receiptIndex: int
    checkerIndex: int = NONE
    status: int = 0
    deadlineTick: int = 0
    checkReward: int = 0
    peerCommit: bytes = ZERO
    peerTries: int = 0


@dataclass
class Lineage:
    modelId: int = NONE
    open: int = 0
    seeds: list = field(default_factory=list)
    seedAuthor: list = field(default_factory=list)
    championScore: int = 0
    championScoreEpoch: int = -1
    royaltyPool: int = 0
    requestsServed: int = 0
    testCommit: bytes = ZERO
    revealed: int = 0

    @property
    def seedCount(self):
        return len(self.seeds)


@dataclass
class Submission:
    seeds: list
    miner: bytes
    deposit: int
    lineageId: int
    baseSeedCount: int
    claimedPracticeScore: int
    status: int = SUB_OPEN
    epoch: int = 0
    hiddenScore: int = 0
    guardOk: int = 0

    @property
    def seedCount(self):
        return len(self.seeds)


@dataclass
class Vote:
    kind: int
    subjectId: int
    epoch: int
    voted: set = field(default_factory=set)
    values: list = field(default_factory=list)      # [(value, payload, count, insertedAt)]
    decided: bool = False


# ------------------------------------------------------------------ the contract
class QGraft:
    ADDRESS = b"QGRAFT".ljust(32, b"\0")

    def __init__(self, ledger, computor_ids, oracles, shareholders=None, entropy_seed=b"qgsim", fixes=()):
        self.ledger = ledger
        # Fixes for issues this simulation found. All on = QGraft.h v4 (current); all off = v3 (legacy).
        #   recheck_fee   pay BEGIN_EPOCH's ContentRead fee from the dividend/verifier pools
        #   vote_evict    when all vote candidates are taken, replace the weakest, oldest one
        #   exit_suspended let a suspended node start exiting and recover what's left of its bond
        #   open_exclude  OpenSession takes a node to avoid (the one a user just failed over from)
        #   vote_epoch_key key AttestEvolution votes by epoch + submissionId (ids restart each epoch)
        #   suspend_half  suspend only when the bond falls below half of minBond
        #   peer_slash_floor a lying peer's slash has the same floor as a wrong server's
        #   withdraw_stuck WithdrawProposal: proposer recovers the deposit of a model that never went live
        #   bond_to_operator ExitNode returns the bond to the operator that paid it, not the node's hot key
        #   sessions6     default maxSessions per node 6 instead of 16 (R1)
        #   second_peer   ReassignPeer: a silent peer pays minFee and one more peer is tried (R3)
        #   oracle_optional v5: ContentRead/HttpRead off until voted on; computors attest shards
        #   sampled_shards v6: one assigned shard per computor per epoch (ReportShard), tallied at END_EPOCH
        #   ring_guard    v7: rings never overwrite live entries (probe ahead 32), bigger rings
        #   slot_reuse    v7: GONE nodes and withdrawn models free their slots
        #   exhaust_burn  v7: 10% of a withdrawn deposit and 25% of a no-gain submission deposit burned
        self.fixes = set(fixes)
        self.recheck_fees = 0
        self.recheck_skipped = 0
        self.contentReadEnabled = "oracle_optional" not in self.fixes    # v3/v4 assume both oracles live
        self.httpReadEnabled = "oracle_optional" not in self.fixes
        self.shardOk, self.shardMissing, self.shardReported = {}, {}, set()
        self.checksSkipped = self.samplesSkipped = 0
        self.votes_evicted_live = 0
        self.full_refusals = {}
        self.maxNodes = MAX_NODES
        self.computor_ids = list(computor_ids)
        self.oracles = oracles
        oracles.contract = self
        self.shareholders = shareholders or {}           # id -> shares (676 total)
        self.entropy_seed = entropy_seed
        ledger.name(self.ADDRESS, "QGraft contract")
        self.tick = 1
        self.epoch = 1
        # parameters (INITIALIZE)
        self.minAsk = 1
        self.minFee = 1000
        self.minBond = 100_000_000
        self.submitDeposit = 1_000_000
        self.modelDeposit = 1_000_000_000
        self.nodeBps = 6000
        self.verifierBps = 1000
        self.royaltyBps = 1000
        self.shareholderBps = 0
        self.baseCheckBps = 500
        self.newNodeCheckBps = 5000
        self.slashMultiple = 50
        self.peerCheckFee = 1000
        self.keeperFee = DEFAULT_KEEPER_FEE
        self.feeReserve = None                           # execution fee reserve; None = not modelled
        self.operatorBond = 100_000_000
        self.maxOperatorShareBps = 2500
        # state
        self.models = []
        self.activeModels = 0
        self.operators = []
        self.operatorByKey = {}
        self.nodes = []
        self.nodeByOwner = {}
        self.activeNodes = 0
        sizes = SIZES_V8 if "small_rings" in self.fixes else SIZES_V7 if "ring_guard" in self.fixes else SIZES_V6
        self.sizes = dict(sizes)
        self.requests = Ring(sizes["requests"], "requestId", lambda r: r.status in (REQ_AWAITING_DATA, REQ_ASSIGNED))
        self.nextRequestId = 1
        self.sessions = Ring(sizes["sessions"], "sessionId", lambda x: x.status != SESSION_CLOSED)
        self.nextSessionId = 1
        self.totalOpenSessions = 0
        self.samples = Ring(sizes["samples"], "sampleId", lambda x: x.status == SAMPLE_AWAITING)
        self.nextSampleId = 1
        self.checks = Ring(sizes["checks"], "checkId",
                           lambda x: x.status in (CHECK_PEER, CHECK_COMPUTORS, CHECK_DISPUTED))
        self.nextCheckId = 1
        self.lineages = [Lineage() for _ in range(MAX_LINEAGES)]
        self.submissions = []
        self.votes = {}
        self.attestCount = [0] * COMPUTORS
        self.totalAttests = 0
        self.proposals = []                              # (variable, value, accepted)
        self.contentQueryToShard = {}
        self.httpQueryToRequest = {}
        self.heldEscrow = self.heldBonds = self.heldDeposits = 0
        self.verifierPool = self.dividendPool = 0
        self.totalBurned = self.totalSlashed = 0
        # metrics
        self.tx_count = {}
        self.events = []

    # ---------------------------------------------------------------- QPI-like helpers
    def invoke(self, name, invocator, reward=0, **inp):
        if reward > 0:
            if self.ledger.balance(invocator) < reward:
                return {"returnCode": ERR_INSUFFICIENT}
            self.ledger.transfer(invocator, self.ADDRESS, reward)
        self._inv, self._reward = invocator, reward
        self.tx_count[name] = self.tx_count.get(name, 0) + 1
        out = {"returnCode": OK}
        getattr(self, name)(inp, out)
        return out

    def _transfer(self, to, amount):
        if amount > 0:
            self.ledger.transfer(self.ADDRESS, to, amount)

    def _burn(self, amount):
        if amount > 0:
            self.ledger.burn(self.ADDRESS, amount)
            if self.feeReserve is not None:
                self.feeReserve += amount                # qpi.burn refills the contract's own reserve

    def keeper_fee(self):
        """What a keeper call must send: v8's keeperFee, or nothing before v8."""
        return self.keeperFee if "keeper_fee" in self.fixes else 0

    def _take_keeper_fee(self, o):
        """v8: keeper calls pay keeperFee, burned (refills the reserve). Returns False if underpaid."""
        if "keeper_fee" not in self.fixes:
            self._refund_all()
            return True
        if self._reward < self.keeperFee:
            self._refund_all()
            o["returnCode"] = ERR_PAYMENT
            return False
        if self._reward > self.keeperFee:
            self._transfer(self._inv, self._reward - self.keeperFee)
        self._burn(self.keeperFee)
        return True

    def _release(self, nodeIndex, samples=0, checks=0):
        if "node_caps" in self.fixes and nodeIndex != NONE:
            n = self.nodes[nodeIndex]
            n.openSamples = max(0, n.openSamples - samples)
            n.openChecks = max(0, n.openChecks - checks)

    def _refund_all(self):
        if self._reward > 0:
            self._transfer(self._inv, self._reward)

    def spectrum_digest(self):
        return h("spectrum", self.entropy_seed, self.tick)

    def _rand(self, *salt):
        return int.from_bytes(h(self.spectrum_digest(), *salt)[:8], "little")

    def computor(self, i):
        return self.computor_ids[i]

    def _log(self, kind, **kw):
        self.events.append((self.tick, kind, kw))

    def resize(self, **sizes):
        """Shrink or grow the tables (tests use small ones to reach exhaustion quickly)."""
        for name, size in sizes.items():
            if name == "votes":
                self.sizes["votes"] = size
            else:
                getattr(self, name).size = size
                self.sizes[name] = size

    def _alloc(self, ring, counter):
        """Next id for a ring. v7: skip ids whose slot is live (up to 32). v3-v6: just the next id."""
        if "ring_guard" not in self.fixes:
            return getattr(self, counter)
        for _ in range(RING_PROBE):
            id_ = getattr(self, counter)
            if not ring.busy(id_):
                return id_
            setattr(self, counter, id_ + 1)
        return None

    def _refuse_full(self, what):
        self.full_refusals[what] = self.full_refusals.get(what, 0) + 1

    # ---------------------------------------------------------------- solvency
    def liabilities(self):
        held_checks = sum(c.checkReward for c in self.checks.values())
        royalty = sum(l.royaltyPool for l in self.lineages)
        return (self.heldEscrow + self.heldBonds + self.heldDeposits + self.verifierPool
                + self.dividendPool + royalty + held_checks)

    def shortfall(self):
        return max(0, self.liabilities() - self.ledger.balance(self.ADDRESS))

    def solvent(self):
        return self.ledger.balance(self.ADDRESS) >= self.liabilities()

    def balanced(self):
        return self.ledger.balance(self.ADDRESS) == self.liabilities()

    # ---------------------------------------------------------------- private
    def _is_computor(self, idx, who):
        return 0 <= idx < COMPUTORS and self.computor_ids[idx] == who

    def _cast_vote(self, kind, subject, cidx, value, payload=0):
        key = (kind, subject)
        v = self.votes.get(key)
        if v is None:
            if len(self.votes) >= self.sizes["votes"]:
                if "ring_guard" in self.fixes:
                    # v7: evict only a decided or stale vote among the oldest 32; otherwise FULL
                    victim = None
                    for k, old in list(self.votes.items())[:RING_PROBE]:
                        if old.decided or old.epoch + 1 < self.epoch:
                            victim = k
                            break
                    if victim is None:
                        self._refuse_full("votes")
                        return ERR_FULL, False, None, None
                else:
                    victim = next(iter(self.votes))      # v3-v6: the oldest, live or not
                    if not self.votes[victim].decided:
                        self.votes_evicted_live += 1
                del self.votes[victim]
            v = self.votes[key] = Vote(kind, subject, self.epoch)
        if v.decided:
            return ERR_WRONG_STATE, False, None, None
        if cidx in v.voted:
            return ERR_ALREADY_VOTED, False, None, None
        v.voted.add(cidx)
        found = None
        for i, (val, pay, cnt, _) in enumerate(v.values):
            if val == value and pay == payload:
                found = i
        if found is None:
            if len(v.values) >= VOTE_CANDIDATES:
                if "vote_evict" not in self.fixes:
                    return OK, False, None, None         # recorded, can't win (QGraft.h behaviour)
                # fix: replace the candidate with the fewest votes, oldest first
                found = min(range(len(v.values)), key=lambda k: (v.values[k][2], v.values[k][3]))
                v.values[found] = (value, payload, 0, len(v.voted))
            else:
                v.values.append((value, payload, 0, len(v.voted)))
                found = len(v.values) - 1
        val, pay, cnt, ins = v.values[found]
        v.values[found] = (val, pay, cnt + 1, ins)
        self.attestCount[cidx] += 1
        self.totalAttests += 1
        if cnt + 1 >= QUORUM:
            v.decided = True
            return OK, True, val, pay
        return OK, False, None, None

    def _pick_node(self, modelId, maxPrice, exclude=NONE, excludeOperator=NONE, salt=0,
                   needCapacity=False, applyShareCap=False):
        eligible = []
        for i, n in enumerate(self.nodes):
            ok = (i != exclude and n.status == NODE_ACTIVE and 0 < n.ask.get(modelId, 0) <= maxPrice
                  and n.operatorIndex != excludeOperator
                  and (not needCapacity or (n.openSessions < n.maxSessions
                                            and ("node_caps" not in self.fixes
                                                 or (n.openSamples < MAX_OPEN_SAMPLES_PER_NODE
                                                     and n.openChecks < MAX_OPEN_CHECKS_PER_NODE)))))
            if ok and applyShareCap:
                op = self.operators[n.operatorIndex]
                ok = op.openSessions * 10000 < self.maxOperatorShareBps * (self.totalOpenSessions + 1)
            if ok:
                eligible.append(i)
        if not eligible:
            return None
        return eligible[self._rand("pick", salt, modelId) % len(eligible)]

    def _slash(self, nodeIndex, amount):
        n = self.nodes[nodeIndex]
        slashed = min(amount, n.bond)
        n.bond -= slashed
        n.failed += 1
        n.checkBps = self.newNodeCheckBps
        self.heldBonds -= slashed
        self.totalSlashed += slashed
        floor = self.minBond // 2 if "suspend_half" in self.fixes else self.minBond
        if n.status == NODE_ACTIVE and n.bond < floor:
            n.status = NODE_SUSPENDED
            self.activeNodes -= 1
        self._log("slash", node=nodeIndex, amount=slashed)
        return slashed

    def _split_fee(self, charge, modelId, lineageId, nodeIndex, holdVerifierShare):
        m = self.models[modelId]
        toNode = charge * self.nodeBps // 10000
        verifierShare = charge * self.verifierBps // 10000
        toRoyalty = charge * self.royaltyBps // 10000 if lineageId != NO_LINEAGE else 0
        toCreator = charge * m.creatorBps // 10000
        toBurn = charge - toNode - verifierShare - toRoyalty - toCreator
        toShareholders = toBurn * self.shareholderBps // 10000
        toBurn -= toShareholders
        self._transfer(self.nodes[nodeIndex].owner, toNode)
        self._transfer(m.creator, toCreator)
        if toRoyalty > 0:
            lin = self.lineages[lineageId]
            lin.royaltyPool += toRoyalty
            lin.requestsServed += 1
        if not holdVerifierShare:
            self.verifierPool += verifierShare
        self.dividendPool += toShareholders
        if toBurn > 0:
            self._burn(toBurn)
            self.totalBurned += toBurn
        return {"toNode": toNode, "verifierShare": verifierShare, "toRoyalty": toRoyalty,
                "toCreator": toCreator, "toShareholders": toShareholders, "toBurn": toBurn}

    def _open_check(self, inputHash, outputCommit, payer, charged, heldReward, modelId,
                    serverIndex, requestId=0, sessionId=0, receiptIndex=0):
        cid = self._alloc(self.checks, "nextCheckId")
        if cid is None:                              # v7: no free slot nearby, skip this check
            self.verifierPool += heldReward
            self.checksSkipped += 1
            return NONE
        c = Check(cid, inputHash, outputCommit, payer, charged, modelId,
                  serverIndex, requestId, sessionId, receiptIndex)
        self.nextCheckId = cid + 1
        peer = self._pick_node(modelId, 2 ** 63 - 1, exclude=serverIndex,
                               excludeOperator=self.nodes[serverIndex].operatorIndex,
                               salt=c.checkId ^ 0x5EED)
        if peer is not None:
            c.status = CHECK_PEER
            c.checkerIndex = peer
            c.peerTries = 1
            c.deadlineTick = self.tick + PEER_WINDOW_TICKS
            if heldReward > 0:
                c.checkReward = heldReward
            else:
                c.checkReward = min(self.peerCheckFee, self.verifierPool)
                self.verifierPool -= c.checkReward
        else:
            c.status = CHECK_COMPUTORS
            c.deadlineTick = self.tick + CHECK_WINDOW_TICKS
            self.verifierPool += heldReward
        self.checks.put(c)
        if "node_caps" in self.fixes:
            self.nodes[serverIndex].openChecks += 1
        return c.checkId

    def input_hash(self, promptHash, modelId, lineageId, seedCount, maxTokens, requestId,
                   oracleReplyHash=ZERO):
        """InferenceInput: what every honest node hashes before running the model."""
        return h("input", promptHash, self.models[modelId].specHash, oracleReplyHash, modelId,
                 lineageId, seedCount, maxTokens, requestId)

    # ---------------------------------------------------------------- models
    def ProposeModel(self, i, o):
        slot = len(self.models)
        if "slot_reuse" in self.fixes:               # v7: reuse a withdrawn proposal's slot first
            slot = next((k for k, x in enumerate(self.models) if x.status == 0), slot)
        if slot >= MAX_MODELS:
            self._refuse_full("models")
        if (not 0 < i["shardCount"] <= MAX_SHARDS or slot >= MAX_MODELS
                or not 0 <= i["creatorBps"] <= MAX_CREATOR_BPS
                or not LICENCE_MIT <= i["licence"] <= LICENCE_OTHER_APPROVED):
            o["returnCode"] = ERR_BAD_INPUT
        else:
            fees = self.oracles.content_fee * i["shardCount"] if self.contentReadEnabled else 0
            if self._reward < self.modelDeposit + fees:
                o["returnCode"] = ERR_PAYMENT
        if o["returnCode"] != OK:
            self._refund_all()
            return
        mid = slot
        m = Model(list(i["shardSha256"]), i["specHash"], i["creator"], self._inv, self.modelDeposit,
                  i["shortName"], i["shardCount"], i["creatorBps"], i["licence"], proposedEpoch=self.epoch)
        if mid == len(self.models):
            self.models.append(m)
        else:
            self.models[mid] = m
        self.heldDeposits += m.deposit
        for s in range(m.shardCount if self.contentReadEnabled else 0):
            qid = self.oracles.query_content(m.shardSha256[s], SHARD_MAX_SIZE, self.NotifyContentRead)
            self.contentQueryToShard[qid] = (mid, s)
        extra = self._reward - self.modelDeposit - fees
        self._transfer(self._inv, extra)
        o["modelId"] = mid

    def WithdrawProposal(self, i, o):
        """Proposed fix 'withdraw_stuck' (not in QGraft.h): recover a deposit two epochs after proposing."""
        self._refund_all()
        mid = i["modelId"]
        if "withdraw_stuck" not in self.fixes or mid >= len(self.models):
            o["returnCode"] = ERR_NOT_FOUND
            return
        m = self.models[mid]
        if (m.proposer != self._inv or m.status not in (MODEL_VERIFYING, MODEL_CANDIDATE)
                or self.epoch < m.proposedEpoch + 2 or m.deposit == 0):
            o["returnCode"] = ERR_WRONG_STATE
            return
        burn = m.deposit * 1000 // 10000 if "exhaust_burn" in self.fixes else 0
        o["refunded"] = m.deposit - burn
        self.heldDeposits -= m.deposit
        self._transfer(m.proposer, m.deposit - burn)
        self._burn(burn)
        self.totalBurned += burn
        m.deposit = 0
        m.status = 0 if "slot_reuse" in self.fixes else MODEL_RETIRED   # v7: slot freed

    def NotifyContentRead(self, queryId, success, reply):
        key = self.contentQueryToShard.pop(queryId, None)
        if key is None:
            return
        mid, s = key
        m = self.models[mid]
        if success and reply is not None and reply["size"] <= SHARD_MAX_SIZE:
            m.shardsVerified |= 1 << s
            m.failedChecks = 0
            if m.status == MODEL_VERIFYING and m.shardsVerified == (1 << m.shardCount) - 1:
                m.status = MODEL_CANDIDATE
        elif m.status == MODEL_ACTIVE and m.failedChecks < 255:
            m.failedChecks += 1

    # ---------------------------------------------------------------- operators and nodes
    def RegisterOperator(self, i, o):
        if self._inv in self.operatorByKey:
            o["returnCode"] = ERR_WRONG_STATE
        elif len(self.operators) >= MAX_OPERATORS:
            o["returnCode"] = ERR_FULL
        elif self._reward < self.operatorBond:
            o["returnCode"] = ERR_PAYMENT
        if o["returnCode"] != OK:
            self._refund_all()
            return
        op = Operator(self._inv, self.operatorBond, i.get("alias", ""))
        o["operatorIndex"] = len(self.operators)
        self.operators.append(op)
        self.operatorByKey[self._inv] = o["operatorIndex"]
        self.heldBonds += op.bond
        self._transfer(self._inv, self._reward - op.bond)

    def RegisterNode(self, i, o):
        key = i["nodeKey"]
        if key in self.nodeByOwner:
            idx = self.nodeByOwner[key]
            n = self.nodes[idx]
            if self._inv != key and self._inv != self.operators[n.operatorIndex].key:
                o["returnCode"] = ERR_NOT_ALLOWED
                self._refund_all()
                return
            n.bond += self._reward
            if n.status == NODE_SUSPENDED and n.bond >= self.minBond:
                n.status = NODE_ACTIVE
                n.checkBps = self.newNodeCheckBps
                self.activeNodes += 1
            self.heldBonds += self._reward
            o["nodeIndex"] = idx
            return
        if self._inv not in self.operatorByKey:
            o["returnCode"] = ERR_NOT_ALLOWED
        elif self._reward < self.minBond:
            o["returnCode"] = ERR_PAYMENT
        else:
            slot = len(self.nodes)
            if "slot_reuse" in self.fixes:           # v7: reuse a GONE node's slot first
                slot = next((k for k, x in enumerate(self.nodes) if x.status == NODE_GONE), slot)
            if slot >= self.maxNodes:
                o["returnCode"] = ERR_FULL
                self._refuse_full("nodes")
        if o["returnCode"] != OK:
            self._refund_all()
            return
        opi = self.operatorByKey[self._inv]
        n = Node(key, opi, self._reward, self.newNodeCheckBps,
                 maxSessions=6 if "sessions6" in self.fixes else DEFAULT_MAX_SESSIONS_PER_NODE)
        o["nodeIndex"] = slot
        if slot == len(self.nodes):
            self.nodes.append(n)
        else:
            self.nodes[slot] = n
        self.nodeByOwner[key] = o["nodeIndex"]
        self.activeNodes += 1
        self.heldBonds += n.bond
        self.operators[opi].nodes += 1

    def SetHosting(self, i, o):
        self._refund_all()
        idx = self.nodeByOwner.get(self._inv)
        if idx is None:
            o["returnCode"] = ERR_NOT_FOUND
            return
        mid, ask = i["modelId"], i["askPerKiloToken"]
        if mid >= len(self.models) or ask < 0 or (0 < ask < self.minAsk):
            o["returnCode"] = ERR_BAD_INPUT
            return
        m = self.models[mid]
        if ask > 0 and m.status != MODEL_ACTIVE:
            o["returnCode"] = ERR_NO_MODEL
            return
        n = self.nodes[idx]
        before = n.ask.get(mid, 0)
        n.ask[mid] = ask
        if before == 0 and ask > 0:
            m.hostCount += 1
        elif before > 0 and ask == 0 and m.hostCount > 0:
            m.hostCount -= 1

    def SetCapacity(self, i, o):
        self._refund_all()
        idx = self.nodeByOwner.get(self._inv)
        if idx is None:
            o["returnCode"] = ERR_NOT_FOUND
            return
        self.nodes[idx].maxSessions = i["maxSessions"]

    def ExitNode(self, i, o):
        self._refund_all()
        idx = self.nodeByOwner.get(self._inv)
        if idx is None:
            o["returnCode"] = ERR_NOT_FOUND
            return
        n = self.nodes[idx]
        o["released"] = 0
        if n.status == NODE_ACTIVE or (n.status == NODE_SUSPENDED and "exit_suspended" in self.fixes):
            if n.status == NODE_ACTIVE:
                self.activeNodes -= 1
            n.status = NODE_EXITING
            n.exitTick = self.tick + ANSWER_DEADLINE_TICKS + CHECK_WINDOW_TICKS
        elif n.status == NODE_EXITING and self.tick >= n.exitTick and n.bond > 0 and n.openSessions == 0:
            o["released"] = n.bond
            to = self.operators[n.operatorIndex].key if "bond_to_operator" in self.fixes else n.owner
            self._transfer(to, n.bond)
            self.heldBonds -= n.bond
            n.bond = 0
            if "slot_reuse" in self.fixes:           # v7: free the slot, key and host counts
                for mid, ask in n.ask.items():
                    if ask > 0 and self.models[mid].hostCount > 0:
                        self.models[mid].hostCount -= 1
                op = self.operators[n.operatorIndex]
                op.nodes = max(0, op.nodes - 1)
                del self.nodeByOwner[self._inv]
                n.status = NODE_GONE
        else:
            o["returnCode"] = ERR_WRONG_STATE

    # ---------------------------------------------------------------- single requests
    def RequestInference(self, i, o):
        mid = i["modelId"]
        lid = i.get("lineageId", NO_LINEAGE)
        if mid >= len(self.models) or self.models[mid].status != MODEL_ACTIVE:
            o["returnCode"] = ERR_NO_MODEL
        elif (i["maxTokens"] == 0 or i["maxPricePerKiloToken"] < self.minAsk
              or (lid != NO_LINEAGE and (lid >= MAX_LINEAGES or not self.lineages[lid].open
                                         or self.lineages[lid].modelId != mid))):
            o["returnCode"] = ERR_BAD_INPUT
        else:
            escrow = max(self.minFee, ceil_div(i["maxPricePerKiloToken"] * i["maxTokens"], 1000))
            oracle_fee = self.oracles.http_fee if i.get("useOracle") and self.httpReadEnabled else 0
            if i.get("useOracle") and not self.httpReadEnabled:
                o["returnCode"] = ERR_ORACLE_REFUSED
            elif self._reward < escrow + oracle_fee:
                o["returnCode"] = ERR_PAYMENT
        if o["returnCode"] == OK:
            rid = self._alloc(self.requests, "nextRequestId")
            if rid is None or ("ring_guard" not in self.fixes and self.requests.busy(rid)):
                o["returnCode"] = ERR_FULL
                self._refuse_full("requests")
        if o["returnCode"] != OK:
            self._refund_all()
            return
        r = Request(self.nextRequestId, self._inv, i["promptHash"], escrow, i["maxPricePerKiloToken"],
                    mid, lid, self.lineages[lid].seedCount if lid != NO_LINEAGE else 0, i["maxTokens"])
        o["requestId"] = r.requestId
        self.nextRequestId += 1
        self.heldEscrow += escrow
        self.requests.put(r)
        if i.get("useOracle"):
            qid = self.oracles.query_http(i["oracleQuery"], self.NotifyHttpRead)
            if qid < 0:
                self.heldEscrow -= escrow
                self._refund_all()
                o["returnCode"] = ERR_ORACLE_REFUSED
                del self.requests[r.requestId]
                return
            r.oracleQueryId = qid
            r.status = REQ_AWAITING_DATA
            self.httpQueryToRequest[qid] = r.requestId
        else:
            if not self._assign(r):
                o["returnCode"] = ERR_NO_HOSTS
        self._transfer(self._inv, self._reward - escrow - oracle_fee)

    def NotifyHttpRead(self, queryId, success, reply):
        rid = self.httpQueryToRequest.pop(queryId, None)
        if rid is None:
            return
        r = self.requests[rid]
        if r.status != REQ_AWAITING_DATA:
            return
        if not success:
            r.status = REQ_REFUNDED
            self.heldEscrow -= r.escrow
            self._transfer(r.requester, r.escrow)
            r.escrow = 0
            return
        r.oracleReplyHash = h("http-reply", reply["value"], reply["timestamp"])
        self._assign(r)

    def _assign(self, r):
        idx = self._pick_node(r.modelId, r.maxPrice, salt=r.requestId)
        if idx is None:
            r.status = REQ_REFUNDED
            self.heldEscrow -= r.escrow
            self._transfer(r.requester, r.escrow)
            r.escrow = 0
            return False
        r.inputHash = self.input_hash(r.promptHash, r.modelId, r.lineageId, r.lineageSeedCount,
                                      r.maxTokens, r.requestId, r.oracleReplyHash)
        r.nodeIndex = idx
        r.ask = self.nodes[idx].ask[r.modelId]
        r.status = REQ_ASSIGNED
        r.deadlineTick = self.tick + ANSWER_DEADLINE_TICKS
        return True

    def SubmitAnswer(self, i, o):
        self._refund_all()
        r = self.requests.get(i["requestId"])
        if r is None or r.status != REQ_ASSIGNED:
            o["returnCode"] = ERR_WRONG_STATE
            return
        n = self.nodes[r.nodeIndex]
        if n.owner != self._inv:
            o["returnCode"] = ERR_NOT_ALLOWED
            return
        if self.tick > r.deadlineTick:
            o["returnCode"] = ERR_TOO_LATE
            return
        if not 0 < i["outputTokens"] <= r.maxTokens:
            o["returnCode"] = ERR_BAD_INPUT
            return
        r.outputCommit = h("commit", i["outputHash"], i["outputTokens"])
        r.outputTokens = i["outputTokens"]
        charge = max(self.minFee, ceil_div(r.ask * i["outputTokens"], 1000))
        charge = min(charge, r.escrow)
        self._transfer(r.requester, r.escrow - charge)
        self.heldEscrow -= r.escrow
        r.escrow = 0
        r.charged = charge
        o["charged"] = charge
        sampled = self._rand("sample", r.outputCommit, r.requestId) % 10000 < n.checkBps
        o["sampled"] = sampled
        o["split"] = self._split_fee(charge, r.modelId, r.lineageId, r.nodeIndex, sampled)
        n.served += 1
        r.status = REQ_SETTLED
        if sampled:
            r.checkId = self._open_check(r.inputHash, r.outputCommit, r.requester, charge,
                                         o["split"]["verifierShare"], r.modelId, r.nodeIndex,
                                         requestId=r.requestId)
            o["checkId"] = r.checkId

    def ExpireRequest(self, i, o):
        if not self._take_keeper_fee(o):
            return
        r = self.requests.get(i["requestId"])
        if r is None or r.status != REQ_ASSIGNED or self.tick <= r.deadlineTick:
            o["returnCode"] = ERR_WRONG_STATE
            return
        r.status = REQ_REFUNDED
        self.heldEscrow -= r.escrow
        self._transfer(r.requester, r.escrow)
        s = self._slash(r.nodeIndex, self.minFee)
        self._burn(s)
        self.totalBurned += s
        r.escrow = 0

    # ---------------------------------------------------------------- sessions
    def OpenSession(self, i, o):
        mid = i["modelId"]
        lid = i.get("lineageId", NO_LINEAGE)
        if mid >= len(self.models) or self.models[mid].status != MODEL_ACTIVE:
            o["returnCode"] = ERR_NO_MODEL
        elif (i["maxPricePerKiloToken"] < self.minAsk or i["durationTicks"] == 0
              or i["durationTicks"] > MAX_SESSION_TICKS or self._reward <= self.minFee):
            o["returnCode"] = ERR_PAYMENT if self._reward <= self.minFee else ERR_BAD_INPUT
        elif lid != NO_LINEAGE and (lid >= MAX_LINEAGES or not self.lineages[lid].open
                                    or self.lineages[lid].modelId != mid):
            o["returnCode"] = ERR_BAD_INPUT
        if o["returnCode"] == OK:
            sid = self._alloc(self.sessions, "nextSessionId")
            if sid is None or ("ring_guard" not in self.fixes and self.sessions.busy(sid)):
                o["returnCode"] = ERR_FULL
                self._refuse_full("sessions")
        if o["returnCode"] == OK:
            salt = self.nextSessionId ^ 0x5E55
            excl = i.get("excludeNode", NONE) if "open_exclude" in self.fixes else NONE
            idx = self._pick_node(mid, i["maxPricePerKiloToken"], exclude=excl, salt=salt, needCapacity=True,
                                  applyShareCap=True)
            o["capRelaxed"] = False
            if idx is None:
                idx = self._pick_node(mid, i["maxPricePerKiloToken"], exclude=excl, salt=salt, needCapacity=True,
                                      applyShareCap=False)
                o["capRelaxed"] = idx is not None
            if idx is None:
                o["returnCode"] = ERR_NO_HOSTS
        if o["returnCode"] != OK:
            self._refund_all()
            return
        s = Session(self.nextSessionId, self._inv, mid, lid,
                    self.lineages[lid].seedCount if lid != NO_LINEAGE else 0, idx,
                    self.nodes[idx].ask[mid], self._reward - self.minFee, self.tick,
                    self.tick + i["durationTicks"])
        self.sessions.put(s)
        self.nextSessionId += 1
        self.heldEscrow += s.budget
        n = self.nodes[idx]
        n.openSessions += 1
        self.operators[n.operatorIndex].openSessions += 1
        self.totalOpenSessions += 1
        self._split_fee(self.minFee, mid, lid, idx, False)
        o.update(sessionId=s.sessionId, nodeIndex=idx, ask=s.ask)

    @staticmethod
    def receipt_state_digest(sessionId, receiptCount, cumulativeTokens, receiptRoot):
        return h("receipt-state", sessionId, receiptCount, cumulativeTokens, receiptRoot)

    def SettleBatch(self, i, o):
        self._refund_all()
        s = self.sessions.get(i["sessionId"])
        if s is None or s.status == SESSION_CLOSED:
            o["returnCode"] = ERR_WRONG_STATE
            return
        if self.nodes[s.nodeIndex].owner != self._inv:
            o["returnCode"] = ERR_NOT_ALLOWED
            return
        if i["receiptCount"] <= s.receiptsSettled or i["cumulativeTokens"] < s.tokensSettled:
            o["returnCode"] = ERR_BAD_INPUT
            return
        digest = self.receipt_state_digest(i["sessionId"], i["receiptCount"], i["cumulativeTokens"],
                                           i["receiptRoot"])
        if not sig_verify(s.user, digest, i["userSignature"]):
            o["returnCode"] = ERR_BAD_SIGNATURE
            return
        n = self.nodes[s.nodeIndex]
        if "node_caps" in self.fixes and (n.openSamples >= MAX_OPEN_SAMPLES_PER_NODE
                                          or n.openChecks >= MAX_OPEN_CHECKS_PER_NODE):
            o["returnCode"] = ERR_BUSY                   # v8: reveal samples / wait for checks first
            return
        owedTotal = min(ceil_div(s.ask * i["cumulativeTokens"], 1000), s.budget)
        owedNow = owedTotal - s.paid
        newReceipts = i["receiptCount"] - s.receiptsSettled
        o["paid"] = 0
        if owedNow > 0:
            self._split_fee(owedNow, s.modelId, s.lineageId, s.nodeIndex, False)
            s.paid += owedNow
            self.heldEscrow -= owedNow
            o["paid"] = owedNow
        samples = min(ceil_div(newReceipts * self.nodes[s.nodeIndex].checkBps, 10000), MAX_SAMPLES_PER_BATCH)
        o["sampleIds"] = []
        for k in range(samples):
            sid = self._alloc(self.samples, "nextSampleId")
            if sid is None:                          # v7: no free slot nearby, skip this sample
                self.samplesSkipped += 1
                continue
            smp = Sample(sid, s.sessionId,
                         s.receiptsSettled + self._rand("receipt", i["receiptRoot"], s.sessionId, k) % newReceipts,
                         i["receiptRoot"], self.tick + REVEAL_WINDOW_TICKS, nodeIndex=s.nodeIndex)
            self.samples.put(smp)
            if "node_caps" in self.fixes:
                n.openSamples += 1
            o["sampleIds"].append(smp.sampleId)
            self.nextSampleId = sid + 1
        o["sampled"] = samples
        s.receiptsSettled = i["receiptCount"]
        s.tokensSettled = i["cumulativeTokens"]
        s.receiptRoot = i["receiptRoot"]

    def RevealReceipt(self, i, o):
        self._refund_all()
        smp = self.samples.get(i["sampleId"])
        if (smp is None or smp.status != SAMPLE_AWAITING or self.tick > smp.revealBy
                or len(i["proof"]) > MERKLE_DEPTH):
            o["returnCode"] = ERR_WRONG_STATE
            return
        s = self.sessions[smp.sessionId]
        if self.nodes[s.nodeIndex].owner != self._inv:
            o["returnCode"] = ERR_NOT_ALLOWED
            return
        lf = merkle.leaf(smp.sessionId, smp.receiptIndex, i["inputHash"], i["outputCommit"], i["outputTokens"])
        if not merkle.verify(lf, smp.receiptIndex, i["proof"], smp.receiptRoot):
            o["returnCode"] = ERR_BAD_PROOF
            return
        smp.status = SAMPLE_REVEALED
        self._release(smp.nodeIndex, samples=1)
        smp.checkId = self._open_check(i["inputHash"], i["outputCommit"], s.user,
                                       ceil_div(s.ask * i["outputTokens"], 1000), 0, s.modelId,
                                       s.nodeIndex, sessionId=smp.sessionId, receiptIndex=smp.receiptIndex)
        o["checkId"] = smp.checkId

    def ExpireSample(self, i, o):
        if not self._take_keeper_fee(o):
            return
        smp = self.samples.get(i["sampleId"])
        if smp is None or smp.status != SAMPLE_AWAITING or self.tick <= smp.revealBy:
            o["returnCode"] = ERR_WRONG_STATE
            return
        smp.status = SAMPLE_EXPIRED
        self._release(smp.nodeIndex, samples=1)
        s = self.sessions[smp.sessionId]
        sl = self._slash(s.nodeIndex, self.minFee * self.slashMultiple)
        self._burn(sl)
        self.totalBurned += sl

    def CloseSession(self, i, o):
        self._refund_all()
        s = self.sessions.get(i["sessionId"])
        if s is None or s.status != SESSION_OPEN:
            o["returnCode"] = ERR_WRONG_STATE
            return
        is_host = self.nodes[s.nodeIndex].owner == self._inv
        if not is_host and self._inv != s.user and self.tick <= s.expiresTick:
            o["returnCode"] = ERR_NOT_ALLOWED
            return
        s.status = SESSION_CLOSING
        s.finalizeTick = self.tick if is_host else self.tick + SESSION_GRACE_TICKS

    def FinalizeSession(self, i, o):
        if not self._take_keeper_fee(o):
            return
        s = self.sessions.get(i["sessionId"])
        if s is None or s.status != SESSION_CLOSING or self.tick < s.finalizeTick:
            o["returnCode"] = ERR_WRONG_STATE
            return
        o["refunded"] = self._finalize(s)

    def _finalize(self, s):
        """Refund the unused budget and free the host's slot (FinalizeSession and v8's END_EPOCH valve)."""
        o = {}
        o["refunded"] = s.budget - s.paid
        if o["refunded"] > 0:
            self._transfer(s.user, o["refunded"])
            self.heldEscrow -= o["refunded"]
        s.status = SESSION_CLOSED
        n = self.nodes[s.nodeIndex]
        n.openSessions = max(0, n.openSessions - 1)
        op = self.operators[n.operatorIndex]
        op.openSessions = max(0, op.openSessions - 1)
        self.totalOpenSessions = max(0, self.totalOpenSessions - 1)
        return o["refunded"]

    # ---------------------------------------------------------------- checks
    def PeerCheck(self, i, o):
        self._refund_all()
        c = self.checks.get(i["checkId"])
        if c is None or c.status != CHECK_PEER or self.tick > c.deadlineTick:
            o["returnCode"] = ERR_WRONG_STATE
            return
        peer = self.nodes[c.checkerIndex]
        if peer.owner != self._inv:
            o["returnCode"] = ERR_NOT_ALLOWED
            return
        peer.peerChecks += 1
        o["agreed"] = i["outputCommit"] == c.outputCommit
        if o["agreed"]:
            c.status = CHECK_VERIFIED
            self._transfer(peer.owner, c.checkReward)
            peer.peerEarnings += c.checkReward
            c.checkReward = 0
            server = self.nodes[c.serverIndex]
            server.passed += 1
            self._release(c.serverIndex, checks=1)
            server.checkBps = max(self.baseCheckBps, server.checkBps * 3 // 4)
        else:
            c.status = CHECK_DISPUTED
            c.peerCommit = i["outputCommit"]
            c.deadlineTick = self.tick + CHECK_WINDOW_TICKS

    def AttestCheck(self, i, o):
        self._refund_all()
        if not self._is_computor(i["computorIndex"], self._inv):
            o["returnCode"] = ERR_NOT_COMPUTOR
            return
        c = self.checks.get(i["checkId"])
        if c is None:
            o["returnCode"] = ERR_NOT_FOUND
            return
        if c.status == CHECK_PEER and self.tick > c.deadlineTick:
            if "second_peer" in self.fixes:             # v4: the silent peer pays minFee
                sl = self._slash(c.checkerIndex, self.minFee)
                self._burn(sl)
                self.totalBurned += sl
            self.verifierPool += c.checkReward          # silent peer: computors take over
            c.checkReward = 0
            c.status = CHECK_COMPUTORS
            c.deadlineTick = self.tick + CHECK_WINDOW_TICKS
        if c.status not in (CHECK_COMPUTORS, CHECK_DISPUTED) or self.tick > c.deadlineTick:
            o["returnCode"] = ERR_WRONG_STATE
            return
        rc, decided, value, _ = self._cast_vote(VOTE_CHECK, c.checkId, i["computorIndex"], i["outputCommit"])
        o["returnCode"] = rc
        o["decided"] = decided
        if not decided:
            return
        if value == c.outputCommit:
            o["serverWasRight"] = True
            c.status = CHECK_VERIFIED
            self.nodes[c.serverIndex].passed += 1
            if c.checkerIndex != NONE and c.peerCommit != ZERO:
                amount = c.charged * self.slashMultiple
                if "peer_slash_floor" in self.fixes:
                    amount = max(amount, self.minFee * self.slashMultiple)
                sl = self._slash(c.checkerIndex, amount)
                self._burn(sl)
                self.totalBurned += sl
        else:
            o["serverWasRight"] = False
            c.status = CHECK_SLASHED
            amount = max(c.charged * self.slashMultiple, self.minFee * self.slashMultiple)
            rest = self._slash(c.serverIndex, amount)
            if rest >= c.charged:
                self._transfer(c.payer, c.charged)
                rest -= c.charged
            if c.checkerIndex != NONE and value == c.peerCommit:
                bounty = rest // 2
                self._transfer(self.nodes[c.checkerIndex].owner, bounty + c.checkReward)
                rest -= bounty
                c.checkReward = 0
            self._burn(rest)
            self.totalBurned += rest
        if c.checkReward > 0:
            self.verifierPool += c.checkReward
            c.checkReward = 0
        self._release(c.serverIndex, checks=1)

    def AttestShards(self, i, o):
        """v5: while ContentRead is off, computors attest that every shard downloads and matches."""
        self._refund_all()
        if not self._is_computor(i["computorIndex"], self._inv):
            o["returnCode"] = ERR_NOT_COMPUTOR
            return
        if self.contentReadEnabled or "sampled_shards" in self.fixes or i["modelId"] >= len(self.models):
            o["returnCode"] = ERR_WRONG_STATE
            return
        m = self.models[i["modelId"]]
        if m.status not in (MODEL_VERIFYING, MODEL_ACTIVE):
            o["returnCode"] = ERR_WRONG_STATE
            return
        rc, decided, _, pay = self._cast_vote(VOTE_SHARDS, self.epoch * 65536 + i["modelId"], i["computorIndex"],
                                              m.specHash, 1 if i["available"] else 0)
        o["returnCode"] = rc
        o["decided"] = decided
        if not decided:
            return
        o["available"] = pay == 1
        if pay == 1:
            m.shardsVerified = (1 << m.shardCount) - 1
            m.failedChecks = 0
            if m.status == MODEL_VERIFYING:
                m.status = MODEL_CANDIDATE
        elif m.status == MODEL_ACTIVE and m.failedChecks < 255:
            m.failedChecks += 1

    def _shard_total(self):
        return sum(m.shardCount for m in self.models if m.status in (MODEL_VERIFYING, MODEL_ACTIVE))

    def shard_assignment(self, cidx):
        """v6 GetShardAssignment: computor c checks shard (c + epoch offset) mod total this epoch."""
        total = self._shard_total()
        if total == 0 or cidx >= COMPUTORS:
            return None
        target = (int.from_bytes(h("shard-offset", self.epoch, 0x5A4D5A4D)[:8], "little") + cidx) % total
        for k, m in enumerate(self.models):
            if m.status not in (MODEL_VERIFYING, MODEL_ACTIVE):
                continue
            if target < m.shardCount:
                return k, target, m.shardSha256[target]
            target -= m.shardCount
        return None

    def ReportShard(self, i, o):
        self._refund_all()
        c = i["computorIndex"]
        if not self._is_computor(c, self._inv):
            o["returnCode"] = ERR_NOT_COMPUTOR
            return
        if "sampled_shards" not in self.fixes or self.contentReadEnabled:
            o["returnCode"] = ERR_WRONG_STATE
            return
        if c in self.shardReported:
            o["returnCode"] = ERR_ALREADY_VOTED
            return
        a = self.shard_assignment(c)
        if a is None:
            o["returnCode"] = ERR_WRONG_STATE
            return
        key = (a[0], a[1])
        book = self.shardOk if i["available"] else self.shardMissing
        book[key] = book.get(key, 0) + 1
        self.shardReported.add(c)
        self.attestCount[c] += 1
        self.totalAttests += 1
        o["modelId"], o["shard"] = key

    def _tally_shards(self):
        total = self._shard_total()
        need = max(1, min(3, COMPUTORS // total)) if total else 1
        out = {}
        for k, m in enumerate(self.models):
            if m.status not in (MODEL_VERIFYING, MODEL_ACTIVE):
                continue
            ok = [self.shardOk.get((k, j), 0) for j in range(m.shardCount)]
            miss = [self.shardMissing.get((k, j), 0) for j in range(m.shardCount)]
            any_missing = any(ms > o_ and ms >= 2 for o_, ms in zip(ok, miss))
            all_ok = all(o_ >= need for o_ in ok)
            if m.status == MODEL_VERIFYING and all_ok and not any_missing:
                m.status = MODEL_CANDIDATE
                m.shardsVerified = (1 << m.shardCount) - 1
            elif m.status == MODEL_ACTIVE and any_missing and m.failedChecks < 255:
                m.failedChecks += 1
            elif m.status == MODEL_ACTIVE and all_ok and not any_missing:
                m.failedChecks = 0
            out[k] = {"min_checkers": min(ok) if ok else 0, "missing": any_missing}
        self.shardOk, self.shardMissing, self.shardReported = {}, {}, set()
        self.last_tally = out

    def ReassignPeer(self, i, o):
        """v4 (R3): after a peer misses its window, it pays minFee and one more peer is tried."""
        if not self._take_keeper_fee(o):
            return
        c = self.checks.get(i["checkId"])
        if "second_peer" not in self.fixes or c is None or c.status != CHECK_PEER or self.tick <= c.deadlineTick:
            o["returnCode"] = ERR_WRONG_STATE
            return
        sl = self._slash(c.checkerIndex, self.minFee)
        self._burn(sl)
        self.totalBurned += sl
        peer = None
        if c.peerTries < 2:
            peer = self._pick_node(c.modelId, 2 ** 63 - 1, exclude=c.checkerIndex,
                                   excludeOperator=self.nodes[c.serverIndex].operatorIndex, salt=c.checkId ^ 0x5EED2)
        o["reassigned"] = peer is not None
        if peer is not None:
            c.checkerIndex = peer
            c.peerTries += 1
            c.deadlineTick = self.tick + PEER_WINDOW_TICKS
        else:
            self.verifierPool += c.checkReward
            c.checkReward = 0
            c.status = CHECK_COMPUTORS
            c.deadlineTick = self.tick + CHECK_WINDOW_TICKS

    # ---------------------------------------------------------------- evolution
    def CommitHiddenTests(self, i, o):
        self._refund_all()
        ok = self._is_computor(i["computorIndex"], self._inv)
        if not ok or i["lineageId"] >= MAX_LINEAGES:
            o["returnCode"] = ERR_BAD_INPUT if ok else ERR_NOT_COMPUTOR
            return
        rc, decided, value, _ = self._cast_vote(VOTE_TEST_COMMIT, i["lineageId"] * 65536 + self.epoch,
                                                i["computorIndex"], i["commitHash"])
        o["returnCode"] = rc
        o["decided"] = decided
        if decided:
            lin = self.lineages[i["lineageId"]]
            lin.testCommit = value
            lin.revealed = 0

    def SubmitLineage(self, i, o):
        lid = i["lineageId"]
        seeds = list(i["seeds"])
        if lid >= MAX_LINEAGES or not 0 < len(seeds) <= MAX_SUBMIT_SEEDS:
            o["returnCode"] = ERR_BAD_INPUT
        else:
            lin = self.lineages[lid]
            if not lin.open or lin.revealed or lin.seedCount + len(seeds) > MAX_SEEDS:
                o["returnCode"] = ERR_WRONG_STATE
            elif len(self.submissions) >= MAX_SUBMISSIONS:
                o["returnCode"] = ERR_FULL
            elif self._reward < self.submitDeposit:
                o["returnCode"] = ERR_PAYMENT
        if o["returnCode"] != OK:
            self._refund_all()
            return
        s = Submission(seeds, self._inv, self.submitDeposit, lid, self.lineages[lid].seedCount,
                       i["claimedPracticeScore"], epoch=self.epoch)
        o["submissionId"] = len(self.submissions)
        self.submissions.append(s)
        self.heldDeposits += s.deposit
        self._transfer(self._inv, self._reward - s.deposit)

    def RevealHiddenTests(self, i, o):
        self._refund_all()
        if i["lineageId"] >= MAX_LINEAGES:
            o["returnCode"] = ERR_BAD_INPUT
            return
        lin = self.lineages[i["lineageId"]]
        if lin.testCommit == ZERO or h(i["secret"]) != lin.testCommit:
            o["returnCode"] = ERR_BAD_REVEAL
            return
        lin.revealed = 1

    def AttestChampion(self, i, o):
        self._refund_all()
        ok = self._is_computor(i["computorIndex"], self._inv)
        if not ok or i["lineageId"] >= MAX_LINEAGES:
            o["returnCode"] = ERR_BAD_INPUT if ok else ERR_NOT_COMPUTOR
            return
        lin = self.lineages[i["lineageId"]]
        if not lin.revealed:
            o["returnCode"] = ERR_WRONG_STATE
            return
        rc, decided, _, payload = self._cast_vote(VOTE_CHAMPION, i["lineageId"] * 65536 + self.epoch,
                                                  i["computorIndex"], i["outputsHash"], i["hiddenScore"])
        o["returnCode"] = rc
        o["decided"] = decided
        if decided:
            lin.championScore = payload
            lin.championScoreEpoch = self.epoch

    def AttestEvolution(self, i, o):
        self._refund_all()
        ok = self._is_computor(i["computorIndex"], self._inv)
        if not ok or i["submissionId"] >= len(self.submissions):
            o["returnCode"] = ERR_NOT_FOUND if ok else ERR_NOT_COMPUTOR
            return
        s = self.submissions[i["submissionId"]]
        if s.status != SUB_OPEN or not self.lineages[s.lineageId].revealed:
            o["returnCode"] = ERR_WRONG_STATE
            return
        payload = i["hiddenScore"] * 4 + (2 if i["guardOk"] else 0) + (1 if i["claimOk"] else 0)
        # QGraft.h keys this vote by submissionId alone, but submission ids restart at 0 every epoch
        subject = i["submissionId"] if "vote_epoch_key" not in self.fixes else self.epoch * 65536 + i["submissionId"]
        rc, decided, _, pay = self._cast_vote(VOTE_EVOLUTION, subject, i["computorIndex"],
                                              i["outputsHash"], payload)
        o["returnCode"] = rc
        o["decided"] = decided
        if not decided:
            return
        if pay % 2 == 0:
            s.status = SUB_REJECTED
            self.heldDeposits -= s.deposit
            self._burn(s.deposit)
            self.totalBurned += s.deposit
            s.deposit = 0
        else:
            s.status = SUB_VERIFIED
            s.hiddenScore = pay // 4
            s.guardOk = (pay // 2) % 2

    # ---------------------------------------------------------------- governance
    def SetShareholderProposal(self, variable, value, accepted=True):
        """Shareholder vote outcome for this epoch; applied in END_EPOCH like the C++."""
        self.proposals.append((variable, value, accepted))

    # ---------------------------------------------------------------- epoch hooks
    def BEGIN_EPOCH(self):
        if self.activeModels == 0 or not self.contentReadEnabled:
            return
        hh = h(self.spectrum_digest(), self.epoch)
        active = [k for k, m in enumerate(self.models) if m.status == MODEL_ACTIVE]
        mid = active[int.from_bytes(hh[:8], "little") % len(active)]
        m = self.models[mid]
        shard = int.from_bytes(hh[8:16], "little") % m.shardCount
        # QGraft.h: "fee paid from the contract's balance (topped up from the dividend share by vote)"
        fee = self.oracles.content_fee
        if "recheck_fee" in self.fixes:
            if self.dividendPool + self.verifierPool < fee:
                self.recheck_skipped += 1
                return                                   # fix: skip the re-check rather than spend held money
            from_div = min(fee, self.dividendPool)
            self.dividendPool -= from_div
            self.verifierPool -= fee - from_div
        qid = self.oracles.query_content(m.shardSha256[shard], SHARD_MAX_SIZE, self.NotifyContentRead,
                                         payer_is_contract_balance=True)
        if qid >= 0 and "recheck_fee" not in self.fixes:
            self.recheck_fees += fee                     # paid out of money the contract owes others
        if qid >= 0:
            self.contentQueryToShard[qid] = (mid, shard)

    def END_EPOCH(self):
        report = {"grafted": [], "royalties": 0, "verifierPaid": 0, "dividends": 0, "applied": [], "valve": None}
        # v8 safety valve: END_EPOCH runs even when the fee reserve is empty, so return escrow here
        if "reserve_valve" in self.fixes and self.feeReserve is not None and self.feeReserve < LOW_RESERVE:
            refunded = sessions = requests = 0
            for s in list(self.sessions.values()):
                if ((s.status == SESSION_CLOSING and self.tick >= s.finalizeTick)
                        or (s.status == SESSION_OPEN and self.tick > s.expiresTick)):
                    refunded += self._finalize(s)
                    sessions += 1
            for r in list(self.requests.values()):
                if r.status == REQ_ASSIGNED and self.tick > r.deadlineTick and r.escrow > 0:
                    self._transfer(r.requester, r.escrow)
                    self.heldEscrow -= r.escrow
                    refunded += r.escrow
                    r.escrow = 0
                    r.status = REQ_REFUNDED
                    requests += 1
            report["valve"] = {"sessions": sessions, "requests": requests, "refunded": refunded}
        # 0. v6: tally this epoch's sampled shard reports
        if "sampled_shards" in self.fixes and not self.contentReadEnabled:
            self._tally_shards()
        # 1. accepted shareholder proposals
        for variable, value, accepted in self.proposals:
            if not accepted:
                continue
            applied = self._apply_proposal(variable, value)
            report["applied"].append((variable, value, applied))
        self.proposals = []
        # 2-3. evolution and royalties
        for l, lin in enumerate(self.lineages):
            best = None
            if lin.championScoreEpoch == self.epoch:
                for k, s in enumerate(self.submissions):
                    if (s.lineageId == l and s.status == SUB_VERIFIED and s.hiddenScore <= lin.championScore):
                        s.noGain = True                  # v7: verified, but no better than the champion
                    if (s.lineageId != l or s.status != SUB_VERIFIED or not s.guardOk
                            or s.baseSeedCount != lin.seedCount or s.hiddenScore <= lin.championScore):
                        continue
                    if best is None or s.hiddenScore > best[1].hiddenScore:
                        best = (k, s)
            if best is not None:
                k, s = best
                lin.seeds.extend(s.seeds)
                lin.seedAuthor.extend([s.miner] * len(s.seeds))
                lin.championScore = s.hiddenScore
                s.status = SUB_GRAFTED
                report["grafted"].append((l, k, len(s.seeds), s.hiddenScore))
            if lin.seedCount > 0 and lin.royaltyPool > 0:
                per = lin.royaltyPool // lin.seedCount
                if per > 0:
                    for author in lin.seedAuthor:
                        self._transfer(author, per)
                    lin.royaltyPool -= per * lin.seedCount
                    report["royalties"] += per * lin.seedCount
            lin.testCommit = ZERO
            lin.revealed = 0
        # 4. deposits of honest or unjudged submissions
        for s in self.submissions:
            if s.status != SUB_REJECTED and s.deposit > 0:
                burn = s.deposit * 2500 // 10000 if (getattr(s, "noGain", False) and "exhaust_burn" in self.fixes) else 0
                self._transfer(s.miner, s.deposit - burn)
                self._burn(burn)
                self.totalBurned += burn
                report.setdefault("noGainBurned", 0)
                report["noGainBurned"] += burn
                self.heldDeposits -= s.deposit
                s.deposit = 0
        self.submissions = []
        # 5. verifier pool to computors by attestations
        if self.totalAttests > 0 and self.verifierPool > 0:
            per = self.verifierPool // self.totalAttests
            if per > 0:
                for c in range(COMPUTORS):
                    if self.attestCount[c] > 0:
                        amt = per * self.attestCount[c]
                        self._transfer(self.computor(c), amt)
                        self.verifierPool -= amt
                        report["verifierPaid"] += amt
        self.attestCount = [0] * COMPUTORS
        self.totalAttests = 0
        # 6. dividends
        per_share = self.dividendPool // COMPUTORS
        if per_share > 0 and self.shareholders:
            for who, shares in self.shareholders.items():
                self._transfer(who, per_share * shares)
            self.dividendPool -= per_share * COMPUTORS
            report["dividends"] = per_share * COMPUTORS
        self.epoch += 1
        return report

    def _apply_proposal(self, var, val):
        if var == VAR_ACTIVATE_MODEL and 0 <= val < len(self.models):
            m = self.models[val]
            if m.status != MODEL_CANDIDATE:
                return False
            m.status = MODEL_ACTIVE
            if m.deposit > 0:
                self.heldDeposits -= m.deposit
                self._transfer(m.proposer, m.deposit)
                m.deposit = 0
            self.activeModels += 1
            return True
        if var == VAR_RETIRE_MODEL and 0 <= val < len(self.models):
            m = self.models[val]
            if m.status != MODEL_ACTIVE:
                return False
            m.status = MODEL_RETIRED
            self.activeModels -= 1
            for lin in self.lineages:
                if lin.modelId == val:
                    lin.open = 0
            return True
        if var == VAR_OPEN_LINEAGE and val >= 0:
            lid, mid = val % 256, val // 256
            if lid >= MAX_LINEAGES or mid >= len(self.models) or self.models[mid].status != MODEL_ACTIVE:
                return False
            lin = self.lineages[lid]
            if lin.modelId != mid:
                lin.seeds, lin.seedAuthor, lin.championScore, lin.modelId = [], [], 0, mid
            lin.open = 1
            return True
        if var == VAR_CLOSE_LINEAGE and 0 <= val < MAX_LINEAGES:
            self.lineages[val].open = 0
            return True
        simple = {VAR_MIN_ASK: "minAsk", VAR_MIN_FEE: "minFee", VAR_MIN_BOND: "minBond",
                  VAR_SLASH_MULTIPLE: "slashMultiple", VAR_OPERATOR_BOND: "operatorBond"}
        if var in simple and val > 0:
            setattr(self, simple[var], val)
            return True
        if var == VAR_BASE_CHECK_BPS and 0 < val <= 10000:
            self.baseCheckBps = val
            return True
        if var == VAR_PEER_CHECK_FEE and val >= 0:
            self.peerCheckFee = val
            return True
        if var == VAR_KEEPER_FEE and 0 <= val <= 1_000_000:
            self.keeperFee = val
            return True
        if var == VAR_MAX_OPERATOR_SHARE_BPS and 0 < val <= 10000:
            self.maxOperatorShareBps = val
            return True
        if var in (VAR_CONTENTREAD, VAR_HTTPREAD) and val in (0, 1) and "oracle_optional" in self.fixes:
            setattr(self, "contentReadEnabled" if var == VAR_CONTENTREAD else "httpReadEnabled", val == 1)
            return True
        if var == VAR_SHAREHOLDER_BPS and 0 <= val <= 10000:
            self.shareholderBps = val
            return True
        room = lambda nb, vb, rb: nb + vb + rb + MAX_CREATOR_BPS <= 10000
        if var == VAR_NODE_BPS and val >= 0 and room(val, self.verifierBps, self.royaltyBps):
            self.nodeBps = val
            return True
        if var == VAR_VERIFIER_BPS and val >= 0 and room(self.nodeBps, val, self.royaltyBps):
            self.verifierBps = val
            return True
        if var == VAR_ROYALTY_BPS and val >= 0 and room(self.nodeBps, self.verifierBps, val):
            self.royaltyBps = val
            return True
        return False


# Contract versions: v3 = before the simulation's fixes, v4 = fixes, v5 = fixes + optional oracles
V4 = ("recheck_fee", "vote_evict", "exit_suspended", "open_exclude", "vote_epoch_key", "suspend_half",
      "peer_slash_floor", "withdraw_stuck", "bond_to_operator", "sessions6", "second_peer")
V6 = V4 + ("oracle_optional", "sampled_shards")
VERSIONS = {"v3": (), "v4": V4, "v5": V4 + ("oracle_optional",), "v6": V6,
            "v7": V6 + ("ring_guard", "slot_reuse", "exhaust_burn")}
VERSIONS["v8"] = VERSIONS["v7"] + ("small_rings", "node_caps", "keeper_fee", "write_on_success", "reserve_valve")
CURRENT = VERSIONS["v8"]


def version_of(fixes):
    for name, f in VERSIONS.items():
        if set(f) == set(fixes):
            return name
    return "custom"
