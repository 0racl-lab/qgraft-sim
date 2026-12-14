# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""
exhaust.py - table-exhaustion attacks on QGraft's fixed-size tables.

Each attack runs in a small fresh network with the tables shrunk (the logic is the same at
any size; small tables make the run quick). Every attack reports what an attacker achieves
and what it costs, under whichever contract version the world uses.
"""

from .world import World
from . import contract as C
from .crypto import h
from .backends import FakeBackend


def mini_world(fixes, nodes=8, seed="exhaust", hosts_per_model=None):
    w = World(seed=seed, faulty_share=0.1, sig_kind="fast", fixes=fixes)
    c = w.contract
    proposer = h("ex-proposer")
    w.fund(proposer, 10 ** 13)
    be = FakeBackend()
    shards = [w.oracles.host_sized(f"ex-{seed}-{i}", 10 * 2 ** 20) for i in range(2)]
    out = c.invoke("ProposeModel", proposer, c.modelDeposit + 2 * w.oracles.content_fee, shardSha256=shards,
                   shardCount=2, specHash=be.spec_hash, creator=h("ex-creator"), creatorBps=0,
                   licence=C.LICENCE_MIT, shortName="ex-model")
    mid = out["modelId"]
    w.advance(3)
    if not c.contentReadEnabled:
        if w.confirm_shards(mid) is None:
            w.end_epoch()
    c.SetShareholderProposal(C.VAR_ACTIVATE_MODEL, mid)
    w.end_epoch()
    w.backends[mid] = be
    for k in range(nodes):
        w.operator(f"ex-op-{k}")
        agent, _ = w.add_node(f"ex-node-{k}", f"ex-op-{k}", bond=2 * c.minBond)
        if hosts_per_model is None or k < hosts_per_model:
            c.invoke("SetHosting", agent.id, modelId=mid, askPerKiloToken=2000)
    return w, mid, proposer


def ring_overwrite(fixes, size=64):
    """Settle many batches and answer many requests while nobody reveals or checks."""
    w, mid, _ = mini_world(fixes)
    c = w.contract
    c.resize(checks=size, samples=size)
    for n in w.nodes:
        n.b["peer"] = "silent"
        n.b["reveal"] = False
        n.b["settle_every"] = 2
    users = [w.user(f"ro-{i}", sig_kind="fast") for i in range(24)]
    for u in users:
        if u.open_session(mid, 400_000, 3000)["returnCode"] != C.OK:
            continue                              # v8: nodes holding 4 unrevealed samples get no new sessions
        for k in range(12):
            u.chat(f"q{k}")
    alice = w.user("ro-requester", sig_kind="fast")
    for k in range(3 * size):
        o = c.invoke("RequestInference", alice.id, 5000, promptHash=h("p", k), modelId=mid, maxTokens=50,
                     maxPricePerKiloToken=3000)
        if o["returnCode"] == C.OK:
            w.node_by_index[c.requests[o["requestId"]].nodeIndex].serve_request(o["requestId"], f"p{k}")
    return {"samples_overwritten": c.samples.overwritten_live, "checks_overwritten": c.checks.overwritten_live,
            "samples_skipped": c.samplesSkipped, "checks_skipped": c.checksSkipped,
            "stranded": c.ledger.balance(c.ADDRESS) - c.liabilities(), "conserved": w.ledger.conserved()}


def vote_eviction(fixes, size=8):
    """Open more computor votes than the vote table holds, each part-way through."""
    w, mid, _ = mini_world(fixes, hosts_per_model=1)     # one host: every check goes straight to computors
    c = w.contract
    c.resize(votes=size)
    alice = w.user("ve-requester", sig_kind="fast")
    host = w.nodes[0]
    checks = []
    for k in range(200):
        o = c.invoke("RequestInference", alice.id, 5000, promptHash=h("v", k), modelId=mid, maxTokens=50,
                     maxPricePerKiloToken=3000)
        _, sub = host.serve_request(o["requestId"], f"v{k}")
        if sub.get("checkId") not in (None, C.NONE):
            checks.append(sub["checkId"])
        if len(checks) >= 3 * size:
            break
    full = 0
    for cid in checks:                                   # 100 computors attest each, none reaches 451 yet
        chk = c.checks[cid]
        for ci in range(100):
            out = c.invoke("AttestCheck", w.computors.ids[ci], computorIndex=ci, checkId=cid,
                           outputCommit=chk.outputCommit)
            if out["returnCode"] == C.ERR_FULL:
                full += 1
                break
    # the first checks' computors try to finish their vote
    first = checks[0]
    again = c.invoke("AttestCheck", w.computors.ids[0], computorIndex=0, checkId=first,
                     outputCommit=c.checks[first].outputCommit)
    return {"opened": len(checks), "evicted_live": c.votes_evicted_live, "refused_full": full,
            "computor0_voted_twice": again["returnCode"] == C.OK}


def session_block(fixes, size=64):
    """One long-lived session, then normal churn until the session counter comes round."""
    w, mid, _ = mini_world(fixes)
    c = w.contract
    c.resize(sessions=size)
    camper = w.user("camper", sig_kind="fast")
    camper.open_session(mid, 100_000, 3000, duration=C.MAX_SESSION_TICKS)
    refused = 0
    for k in range(3 * size):
        u = w.user(f"sb-{k}", sig_kind="fast")
        out = u.open_session(mid, 50_000, 3000)
        if out["returnCode"] == C.ERR_FULL:
            refused += 1
            continue
        node = u.node()
        c.invoke("CloseSession", node.id, sessionId=u.session)
        c.invoke("FinalizeSession", node.id, reward=c.keeper_fee(), sessionId=u.session)
    return {"attempts": 3 * size, "refused": refused}


def node_cycling(fixes, slots=32):
    """Register nodes until the table is full, exit them all, then an honest operator tries to join."""
    w, mid, _ = mini_world(fixes, nodes=0)
    c = w.contract
    c.maxNodes = slots
    w.operator("cycler")
    w.operator("honest-op")
    bal0 = w.ledger.balance(w.operators["cycler"])
    agents = []
    while True:
        a, out = w.add_node(f"cyc-{len(agents)}", "cycler")
        if out["returnCode"] != C.OK:
            break
        agents.append(a)
    for a in agents:
        c.invoke("ExitNode", a.id)
    w.advance(C.ANSWER_DEADLINE_TICKS + C.CHECK_WINDOW_TICKS + 1)
    for a in agents:
        c.invoke("ExitNode", a.id)
    cost = bal0 - w.ledger.balance(w.operators["cycler"])
    _, out = w.add_node("newcomer", "honest-op")
    return {"filled": len(agents), "attacker_cost": cost, "honest_join": out["returnCode"] == C.OK}


def model_cycling(fixes):
    """Fill the 16 model slots with proposals, withdraw them all, then an honest proposal arrives."""
    w = World(seed="mc", sig_kind="fast", fixes=fixes)
    c = w.contract
    att = h("model-cycler")
    w.fund(att, 10 ** 13)
    bal0 = w.ledger.balance(att)
    fee = w.oracles.content_fee if c.contentReadEnabled else 0
    made = []
    for k in range(C.MAX_MODELS):
        sha = w.oracles.host_sized(f"junk-{k}", 1024)
        out = c.invoke("ProposeModel", att, c.modelDeposit + fee, shardSha256=[sha], shardCount=1,
                       specHash=h("junk", k), creator=att, creatorBps=0, licence=C.LICENCE_MIT, shortName=f"j{k}")
        if out["returnCode"] == C.OK:
            made.append(out["modelId"])
    w.end_epoch()
    w.end_epoch()
    withdrawn = sum(c.invoke("WithdrawProposal", att, modelId=k).get("returnCode") == C.OK for k in made)
    honest = h("honest-proposer")
    w.fund(honest, 10 ** 11)
    sha = w.oracles.host_sized("real-model", 1024)
    out = c.invoke("ProposeModel", honest, c.modelDeposit + fee, shardSha256=[sha], shardCount=1,
                   specHash=h("real"), creator=honest, creatorBps=0, licence=C.LICENCE_MIT, shortName="real")
    return {"filled": len(made), "withdrawn": withdrawn, "attacker_cost": bal0 - w.ledger.balance(att),
            "honest_proposal": out["returnCode"] == C.OK}


def submission_flood(fixes, flood=C.MAX_SUBMISSIONS):
    """Fill an epoch's submission slots with honest but useless entries."""
    w, mid, _ = mini_world(fixes)
    c = w.contract
    c.SetShareholderProposal(C.VAR_OPEN_LINEAGE, 0 + 256 * mid)
    w.end_epoch()
    secret = h("flood-secret", c.epoch)
    w.computors.vote_until_decided("CommitHiddenTests", lambda: (h(secret),), lineageId=0)
    att = h("flooder")
    w.fund(att, 10 ** 12)
    bal0 = w.ledger.balance(att)
    ids = []
    for k in range(flood):
        out = c.invoke("SubmitLineage", att, c.submitDeposit, seeds=[k + 1], lineageId=0, claimedPracticeScore=100)
        if out["returnCode"] == C.OK:
            ids.append(out["submissionId"])
    miner = h("real-miner")
    w.fund(miner, 10 ** 9)
    real = c.invoke("SubmitLineage", miner, c.submitDeposit, seeds=[999], lineageId=0, claimedPracticeScore=200)
    c.invoke("RevealHiddenTests", att, lineageId=0, secret=secret)
    champ = 5000
    w.computors.vote_until_decided("AttestChampion", lambda: (h("champ-out"), champ), lineageId=0)
    tx0 = w.computors.tx
    for sid in ids:                                       # computors must judge every one
        w.computors.vote_until_decided("AttestEvolution", lambda: (h("junk-out"), champ, True, True),
                                       submissionId=sid)
    computor_tx = w.computors.tx - tx0
    w.end_epoch()
    return {"filled": len(ids), "real_miner_refused": real["returnCode"] == C.ERR_FULL,
            "attacker_cost": bal0 - w.ledger.balance(att), "computor_tx": computor_tx}


