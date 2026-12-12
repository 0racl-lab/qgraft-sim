# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
from qgsim import contract as C
from qgsim.crypto import h

TITLE = "Operators and nodes: bonds, hosting, prices, capacity"
SUMMARY = ("A Guardians-shaped network in miniature: one big operator with 6 nodes and 5 small "
           "operators. Nodes pick models and prices.")

LAYOUT = [("guardian-big", 6), ("op-amber", 2), ("op-birch", 1), ("op-cedar", 1), ("op-delta", 1), ("op-elm", 1)]


def run(ctx):
    w = ctx.world
    c = w.contract
    mt, mb = ctx.shared["m_tern"], ctx.shared["m_big"]

    stray = h("node-without-operator")
    w.fund(stray, 10 ** 10)
    out = c.invoke("RegisterNode", stray, c.minBond, nodeKey=stray)
    ctx.check("a node can't register without an operator", out["returnCode"] == C.ERR_NOT_ALLOWED)

    for label, count in LAYOUT:
        _, out = w.operator(label)
        ctx.check(f"operator {label} registered with its bond", out["returnCode"] == C.OK)
    _, again = w.operator("guardian-big")
    ctx.check("an operator can't register twice", again["returnCode"] == C.ERR_WRONG_STATE)

    _, low = w.add_node("cheap-node", "op-amber", bond=c.minBond - 1)
    ctx.check("node bond below the minimum is refused", low["returnCode"] == C.ERR_PAYMENT)

    k = 0
    for label, count in LAYOUT:
        for j in range(count):
            agent, out = w.add_node(f"{label}-n{j + 1}", label)
            ctx.check(f"node {agent.label} registered", out["returnCode"] == C.OK) if j == 0 else None
            # every node hosts the 2B stand-in; about half also host the ternary demo
            c.invoke("SetHosting", agent.id, modelId=mb, askPerKiloToken=2000 + 100 * (k % 5))
            if k % 2 == 0 or label != "guardian-big":
                c.invoke("SetHosting", agent.id, modelId=mt, askPerKiloToken=1000 + 50 * (k % 3))
            c.invoke("SetCapacity", agent.id, maxSessions=8)
            k += 1
    ctx.check(f"{len(w.nodes)} nodes active", c.activeNodes == len(w.nodes) == 12)

    n0 = w.nodes[0]
    bad = c.invoke("SetHosting", n0.id, modelId=2, askPerKiloToken=1000)
    ctx.check("can't host a model that isn't active", bad["returnCode"] == C.ERR_NO_MODEL)
    bad = c.invoke("SetHosting", n0.id, modelId=mt, askPerKiloToken=-5)
    ctx.check("negative price refused", bad["returnCode"] == C.ERR_BAD_INPUT)
    ctx.check("model host counts match", c.models[mb].hostCount == 12 and c.models[mt].hostCount == 9,
              f"2B stand-in: {c.models[mb].hostCount} hosts, ternary demo: {c.models[mt].hostCount}")
    ctx.check("bonds held = 6 operator bonds + 12 node bonds",
              c.heldBonds == 6 * c.operatorBond + 12 * c.minBond)
    ctx.note("new nodes start at a 50% check rate, falling by a quarter after each passed check (floor 5%)")
    ctx.invariants()
