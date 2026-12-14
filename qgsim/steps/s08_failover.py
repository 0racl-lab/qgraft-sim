# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
from qgsim import contract as C

TITLE = "Failover, grace periods and leaving the network"
SUMMARY = ("Nodes drop out mid-session. Users fail over to another node; a node that comes back inside the "
           "grace period still gets paid; nodes exit and recover their bonds.")


def run(ctx):
    w = ctx.world
    c = w.contract
    mb = ctx.shared["m_big"]

    # --- node drops mid-session, comes back inside the grace period
    hana = w.user("hana")
    hana.open_session(mb, 150_000, 3000)
    first = hana.node()
    for i in range(3):
        hana.chat(f"question {i}")
    ctx.check("3 replies signed, not yet settled (node settles every 4)",
              len(hana.leaves) == 3 and c.sessions[hana.session].receiptsSettled == 0)
    first.b["online"] = False
    ctx.check("node goes quiet: the next message gets no reply", hana.chat("are you there?") is None)
    old = hana.session
    hana.close()
    ctx.check("user closes: 120-tick grace period starts", c.sessions[old].status == C.SESSION_CLOSING
              and c.sessions[old].finalizeTick == c.tick + C.SESSION_GRACE_TICKS)

    # can the contract hand the dead node straight back?
    # test the moment the dead node has a free slot: it is still ACTIVE, so it is eligible again
    dead = c.nodes[first.index]
    saved = dead.openSessions
    dead.openSessions = min(saved, dead.maxSessions - 1)
    picks = [c._pick_node(mb, 3000, salt=s, needCapacity=True) for s in range(200)]
    dead.openSessions = saved
    back = picks.count(first.index)
    attempts = 0
    while True:
        attempts += 1
        out = hana.open_session(mb, 150_000, 3000, exclude=first.index)
        if out["nodeIndex"] != first.index:
            break
        hana.close()                                  # landed on the dead node again
    ctx.check("user is back on a working node", hana.node().b["online"], f"{attempts} OpenSession attempt(s)")
    if "open_exclude" in c.fixes:
        ctx.check("with the fix, OpenSession skips the node the user just left", attempts == 1)
    elif back:
        ctx.finding("F5", "OpenSession can hand a user straight back to the node it just failed over from",
                    f"The contract can't know a node is offline, so it stays eligible whenever it has a free slot: in 200 trial picks the "
                    f"dead node came back {back} times (~1 in {len(set(picks))}). Each bad pick costs the user "
                    "a transaction and locks that session's budget for the 120-tick grace period.",
                    "Add an optional excludeNode input to OpenSession (implemented here as fix 'open_exclude'); "
                    "longer term, let nodes publish a heartbeat that PickNode can respect.")
    for i in range(2):
        ctx.check("conversation continues on the new node", hana.chat(f"continuing {i}") is not None) if i == 0 else hana.chat("x")

    first.b["online"] = True
    w.advance(30)
    out = first.settle(old)
    ctx.check("first node returns inside the grace period and settles the 3 signed replies",
              out and out["returnCode"] == C.OK and c.sessions[old].receiptsSettled == 3, f"paid {out and out['paid']} QU")
    early = c.invoke("FinalizeSession", hana.id, reward=c.keeper_fee(), sessionId=old)
    ctx.check("can't finalize before the grace period ends", early["returnCode"] == C.ERR_WRONG_STATE)
    w.advance(C.SESSION_GRACE_TICKS)
    bal = w.ledger.balance(hana.id)
    done = w.run_duties()                              # a keeper (anyone) finalizes once the grace period is over
    s = c.sessions[old]
    back = w.ledger.balance(hana.id) - bal
    ctx.check("finalized by a keeper: unused budget refunded to the user",
              s.status == C.SESSION_CLOSED and back == s.budget - s.paid, f"{back:,} QU back")

    # --- an honest node leaves
    leaver = next(n for n in w.nodes if n.label == "guardian-big-n6")
    for sid, s in list(c.sessions.items()):
        if s.nodeIndex == leaver.index and s.status == C.SESSION_OPEN:
            leaver.settle(sid)
            c.invoke("CloseSession", leaver.id, sessionId=sid)      # host closes: no grace needed
            c.invoke("FinalizeSession", leaver.id, reward=c.keeper_fee(), sessionId=sid)
    ctx.check("leaver has no open sessions", c.nodes[leaver.index].openSessions == 0)
    out = c.invoke("ExitNode", leaver.id)
    ctx.check("exit starts: no new work, bond held while old answers can still be checked",
              out["returnCode"] == C.OK and c.nodes[leaver.index].status == C.NODE_EXITING)
    too_soon = c.invoke("ExitNode", leaver.id)
    ctx.check("bond not released early", too_soon["returnCode"] == C.ERR_WRONG_STATE)
    w.advance(C.ANSWER_DEADLINE_TICKS + C.CHECK_WINDOW_TICKS)
    op_key = w.operators[leaver.operator]
    bal, op_bal = w.ledger.balance(leaver.id), w.ledger.balance(op_key)
    out = c.invoke("ExitNode", leaver.id)
    to_node = w.ledger.balance(leaver.id) - bal
    to_op = w.ledger.balance(op_key) - op_bal
    ctx.check("after the check window the whole bond comes back", out["returnCode"] == C.OK and out["released"] > 0
              and to_node + to_op == out["released"], f"{out.get('released', 0):,} QU")
    if "bond_to_operator" in c.fixes:
        ctx.check("with the fix, the bond goes back to the operator that paid it", to_op == out["released"])
    elif to_node == out["released"]:
        ctx.finding("F10", "ExitNode pays the bond to the node's key, not to the operator who paid it",
                    f"The operator paid this node's {out['released']:,} QU bond, but ExitNode sent it to the node key. "
                    "That key signs settlements and reveals, so it lives on the machine (a hot key). Anyone who "
                    "steals it can call ExitNode, wait out the check window and walk off with the bond.",
                    "Return the bond to the operator's key, and let only the operator start or finish an exit; "
                    "implemented here as fix 'bond_to_operator'.")

    # --- a suspended node tries to leave
    sus = ctx.shared["slashed_node"]
    for sid, s in list(c.sessions.items()):          # it stops serving: settle and close its open sessions
        if s.nodeIndex == sus.index and s.status == C.SESSION_OPEN:
            sus.settle(sid)
            c.invoke("CloseSession", sus.id, sessionId=sid)
            c.invoke("FinalizeSession", sus.id, reward=c.keeper_fee(), sessionId=sid)
    w.run_duties()                                    # keepers finalize its users' closed sessions
    n = c.nodes[sus.index]
    if "suspend_half" in c.fixes and n.status == C.NODE_ACTIVE:
        ctx.note("with fix 'suspend_half' the step-7 cheater kept more than half its bond, so it's still active; "
                 "slashing it once more to show a suspended exit")
        sl = c._slash(sus.index, n.bond - c.minBond // 2 + 1)
        c._burn(sl)
        c.totalBurned += sl
        n = c.nodes[sus.index]
    ctx.check("the cheater from step 7 is suspended with part of its bond left",
              n.status == C.NODE_SUSPENDED and n.bond > 0, f"{n.bond:,} QU left")
    out = c.invoke("ExitNode", sus.id)
    if "exit_suspended" in c.fixes:
        w.advance(C.ANSWER_DEADLINE_TICKS + C.CHECK_WINDOW_TICKS)
        out2 = c.invoke("ExitNode", sus.id)
        ctx.check("with the fix, a suspended node can exit and take what's left", out2["returnCode"] == C.OK
                  and out2["released"] > 0)
    else:
        ctx.check("QGraft.h: a suspended node can't start exiting", out["returnCode"] == C.ERR_WRONG_STATE)
        ctx.finding("F6", "A suspended node's remaining bond is locked forever",
                    f"ExitNode only starts from ACTIVE. A node suspended after a penalty can top up and rejoin, "
                    f"but it can never leave: here {n.bond:,} QU is stuck. Operators who make one mistake "
                    "and decide to stop lose the rest of their bond.",
                    "Let ExitNode also start from SUSPENDED (same check window before release); implemented "
                    "here as fix 'exit_suspended'.")
    ctx.invariants()
