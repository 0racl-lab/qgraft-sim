# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
from qgsim import contract as C
from qgsim import merkle

TITLE = "Receipt sampling: random receipts revealed with Merkle proofs"
SUMMARY = ("Each settlement samples receipts at random. The node must reveal each one with a Merkle proof "
           "against the root the user signed, or lose part of its bond.")


def run(ctx):
    w = ctx.world
    c = w.contract
    users = ctx.shared["users"]
    awaiting = [s for s in c.samples.values() if s.status == C.SAMPLE_AWAITING]
    if not awaiting and "node_caps" in c.fixes:
        # v8 node software reveals at once, so every sample from step 5 is already revealed. To walk through a
        # reveal here, one node holds its samples back while its users send a few more messages.
        revealed = sum(1 for s in c.samples.values() if s.status == C.SAMPLE_REVEALED)
        ctx.note(f"v8: all {revealed} samples from the sessions above were revealed as soon as they were drawn; "
                 "one node now holds back its reveals so the proof check can be shown step by step")
        holder = users[0].node()
        holder.b["reveal_now"] = False
        for u in users:
            if u.node() is holder:
                for k in range(4):
                    u.chat(f"one more question #{k}")
                holder.settle(u.session)
        holder.b["reveal_now"] = True
        awaiting = [s for s in c.samples.values() if s.status == C.SAMPLE_AWAITING]
    ctx.check("settlements created samples (at least one per batch)", len(awaiting) > 0, f"{len(awaiting)} samples")

    # a node trying to reveal a doctored receipt
    smp = awaiting[0]
    s = c.sessions[smp.sessionId]
    node = w.node_by_index[s.nodeIndex]
    st = node.sessions[smp.sessionId]
    rc = st["receipts"][smp.receiptIndex]
    leaves = st["leaves"][:st["roots"][smp.receiptRoot]]
    bad = c.invoke("RevealReceipt", node.id, sampleId=smp.sampleId, inputHash=rc["inputHash"],
                   outputCommit=rc["outputCommit"], outputTokens=rc["tokens"] - 7,
                   proof=merkle.proof(leaves, smp.receiptIndex))
    ctx.check("doctored receipt fails the Merkle proof", bad["returnCode"] == C.ERR_BAD_PROOF)

    done = w.run_duties()
    ctx.check("every sample revealed with a valid proof", done.get("revealed", 0) == len(awaiting)
              and done.get("reveal_failed", 0) == 0, dict(done))
    outcomes = [c.checks.get(c.samples.get(smp.sampleId).checkId) for smp in awaiting]
    outcomes = [k for k in outcomes if k is not None]
    ctx.check("revealed receipts went to peer checks and passed",
              outcomes and all(k.status == C.CHECK_VERIFIED for k in outcomes),
              f"{len(outcomes)} checks, all verified" if outcomes else "no checks")
    rates = sorted({n.checkBps for n in c.nodes})
    ctx.check("check rate falls for nodes that keep passing", min(rates) < 5000,
              "check rates now: " + ", ".join(f"{r / 100:g}%" for r in rates))

    # a node that hides its receipts
    hider = users[2].node()
    hider.b["reveal"] = False
    u = users[2]
    for i in range(4):
        u.chat(f"one more question {i}")
    hid = [x for x in c.samples.values() if x.status == C.SAMPLE_AWAITING and c.sessions[x.sessionId].nodeIndex == hider.index]
    ctx.check("hider's settlement was sampled", len(hid) > 0)
    w.run_duties()
    ctx.check("sample still open inside the 120-tick window", all(x.status == C.SAMPLE_AWAITING for x in hid))
    bond0, burn0 = c.nodes[hider.index].bond, w.ledger.burned
    w.advance(121)
    done = w.run_duties()
    ctx.check("unrevealed sample expired by a keeper", done.get("expired_samples", 0) == len(hid))
    lost = bond0 - c.nodes[hider.index].bond
    ctx.check("hider loses minFee x slashMultiple per hidden receipt, burned",
              lost == len(hid) * c.minFee * c.slashMultiple and w.ledger.burned - burn0 >= lost, f"{lost:,} QU")
    if c.nodes[hider.index].status == C.NODE_SUSPENDED:
        ctx.note("the hider was bonded at the minimum, so it is now suspended (see F2)")
        c.invoke("RegisterNode", w.operators[hider.operator], 2 * lost, nodeKey=hider.id)
    hider.b["reveal"] = True
    ctx.invariants()
