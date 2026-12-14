# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
from collections import Counter

from qgsim import contract as C
from qgsim.crypto import h

TITLE = "Sessions and routing: random nodes, operator cap, signed receipts, batch settlement"
SUMMARY = ("24 users open chat sessions. The contract picks nodes at random within each operator's 25% cap; "
           "chat goes user-to-node off-chain; nodes settle signed receipt states in batches.")

PROMPTS = ["Explain Qubic ticks", "What is a ternary weight?", "Summarise this oracle reply",
           "Write a haiku about quorum", "How do sessions settle?", "What does a peer check do?"]


def run(ctx):
    w = ctx.world
    c = w.contract
    mb = ctx.shared["m_big"]
    tx0 = sum(c.tx_count.values())

    users = [w.user(f"user-{i:02d}") for i in range(24)]
    capped = 0
    for u in users:
        out = u.open_session(mb, 200_000, 3000)
        ctx.check(f"{u.label} got a session", out["returnCode"] == C.OK) if u is users[0] else None
        capped += out.get("capRelaxed", False)
    by_op = Counter(c.operators[c.nodes[c.sessions[u.session].nodeIndex].operatorIndex].alias for u in users)
    big_share = by_op["guardian-big"] / len(users)
    ctx.check("all 24 sessions opened", all(u.session for u in users))
    ctx.check("big operator (half the nodes) held to about 25% of sessions", big_share <= 0.25 + 1 / len(users),
              f"guardian-big {by_op['guardian-big']}/24 = {big_share:.0%}; without the cap ~50%")
    ctx.note("sessions per operator: " + ", ".join(f"{k} {v}" for k, v in sorted(by_op.items())))
    ctx.check("no node over its capacity", all(n.openSessions <= n.maxSessions for n in c.nodes))
    ctx.check("opening fee split like any fee; budget held in escrow",
              c.heldEscrow >= 24 * (200_000 - c.minFee))

    # --- chat: 6 messages each, off-chain; nodes settle every 4 receipts
    tx_chat0 = sum(c.tx_count.values())
    tx_before = dict(c.tx_count)
    settle0 = c.tx_count.get("SettleBatch", 0)
    replies = 0
    for i, prompt in enumerate(PROMPTS):
        for u in users:
            if u.chat(f"{prompt} #{i}") is not None:
                replies += 1
    for u in users:                                    # nodes settle what's left
        u.node().settle(u.session)
    tx_chat = sum(c.tx_count.values()) - tx_chat0
    ctx.check("every reply verified and signed by its user", replies == 24 * 6 and all(u.rejected == 0 for u in users),
              f"{replies} replies")
    node_work = ("SettleBatch", "RevealReceipt", "PeerCheck")   # v8 nodes reveal and peer-check at once
    others = {k: v - tx_before.get(k, 0) for k, v in c.tx_count.items()
              if v - tx_before.get(k, 0) and k not in node_work}
    settles = c.tx_count.get("SettleBatch", 0) - settle0
    ctx.check("chat itself never touches the chain; only settlements (and the checks they trigger) do",
              not others, f"{replies} replies -> {settles} settlement transactions"
              + (f", plus {tx_chat - settles} reveals and peer checks" if tx_chat > settles else ""))
    tx_chat = settles
    per_k = tx_chat / replies * 1000
    ctx.shared["tx_per_1000_replies_step5"] = per_k
    ctx.note(f"on-chain transactions per 1,000 replies (settlements only): {per_k:.0f}")
    paid = sum(c.sessions[u.session].paid for u in users)
    toks = sum(c.sessions[u.session].tokensSettled for u in users)
    ctx.check("nodes paid exactly ask x settled tokens", all(
        c.sessions[u.session].paid == min(-(-c.sessions[u.session].ask * c.sessions[u.session].tokensSettled // 1000),
                                          c.sessions[u.session].budget) for u in users),
              f"{toks:,} tokens settled for {paid:,} QU")

    # --- forged or replayed receipt states are refused
    u = users[0]
    node = u.node()
    st = node.sessions[u.session]
    count, tokens, root = st["state"]
    forged = c.invoke("SettleBatch", node.id, sessionId=u.session, receiptCount=count + 1,
                      cumulativeTokens=tokens + 5000, receiptRoot=root, userSignature=st["sig"])
    ctx.check("node can't settle more tokens than the user signed", forged["returnCode"] == C.ERR_BAD_SIGNATURE)
    other = users[1].node()
    stolen = c.invoke("SettleBatch", other.id, sessionId=u.session, receiptCount=count + 1,
                      cumulativeTokens=tokens, receiptRoot=root, userSignature=st["sig"])
    ctx.check("another node can't settle someone else's session", stolen["returnCode"] == C.ERR_NOT_ALLOWED)
    replay = c.invoke("SettleBatch", node.id, sessionId=u.session, receiptCount=count,
                      cumulativeTokens=tokens, receiptRoot=root, userSignature=st["sig"])
    ctx.check("the same state can't be settled twice", replay["returnCode"] == C.ERR_BAD_INPUT)

    # --- a node that over-counts tokens gets no signatures, so it can't bill
    inflator = next(n for n in w.nodes if n.label == "op-elm-n1")
    inflator.b["inflate"] = 5
    c.invoke("SetHosting", inflator.id, modelId=mb, askPerKiloToken=1500)
    victim = w.user("victim")
    out = victim.open_session(mb, 100_000, 1500)
    ctx.check("session lands on the cheapest node (the over-counter)", out.get("nodeIndex") == inflator.index)
    got = [victim.chat(p) for p in PROMPTS[:3]]
    ctx.check("user refuses to sign replies whose token count doesn't add up", got == [None] * 3 and victim.rejected == 3)
    ctx.check("so the node has nothing it can settle", inflator.settle(victim.session) is None
              and c.sessions[victim.session].paid == 0)
    victim.close()
    inflator.b["inflate"] = 0
    c.invoke("SetHosting", inflator.id, modelId=mb, askPerKiloToken=2400)
    ctx.shared["users"] = users
    ctx.shared["victim"] = victim
    ctx.invariants()
