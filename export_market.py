#!/usr/bin/env python3
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""
export_market.py - snapshot a simulated QGraft network as JSON for a marketplace front end.

Runs steps 1-10 (models, nodes, sessions, checks, failover, evolution, economics), then
writes what a marketplace page would read from the contract and from node agents:
models and their hosts and prices, nodes and their track records, operators, lineages,
recent checks, one real chat session with its receipts, and the money totals.

    python3 export_market.py                 # -> reports/market.json
"""
import json
import os
import statistics
import sys

from qgsim.steps import run_steps
from qgsim.contract import VERSIONS
from qgsim import contract as C

STATUS_MODEL = {1: "verifying", 2: "candidate", 3: "live", 4: "retired", 0: "free"}
STATUS_NODE = {1: "active", 2: "exiting", 3: "suspended", 4: "gone"}
STATUS_CHECK = {1: "peer re-running", 2: "computors deciding", 3: "disputed", 4: "verified", 5: "cheater slashed"}
LICENCE = {1: "MIT", 2: "Apache-2.0", 3: "other approved"}


def main(out="reports/market.json"):
    ctx = run_steps({"backend": "fake", "fixes": VERSIONS["v7"], "version": "v7", "seed": "qgsim",
                     "quick": True, "verbose": False, "evo_rounds": 5}, upto=10)
    w = ctx.world
    c = w.contract
    lab = w.ledger.label

    models = []
    for k, m in enumerate(c.models):
        if m.status in (0,):
            continue
        asks = [n.ask.get(k, 0) for n in c.nodes if n.status == C.NODE_ACTIVE and n.ask.get(k, 0) > 0]
        backend = w.backends.get(k)
        models.append({
            "id": k, "name": m.shortName, "status": STATUS_MODEL.get(m.status, "?"),
            "licence": LICENCE.get(m.licence, "?"), "creatorRoyaltyPct": m.creatorBps / 100,
            "shards": m.shardCount, "hosts": len(asks),
            "askMin": min(asks) if asks else None, "askMedian": int(statistics.median(asks)) if asks else None,
            "askMax": max(asks) if asks else None,
            "openSessions": sum(1 for s in c.sessions.values() if s.modelId == k and s.status == C.SESSION_OPEN),
            "verifiable": bool(backend and backend.deterministic),
            "engine": backend.name if backend else None,
            "failedAvailabilityChecks": m.failedChecks,
        })

    nodes = []
    for k, n in enumerate(c.nodes):
        agent = w.node_by_index.get(k)
        nodes.append({
            "index": k, "name": agent.label if agent else f"node-{k}",
            "operator": c.operators[n.operatorIndex].alias, "status": STATUS_NODE.get(n.status, "?"),
            "asks": {c.models[mid].shortName: a for mid, a in n.ask.items() if a > 0},
            "served": n.served, "checksPassed": n.passed, "checksFailed": n.failed,
            "checkRatePct": n.checkBps / 100, "bond": n.bond, "openSessions": n.openSessions,
            "maxSessions": n.maxSessions, "peerChecksDone": n.peerChecks, "peerEarnings": n.peerEarnings,
            "earned": w.ledger.balance(n.owner) if agent else 0,
        })

    operators = []
    for k, op in enumerate(c.operators):
        mine = [n for n in nodes if n["operator"] == op.alias]
        operators.append({"name": op.alias, "nodes": len(mine), "openSessions": op.openSessions,
                          "sessionSharePct": round(100 * op.openSessions / max(1, c.totalOpenSessions), 1),
                          "bond": op.bond})

    lineages = []
    for k, lin in enumerate(c.lineages):
        if lin.modelId == C.NONE:
            continue
        lineages.append({"id": k, "model": c.models[lin.modelId].shortName, "open": bool(lin.open),
                         "seeds": lin.seedCount, "bytes": lin.seedCount * 8,
                         "championScorePct": lin.championScore / 100,
                         "authors": sorted({lab(a) for a in lin.seedAuthor}),
                         "royaltyPool": lin.royaltyPool, "requestsServed": lin.requestsServed})

    checks = []
    for chk in sorted(c.checks.values(), key=lambda x: -x.checkId)[:40]:
        checks.append({"id": chk.checkId, "model": c.models[chk.modelId].shortName,
                       "server": w.node_by_index[chk.serverIndex].label if chk.serverIndex in w.node_by_index else chk.serverIndex,
                       "peer": (w.node_by_index[chk.checkerIndex].label
                                if chk.checkerIndex in w.node_by_index else None),
                       "status": STATUS_CHECK.get(chk.status, "?"), "charged": chk.charged,
                       "kind": "session receipt" if chk.sessionId else "single request"})

    # one real chat session from step 5, with its receipts
    u = ctx.shared["users"][0]
    s = c.sessions.get(u.session)
    node = w.node_by_index[s.nodeIndex]
    chat = {"user": u.label, "model": c.models[s.modelId].shortName, "node": node.label,
            "operator": c.operators[c.nodes[s.nodeIndex].operatorIndex].alias,
            "askPerKiloToken": s.ask, "budget": s.budget, "paid": s.paid,
            "receiptsSigned": len(u.leaves), "receiptsSettled": s.receiptsSettled,
            "tokens": u.tokens, "status": {1: "open", 2: "closing", 3: "closed"}[s.status],
            "messages": [{"prompt": p, "reply": r} for p, r in u.history[:6]],
            "receiptRoot": s.receiptRoot.hex()[:16]}

    tx = c.tx_count
    economics = {
        "burnedTotal": w.ledger.burned, "slashedTotal": c.totalSlashed, "oracleFeesDestroyed": w.oracles.fees_destroyed,
        "verifierPool": c.verifierPool, "dividendPool": c.dividendPool, "escrowHeld": c.heldEscrow,
        "bondsHeld": c.heldBonds, "epoch": c.epoch, "tick": c.tick,
        "split": {"nodePct": c.nodeBps / 100, "verifiersPct": c.verifierBps / 100, "royaltyPct": c.royaltyBps / 100,
                  "shareholdersOfRestPct": c.shareholderBps / 100},
        "sessionsOpened": tx.get("OpenSession", 0), "settlements": tx.get("SettleBatch", 0),
        "checksTotal": c.nextCheckId - 1, "computorAttestations": w.computors.tx,
        "operatorCapPct": c.maxOperatorShareBps / 100,
    }
    snap = {"contract": "QGraft.h v7 (simulated)", "models": models, "nodes": nodes, "operators": operators,
            "lineages": lineages, "evolution": ctx.shared.get("evolution", []), "royalties": ctx.shared.get("royalties"), "recentChecks": checks, "chat": chat, "economics": economics}
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as f:
        json.dump(snap, f, indent=1)
    print(f"wrote {out}: {len(models)} models, {len(nodes)} nodes, {len(operators)} operators, "
          f"{len(checks)} recent checks")


if __name__ == "__main__":
    main(*sys.argv[1:])
