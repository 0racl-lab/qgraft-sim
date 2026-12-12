# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
from qgsim import contract as C

TITLE = "Checks and disputes: cheaters, lying peers, silent peers, faulty computors"
SUMMARY = ("On the ternary model, where every honest machine gets the same answer, checks re-run for real. "
           "Planted cheaters are caught; computors settle disputes by quorum.")


def _force_session(w, user, node, mid):
    """Make `node` the only one at or below the user's price, then open the session there."""
    c = w.contract
    old = c.nodes[node.index].ask[mid]
    c.invoke("SetHosting", node.id, modelId=mid, askPerKiloToken=900)
    out = user.open_session(mid, 50_000, 900)
    c.invoke("SetHosting", node.id, modelId=mid, askPerKiloToken=old)
    assert out.get("nodeIndex") == node.index, out
    return out


def _batch(user, tag, n=4):
    for i in range(n):
        user.chat(f"{(17 * i + 11) % 90 + 10:02d}{'+-'[i % 2]}{(7 * i + 3) % 90 + 10:02d}=", max_tokens=3)


def _checks_for(c, sid):
    ids = {s.checkId for s in c.samples.values() if s.sessionId == sid and s.checkId != C.NONE}
    return [c.checks[i] for i in sorted(ids)]


def _hosts(w, mid):
    return [n for n in w.nodes if w.contract.nodes[n.index].ask.get(mid, 0) > 0
            and w.contract.nodes[n.index].status == C.NODE_ACTIVE]


