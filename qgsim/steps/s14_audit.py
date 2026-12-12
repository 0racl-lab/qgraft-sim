# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
from collections import defaultdict

from qgsim import contract as C

TITLE = "Audit: every QU accounted for"
SUMMARY = "Final invariants on the shared world, where the money went, and what ran on-chain."

GROUPS = [("computor-", "computors"), ("shareholder-", "shareholders"), ("creator", "model creators"),
          ("miner", "miners"), ("model proposer", "model proposer"), ("QGraft contract", "contract (held)")]


def _group(w, who):
    name = w.ledger.label(who)
    if who in {n.id for n in w.nodes}:
        return "nodes"
    if who in set(w.operators.values()):
        return "operators"
    for prefix, g in GROUPS:
        if name.startswith(prefix):
            return g
    return "users and others"


def run(ctx):
    w = ctx.world
    c = w.contract
    inv = ctx.invariants()
    net = defaultdict(int)
    for who in set(w.ledger.balances) | set(w.ledger.minted_to):
        net[_group(w, who)] += w.ledger.balance(who) - w.ledger.minted_to.get(who, 0)
    net["burned"] = w.ledger.burned
    ctx.check("net changes sum to zero (nothing created, nothing lost)", sum(net.values()) == 0)
    flows = dict(sorted(net.items(), key=lambda kv: kv[1]))
    for k, v in flows.items():
        ctx.note(f"{k:>18}: {v:+,} QU")
    ctx.check("every open sample is resolved or still inside its window",
              all(s.status != C.SAMPLE_AWAITING or c.tick <= s.revealBy for s in c.samples.values()))
    undecided = [ch.checkId for ch in c.checks.values() if getattr(ch, "_undecided", False)]
    if "vote_evict" in c.fixes:
        ctx.check("no check left undecided", not undecided)
    else:
        ctx.check("only F4's stalled check is left undecided", len(undecided) <= 1, f"{len(undecided)} stalled")
    tx = dict(sorted(c.tx_count.items(), key=lambda kv: -kv[1]))
    ctx.current.data.update({"flows": flows, "tx": tx, "computor_tx": w.computors.tx,
                             "burned": w.ledger.burned, "slashed": c.totalSlashed,
                             "oracle_fees": w.oracles.fees_destroyed, "oracle_queries": dict(w.oracles.queries)})
    ctx.note(f"{sum(tx.values()):,} user/node/keeper transactions, {w.computors.tx:,} computor attestations")
    ctx.note(f"burned {w.ledger.burned:,} QU in total, of which {c.totalSlashed:,} from slashed bonds "
             f"and {w.oracles.fees_destroyed:,} oracle fees")
