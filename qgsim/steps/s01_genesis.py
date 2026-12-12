# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
from qgsim.world import World
from qgsim import contract as C

TITLE = "Genesis: network, computors, contract"
SUMMARY = "676 computors (10% faulty), shareholders, an empty QGraft contract and its starting rules."


def run(ctx):
    cfg = ctx.config
    w = ctx.world = World(seed=cfg.get("seed", "qgsim"), faulty_share=cfg.get("faulty", 0.1),
                          sig_kind="ed25519", fixes=cfg.get("fixes", ()))
    c = w.contract
    ctx.check("676 computors, quorum 451", len(w.computors.ids) == C.COMPUTORS and C.QUORUM == 451)
    ctx.check("faulty computors stay under the 225 that could block a quorum",
              len(w.computors.faulty) < C.COMPUTORS - C.QUORUM, f"{len(w.computors.faulty)} faulty")
    ctx.check("676 contract shares spread over shareholders", sum(w.shareholder_ids.values()) == 676)
    ctx.check("fee split leaves room for the largest creator royalty",
              c.nodeBps + c.verifierBps + c.royaltyBps + C.MAX_CREATOR_BPS <= 10000,
              f"node {c.nodeBps/100:.0f}%, verifiers {c.verifierBps/100:.0f}%, royalty {c.royaltyBps/100:.0f}%")
    ctx.note("IPO proceeds are burned on Qubic, so the contract starts with nothing to spend.")
    ctx.check("contract starts with 0 QU", w.ledger.balance(c.ADDRESS) == 0)
    from qgsim.contract import version_of
    labels = {"v7": "QGraft.h v7 (current: v6 + table-exhaustion fixes)",
              "v6": "QGraft.h v6 (fixes, optional oracles, sampled shard checks)",
              "v5": "QGraft.h v5 (fixes + optional oracles)", "v4": "QGraft.h v4 (fixes, oracles required)",
              "v3": "QGraft.h v3 (before the fixes)"}
    v = version_of(c.fixes)
    ctx.note("contract: " + labels.get(v, f"custom fixes {', '.join(sorted(c.fixes))}"))
    ctx.invariants()