def run(ctx):
    w = ctx.world
    c = w.contract
    mt = ctx.shared["m_tern"]
    hosts = _hosts(w, mt)
    by_label = {n.label: n for n in hosts}

    # --- a) a node that returns cheap wrong answers
    cheat = by_label["op-cedar-n1"]
    cheat.b["wrong_rate"] = 1.0
    carol = w.user("carol")
    _force_session(w, carol, cheat, mt)
    _batch(carol, "a")
    ctx.check("user signs: it can't tell a wrong sum from a right one without running the model",
              carol.rejected == 0 and len(carol.leaves) == 4)
    bond0, carol0 = c.nodes[cheat.index].bond, w.ledger.balance(carol.id)
    peer_bal0 = {n.index: w.ledger.balance(n.id) for n in w.nodes}
    done = w.run_duties()
    chks = _checks_for(c, carol.session)
    ctx.check("sampled receipt revealed and re-run by a peer from another operator",
              chks and all(c.nodes[ch.checkerIndex].operatorIndex != c.nodes[cheat.index].operatorIndex for ch in chks))
    ctx.check("peer disagreed -> computors re-ran it -> server slashed",
              chks and all(ch.status == C.CHECK_SLASHED for ch in chks), dict(done))
    lost = bond0 - c.nodes[cheat.index].bond
    ctx.check("cheater loses at least minFee x 50 per caught answer", lost >= len(chks) * c.minFee * c.slashMultiple,
              f"{lost:,} QU for {len(chks)} caught answer(s) that earned it a few QU")
    ctx.check("user refunded what it paid for the caught answer", w.ledger.balance(carol.id) > carol0)
    peer = w.node_by_index[chks[0].checkerIndex]
    gained = w.ledger.balance(peer.id) - peer_bal0[peer.index]
    ctx.check("the peer that caught it earned half of what was left after the refund",
              gained >= (lost - chks[0].charged) // 2, f"{gained:,} QU")
    ctx.note("the refund covers the caught receipt only; the other receipts in that batch stay paid")
    cheat.b["wrong_rate"] = 0.0
    carol.close()
    ctx.shared["slashed_node"] = cheat

    # --- b) a peer that lies about an honest answer
    honest = by_label["op-birch-n1"]
    liars = [n for n in hosts if n is not honest]
    for n in liars:
        n.b["peer"] = "lie"
    dave = w.user("dave")
    _force_session(w, dave, honest, mt)
    _batch(dave, "b")
    bonds = {n.index: c.nodes[n.index].bond for n in liars}
    done = w.run_duties()
    chks = _checks_for(c, dave.session)
    ctx.check("lying peer disputed -> computors sided with the honest server",
              chks and all(ch.status == C.CHECK_VERIFIED for ch in chks), dict(done))
    liar = w.node_by_index[chks[0].checkerIndex]
    liar_loss = bonds[liar.index] - c.nodes[liar.index].bond
    ctx.check("lying peer slashed", liar_loss > 0, f"{liar_loss:,} QU")
    server_slash = c.minFee * c.slashMultiple
    if "peer_slash_floor" in c.fixes:
        ctx.check("with the fix, a lying peer loses at least minFee x 50", liar_loss >= server_slash)
    elif liar_loss < server_slash:
        ctx.finding("F3", "A lying peer's penalty has no floor; a wrong server's does",
                    f"A peer that falsely disputed an honest {chks[0].charged}-QU answer lost {liar_loss:,} QU "
                    f"(charged x {c.slashMultiple}), while a server caught cheating loses at least {server_slash:,}. "
                    "Each false dispute forces a full computor vote (451+ transactions), so lying about cheap "
                    "answers is a cheap way to load the computors.",
                    "Give the peer slash the same floor as the server slash: max(charged x slashMultiple, "
                    "minFee x slashMultiple).")
    for n in liars:
        n.b["peer"] = "honest"
    dave.close()

    # --- c) a peer that never answers
    for n in liars:
        n.b["peer"] = "silent"
    erin = w.user("erin")
    _force_session(w, erin, honest, mt)
    _batch(erin, "c")
    pool0 = c.verifierPool
    w.run_duties()
    chks = _checks_for(c, erin.session)
    ctx.check("check waits for the silent peer", chks and all(ch.status == C.CHECK_PEER for ch in chks))
    first_peer = chks[0].checkerIndex
    bond0 = c.nodes[first_peer].bond
    w.advance(61)
    done = w.run_duties()
    if "second_peer" in c.fixes:
        ctx.check("v4: after the 60-tick window a second peer is tried, never the server's operator",
                  done.get("peer_reassigned", 0) >= 1 and all(ch.checkerIndex != first_peer for ch in chks)
                  and all(c.nodes[ch.checkerIndex].operatorIndex != c.nodes[ch.serverIndex].operatorIndex for ch in chks),
                  dict(done))
        ctx.check("v4: the silent peer pays minFee", bond0 - c.nodes[first_peer].bond >= c.minFee)
        w.advance(61)
        done = w.run_duties()
    ctx.check("once peers have gone quiet, computors take over and verify",
              all(ch.status == C.CHECK_VERIFIED for ch in chks), dict(done))
    if "second_peer" not in c.fixes:
        ctx.note("v3: silent peers aren't penalised (a TODO); their reward goes back to the verifier pool")
    for n in liars:
        n.b["peer"] = "honest"
    erin.close()

    # --- d) an honest server that won't share the prompt can't prove its answer
    shy = by_label["op-delta-n1"]
    shy.b["withhold_prompt"] = True
    fay = w.user("fay")
    _force_session(w, fay, shy, mt)
    _batch(fay, "d")
    w.run_duties()
    chks = _checks_for(c, fay.session)
    ctx.check("withheld prompt counts against the server", chks and all(ch.status == C.CHECK_SLASHED for ch in chks))
    shy.b["withhold_prompt"] = False
    fay.close()

    # --- e) faulty computors
    ctx.check("68 faulty computors (random votes) never changed an outcome",
              not any(getattr(ch, "_undecided", False) for ch in c.checks.values()))

    # --- f) four computors racing junk votes into every candidate slot
    w.computors.racers = [i for i in range(C.COMPUTORS) if i not in w.computors.faulty][:4]
    cheat2 = by_label["op-amber-n1"]
    cheat2.b["wrong_rate"] = 1.0
    gus = w.user("gus")
    _force_session(w, gus, cheat2, mt)
    _batch(gus, "f")
    for n in hosts:                                  # send it straight to computors via a dispute
        n.b["peer"] = "honest"
    done = w.run_duties()
    chks = _checks_for(c, gus.session)
    stuck = [ch for ch in chks if getattr(ch, "_undecided", False)]
    if "vote_evict" in c.fixes:
        ctx.check("with the vote fix, racing junk votes are pushed out and the cheater is still slashed",
                  chks and not stuck and all(ch.status == C.CHECK_SLASHED for ch in chks), dict(done))
    else:
        ctx.check("4 racing computors can stall a dispute (QGraft.h keeps only 4 candidate values)",
                  len(stuck) > 0, f"{len(stuck)} check(s) can no longer be decided")
        ctx.finding("F4", "Four computors can block any quorum vote by filling the 4 candidate slots first",
                    "CastVote keeps at most 4 distinct candidate values. If 4 computors attest 4 different junk "
                    "values before anyone else, every honest vote is 'recorded, but can't win', so the check "
                    "never decides: the cheater keeps its bond, the user gets no refund, and the held reward is "
                    "stuck. The same applies to hidden-test commits, champion scores and evolution votes.",
                    "When all candidates are taken, replace the one with the fewest votes (oldest first). "
                    "Honest votes then always get a slot; implemented here as fix 'vote_evict'.")
    w.computors.racers = []
    cheat2.b["wrong_rate"] = 0.0
    gus.close()
    w.metrics["computor_tx"] = w.computors.tx
    ctx.note(f"computor attestation transactions so far: {w.computors.tx:,}")
    ctx.invariants()
