# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
from qgsim import contract as C
from qgsim.crypto import h

TITLE = "Single requests: escrow, answer, fee split, HttpRead, expiry"
SUMMARY = "One-off questions: the exact money split, a request that needs outside data, and a node that never answers."


def run(ctx):
    w = ctx.world
    c = w.contract
    mt, mb = ctx.shared["m_tern"], ctx.shared["m_big"]
    alice = w.user("alice")

    # --- a plain request on the ternary model
    prompt = "23+45="
    before_burn, before_alice = w.ledger.burned, w.ledger.balance(alice.id)
    out = c.invoke("RequestInference", alice.id, 5000, promptHash=h("prompt", prompt), modelId=mt,
                   maxTokens=3, maxPricePerKiloToken=2000)
    ctx.check("request accepted and assigned", out["returnCode"] == C.OK)
    r = c.requests[out["requestId"]]
    node = w.node_by_index[r.nodeIndex]
    node_before = w.ledger.balance(node.id)
    creator_before = w.ledger.balance(c.models[mt].creator)
    text, sub = node.serve_request(r.requestId, prompt)
    ctx.check("node answered", sub["returnCode"] == C.OK, f"{prompt} -> {text}")
    charge = sub["charged"]
    ctx.check("charge = max(minFee, ask x tokens / 1000)", charge == max(c.minFee, -(-r.ask * 3 // 1000)),
              f"{charge} QU")
    ctx.check("unused escrow refunded to the user", before_alice - w.ledger.balance(alice.id) == charge)
    split = sub["split"]
    ctx.check("node paid 60%", w.ledger.balance(node.id) - node_before == split["toNode"] == charge * 60 // 100)
    ctx.check("creator paid its 5% royalty", w.ledger.balance(c.models[mt].creator) - creator_before == charge * 5 // 100)
    ctx.check("verifier 10% held for the check or pooled", split["verifierShare"] == charge * 10 // 100)
    ctx.check("rest burned (no lineage, so no miner royalty)",
              w.ledger.burned - before_burn == split["toBurn"] == charge - split["toNode"] - split["verifierShare"] - split["toCreator"])
    ctx.note(f"split of {charge} QU: node {split['toNode']}, verifiers {split['verifierShare']}, "
             f"creator {split['toCreator']}, burned {split['toBurn']}")
    ctx.check("new node's answer was sampled for a check (50% rate)", "sampled" in sub, f"sampled={sub['sampled']}")
    done = w.run_duties()
    if sub["sampled"]:
        ctx.check("peer from another operator re-ran it and agreed", done.get("peer_agreed", 0) >= 1, dict(done))

    # --- more requests so some get checked
    agreed = 0
    for i in range(12):
        p = f"{10 + i:02d}+{30 + i:02d}="
        o = c.invoke("RequestInference", alice.id, 5000, promptHash=h("prompt", p), modelId=mt, maxTokens=3,
                     maxPricePerKiloToken=2000)
        w.node_by_index[c.requests[o["requestId"]].nodeIndex].serve_request(o["requestId"], p)
        agreed += w.run_duties().get("peer_agreed", 0)
    ctx.check("every sampled honest answer verified by a peer", agreed > 0 and all(
        ch.status == C.CHECK_VERIFIED for ch in c.checks.values()), f"{agreed} peer checks")

    # --- a request that needs outside data (HttpRead snapshot pinned before inference)
    w.oracles.endpoints["frankfurter:EUR-GBP"] = ("0.8412", 1765411200)
    if not c.httpReadEnabled:
        bal = w.ledger.balance(alice.id)
        o = c.invoke("RequestInference", alice.id, 400_000 + w.oracles.http_fee, promptHash=h("prompt", "convert 10 EUR"),
                     modelId=mb, maxTokens=200, maxPricePerKiloToken=2000, useOracle=True,
                     oracleQuery="frankfurter:EUR-GBP")
        ctx.check("v5: HttpRead is off until voted on, so an oracle request is refused and refunded in full",
                  o["returnCode"] == C.ERR_ORACLE_REFUSED and w.ledger.balance(alice.id) == bal)
        p = "convert 10 EUR at 0.8412 GBP/EUR (ECB, 2025-12-09)"
        o = c.invoke("RequestInference", alice.id, 5000, promptHash=h("prompt", p), modelId=mb, maxTokens=200,
                     maxPricePerKiloToken=2000)
        r = c.requests[o["requestId"]]
        text, sub = w.node_by_index[r.nodeIndex].serve_request(r.requestId, p)
        ctx.check("without the oracle, the user puts the data in the prompt; it's hashed and checkable like any input",
                  sub["returnCode"] == C.OK)
        c.SetShareholderProposal(C.VAR_HTTPREAD, 1)
        w.end_epoch()
        ctx.check("shareholders switch HttpRead on once the oracle is live", c.httpReadEnabled)
    burn0 = w.ledger.burned
    o = c.invoke("RequestInference", alice.id, 400_000 + w.oracles.http_fee, promptHash=h("prompt", "convert 10 EUR"),
                 modelId=mb, maxTokens=200, maxPricePerKiloToken=2000, useOracle=True,
                 oracleQuery="frankfurter:EUR-GBP")
    r = c.requests[o["requestId"]]
    ctx.check("request waits for the oracle", r.status == C.REQ_AWAITING_DATA)
    w.advance(3)
    ctx.check("oracle reply pinned into the input, then assigned", r.status == C.REQ_ASSIGNED and r.oracleReplyHash != b"\0" * 32)
    text, sub = w.node_by_index[r.nodeIndex].serve_request(r.requestId, "convert 10 EUR")
    ctx.check("answered and paid", sub["returnCode"] == C.OK, f"{sub['charged']} QU for {r.outputTokens} tokens")
    ctx.check("HttpRead fee destroyed, not part of the split", w.ledger.burned - burn0 >= w.oracles.http_fee)
    w.run_duties()

    # --- a node that never answers
    o = c.invoke("RequestInference", alice.id, 5000, promptHash=h("prompt", "11+11="), modelId=mt, maxTokens=3,
                 maxPricePerKiloToken=2000)
    r = c.requests[o["requestId"]]
    lazy = w.node_by_index[r.nodeIndex]
    lazy.b["online"] = False
    bal, bond, esc = w.ledger.balance(alice.id), c.nodes[r.nodeIndex].bond, r.escrow
    early = c.invoke("ExpireRequest", alice.id, reward=c.keeper_fee(), requestId=r.requestId)
    ctx.check("can't expire before the 30-tick deadline", early["returnCode"] == C.ERR_WRONG_STATE)
    w.advance(31)
    late = c.invoke("ExpireRequest", alice.id, reward=c.keeper_fee(), requestId=r.requestId)
    fees = 2 * c.keeper_fee()                     # v8: both expiry calls burned the keeper fee
    ctx.check("expired: user refunded the whole escrow", late["returnCode"] == C.OK
              and w.ledger.balance(alice.id) - bal == esc - fees,
              f"{esc} QU back" + (f", less {fees} QU in keeper fees" if fees else ""))
    ctx.check("silent node loses minFee from its bond", bond - c.nodes[r.nodeIndex].bond == c.minFee)
    if "suspend_half" in c.fixes:
        ctx.check("with the fix, a small penalty doesn't suspend the node", c.nodes[r.nodeIndex].status == C.NODE_ACTIVE)
    elif c.nodes[r.nodeIndex].status == C.NODE_SUSPENDED:
        ctx.finding("F2", "A node bonded at exactly the minimum is suspended by its first penalty",
                    f"One missed answer cost {c.minFee:,} QU ({c.minFee / bond:.4%} of the bond) and dropped the bond "
                    "below minBond, so the node was suspended and gets no new sessions until it tops up. "
                    "Every node registered at the minimum is one small penalty away from suspension.",
                    "Suspend below a lower threshold (e.g. half of minBond), or tell operators to bond "
                    "with headroom. The pilot guide should say this either way.")
        oid = w.operators[lazy.operator]
        top = c.invoke("RegisterNode", oid, 10 * c.minFee, nodeKey=lazy.id)
        ctx.check("operator tops up the bond; node active again",
                  top["returnCode"] == C.OK and c.nodes[r.nodeIndex].status == C.NODE_ACTIVE)
    lazy.b["online"] = True
    ctx.invariants()