def capacity_squat(fixes, evict_after=None):
    """Open sessions on every node slot and sit on them. Optionally nodes evict idle sessions."""
    w, mid, _ = mini_world(fixes)
    c = w.contract
    squatter = w.user("squatter", funds=10 ** 10, sig_kind="fast")
    bal0 = w.ledger.balance(squatter.id)
    held = []
    while True:
        out = c.invoke("OpenSession", squatter.id, 2 * c.minFee, modelId=mid, lineageId=C.NO_LINEAGE,
                       maxPricePerKiloToken=3000, durationTicks=50_000, excludeNode=C.NONE)
        if out["returnCode"] != C.OK:
            break
        held.append(out["sessionId"])
    honest = w.user("honest-chatter", sig_kind="fast")
    before = honest.open_session(mid, 100_000, 3000)["returnCode"]
    after = None
    if evict_after is not None:
        w.advance(evict_after + 1)
        for n in w.nodes:                                 # node software: close sessions idle too long
            for sid in held:
                s = c.sessions.get(sid)
                if s and s.status == C.SESSION_OPEN and s.nodeIndex == n.index:
                    c.invoke("CloseSession", n.id, sessionId=sid)
                    c.invoke("FinalizeSession", n.id, reward=c.keeper_fee(), sessionId=sid)
        after = honest.open_session(mid, 100_000, 3000)["returnCode"]
    return {"slots": len(held), "cost_to_fill": bal0 - w.ledger.balance(squatter.id) + len(held) * c.minFee,
            "open_fee_burned_or_paid": len(held) * c.minFee, "honest_before": before, "honest_after": after}


def sample_flood(fixes, size=32):
    """One node settles after every reply and never reveals, trying to fill the sample table."""
    w, mid, _ = mini_world(fixes, nodes=4, seed="flood")
    c = w.contract
    c.resize(checks=size, samples=size)
    bad = w.nodes[0]
    bad.b["reveal"] = False
    bad.b["settle_every"] = 1
    for n in w.nodes[1:]:
        n.b["settle_every"] = 2
    users = [w.user(f"sf-{i}", sig_kind="fast") for i in range(16)]
    for u in users:
        u.open_session(mid, 400_000, 3000)
    for k in range(10):
        for u in users:
            u.chat(f"q{k}")
    bad_open = sum(1 for s in c.samples.values()
                   if s.status == C.SAMPLE_AWAITING and s.nodeIndex == bad.index)
    if "node_caps" not in c.fixes:               # before v8 samples don't record their node
        bad_open = sum(1 for s in c.samples.values() if s.status == C.SAMPLE_AWAITING
                       and c.sessions[s.sessionId].nodeIndex == bad.index)
    return {"bad_open": bad_open, "samples_skipped": c.samplesSkipped, "busy": w.metrics["settle_busy"],
            "size": size}


def reserve_valve(fixes):
    """The fee reserve runs dry while users still have money in sessions."""
    w, mid, _ = mini_world(fixes, nodes=3, seed="valve")
    c = w.contract
    users = [w.user(f"rv-{i}", sig_kind="fast") for i in range(6)]
    for k, u in enumerate(users):
        u.open_session(mid, 300_000, 3000, duration=200 if k % 2 else 50_000)
        for q in range(3):
            u.chat(f"q{q}")
    for u in users[::2]:
        u.close()                                # half close (grace period), half just expire
    w.advance(C.SESSION_GRACE_TICKS + 250)
    held_before = c.heldEscrow
    c.feeReserve = 0                             # dormant: no user procedure can run any more
    rep = w.end_epoch()
    valve = rep.get("valve") or {"sessions": 0, "requests": 0, "refunded": 0}
    inv = w.invariants()
    return {"held_before": held_before, "held_after": c.heldEscrow, "valve": valve,
            "conserved": inv["QU conserved (minted = balances + burned)"] and inv["contract holds exactly what it owes"]}


def keeper_spam(fixes, calls=1000):
    """Junk keeper calls: free before v8, each one burns the keeper fee in v8."""
    w, mid, _ = mini_world(fixes, nodes=2, seed="spam")
    c = w.contract
    spammer = h("spammer")
    w.fund(spammer, 10 ** 9)
    before = w.ledger.balance(spammer)
    reserve0 = 0
    c.feeReserve = reserve0
    for k in range(calls):
        c.invoke("ExpireSample", spammer, reward=c.keeper_fee(), sampleId=10 ** 9 + k)
    return {"calls": calls, "cost": before - w.ledger.balance(spammer), "reserve_gain": c.feeReserve - reserve0}
