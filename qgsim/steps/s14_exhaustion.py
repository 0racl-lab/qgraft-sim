# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""Table exhaustion: every fixed-size table in QGraft.h, attacked on purpose."""
from qgsim import contract as C
from qgsim import exhaust as X
from qgsim.contract import VERSIONS, version_of

TITLE = "Table exhaustion: filling every fixed-size table on purpose"
SUMMARY = ("Each attack runs on a small network with shrunk tables (the logic is the same at any size): "
           "overwriting live entries, evicting live votes, blocking sessions, cycling node and model slots, "
           "flooding submissions, squatting on node capacity, one node flooding the sample table, "
           "an empty fee reserve and free keeper spam.")


def run(ctx):
    fixes = tuple(ctx.config.get("fixes", ()))
    v = version_of(fixes)
    current = "ring_guard" in fixes
    old = VERSIONS["v6"] if current else fixes            # what the attack does to the earlier rules
    label_old = "v6" if current else v

    def both(fn, **kw):
        return fn(old, **kw), (fn(fixes, **kw) if current else None)

    # T1 rings overwrite live checks and samples
    a, b = both(X.ring_overwrite)
    ctx.note(f"{label_old}: {a['samples_overwritten']} unrevealed samples and {a['checks_overwritten']} open checks "
             f"overwritten; {a['stranded']:,} QU of held check rewards no longer tracked")
    if current:
        ctx.check("v7: no live sample or check is ever overwritten; when full they're skipped and counted",
                  b["samples_overwritten"] == 0 and b["checks_overwritten"] == 0,
                  f"{b['samples_skipped']} samples and {b['checks_skipped']} checks skipped")
        ctx.check("v7: the contract still holds exactly what it owes", b["stranded"] == 0 and b["conserved"])
    if a["samples_overwritten"] or a["checks_overwritten"]:
        if not current:
            ctx.finding("T1", "Check and sample rings overwrite live entries",
                        f"With rings of 64, {a['samples_overwritten']} unrevealed samples and {a['checks_overwritten']} "
                        f"open checks were overwritten. At real size (4,096 slots) a 600-node network creates about "
                        "11,000 checks and samples every 10 minutes, so the rings wrap every few minutes; most entries "
                        "have resolved by then, but those still inside the 4-minute reveal or 20-minute dispute window "
                        "are lost (the scale run's count is in this step's notes). A node escapes its "
                        "reveal, a dispute vanishes, the user's refund is lost, and held check rewards drop out of "
                        f"the accounting ({a['stranded']:,} QU here).",
                        "Never overwrite a live slot: look up to 32 ids ahead for a free one, skip (and count) the "
                        "check or sample if none, and size the rings for traffic (v7: 16,384).")
        ctx.check(f"{label_old}: the attack overwrites live entries (expected for the earlier rules)", True)

    # T2 votes evicted mid-vote
    a, b = both(X.vote_eviction)
    if current:
        ctx.check("v7: live votes are never evicted; a full vote table refuses new votes until some decide",
                  b["evicted_live"] == 0, f"{b['refused_full']} attestations refused while full")
    if a["evicted_live"]:
        ctx.note(f"{label_old}: {a['evicted_live']} undecided votes evicted"
                 + ("; computor 0 could vote a second time on a check it already voted on" if a["computor0_voted_twice"] else ""))
        if not current:
            ctx.finding("T2", "The vote table evicts undecided votes",
                        f"With {a['opened']} disputes part-way through their votes and a small vote table, "
                        f"{a['evicted_live']} live votes were evicted. Their tallies and the record of who voted are "
                        "lost, so computors can vote again and a dispute may never reach 451.",
                        "Evict only decided or stale votes; if none is free nearby, refuse with FULL (v7).")

    # T3 session head-of-line block
    a, b = both(X.session_block)
    if current:
        ctx.check("v7: one long-lived session no longer blocks new ones", b["refused"] == 0,
                  f"{b['attempts']} sessions opened")
    if a["refused"]:
        ctx.note(f"{label_old}: {a['refused']} of {a['attempts']} new sessions refused because one old session was still open")
        if not current:
            ctx.finding("T3", "One long-lived session blocks every new session when the counter wraps",
                        f"OpenSession refused {a['refused']} of {a['attempts']} sessions: the next slot belonged to "
                        "a session opened earlier for the maximum duration. At real size the 8,192-slot ring wraps "
                        "in about 10 minutes at 600 nodes, and a session may stay open for 200,000 ticks.",
                        "Skip ids whose slot is still open (v7).")

    # T4 node slot cycling
    a, b = both(X.node_cycling)
    if current:
        ctx.check("v7: exited nodes free their slots, so a newcomer can still join", b["honest_join"],
                  f"attacker filled {b['filled']} slots, cost {b['attacker_cost']:,} QU")
    if not a["honest_join"]:
        ctx.note(f"{label_old}: {a['filled']} slots filled and emptied at a cost of {a['attacker_cost']:,} QU "
                 "(bonds came back); no new node can register")
        if not current:
            ctx.finding("T4", "Node slots are never reused, so register-and-exit fills the table for free",
                        f"An operator filled all {a['filled']} slots, exited every node and got every bond back "
                        f"(net cost {a['attacker_cost']:,} QU). After that no node can ever register (real limit: 1,024).",
                        "Mark paid-out nodes GONE and reuse their slots, keys and host counts (v7).")

    # T5 model slot cycling
    a, b = both(X.model_cycling)
    if current:
        ctx.check("v7: withdrawn proposals free their slots, and cycling costs 10% of each deposit",
                  b["honest_proposal"] and b["attacker_cost"] >= b["withdrawn"] * 100_000_000,
                  f"{b['filled']} slots cycled for {b['attacker_cost']:,} QU")
    if not a["honest_proposal"]:
        ctx.note(f"{label_old}: all {a['filled']} model slots used; {a['withdrawn']} withdrawn for {a['attacker_cost']:,} QU; "
                 "no new model can be proposed")
        if not current:
            ctx.finding("T5", "Withdrawn proposals keep their model slot, so the registry can be closed for free",
                        f"Proposing {a['filled']} junk models and withdrawing them two epochs later cost "
                        f"{a['attacker_cost']:,} QU, yet every model slot stays used and no real model can be "
                        "proposed again.",
                        "Free the slot on withdrawal and burn 10% of the deposit (v7).")

    # T6 submission flood
    a, b = both(X.submission_flood)
    if current:
        ctx.check("v7: flooding the 256 submission slots with useless entries now costs QU every epoch",
                  b["filled"] > 0 and b["attacker_cost"] == b["filled"] * 1_000_000 // 4,
                  f"{b['filled']} entries cost {b['attacker_cost']:,} QU (25% of each deposit) and "
                  f"{b['computor_tx']:,} computor attestations")
    ctx.note(f"{label_old}: {a['filled']} useless submissions filled the epoch"
             + (", and a real miner was refused" if a["real_miner_refused"] else "")
             + f"; attacker cost {a['attacker_cost']:,} QU; computors spent {a['computor_tx']:,} attestations judging them")
    if a["real_miner_refused"] and a["attacker_cost"] == 0 and not current:
        ctx.finding("T6", "Honest-but-useless submissions fill all 256 slots for free",
                    f"{a['filled']} submissions with true claims and no improvement were verified and refunded in "
                    f"full, a real miner was refused, and computors spent {a['computor_tx']:,} attestations judging junk.",
                    "Burn 25% of the deposit of any verified submission that didn't beat the champion (v7). This prices "
                    "the attack, it doesn't stop it; shareholders can raise the deposit by vote if it happens.")
    if current:
        ctx.note("v7 prices this attack rather than preventing it: the slots can still be filled by someone "
                 "willing to burn the deposits")

    # T7 capacity squatting (node software, not the contract)
    a = X.capacity_squat(fixes)
    e = X.capacity_squat(fixes, evict_after=300)
    ctx.check("squatting every node session slot locks honest users out", a["honest_before"] == C.ERR_NO_HOSTS,
              f"{a['slots']} slots for {a['open_fee_burned_or_paid']:,} QU in opening fees")
    ctx.check("node software that closes idle sessions lets honest users back in",
              e["honest_after"] == C.OK)
    ctx.note("capacity squatting is handled by node software, not the contract: nodes may close any session they "
             "host at once, so the pilot kit should evict sessions idle for more than a few minutes")
    if not current and a["honest_before"] == C.ERR_NO_HOSTS:
        ctx.finding("T7", "Node session slots can be squatted cheaply",
                    f"Opening {a['slots']} sessions cost {a['open_fee_burned_or_paid']:,} QU in fees and locked every "
                    "honest user out. The contract already lets a node close any session it hosts at once.",
                    "Ship idle-session eviction in the node software (pilot kit); optionally add a small minimum "
                    "budget per session.")

    # v8: execution fees. One node flooding the sample table, a dry fee reserve, free keeper spam.
    cur8 = "node_caps" in fixes
    old8 = VERSIONS["v7"] if cur8 else fixes
    label8 = "v7" if cur8 else v

    # T8 one node fills the sample table
    a = X.sample_flood(old8)
    b = X.sample_flood(fixes) if cur8 else None
    ctx.note(f"{label8}: one node that never reveals holds {a['bad_open']} unrevealed samples in a table of "
             f"{a['size']}; {a['samples_skipped']} of everyone's samples were skipped")
    if cur8:
        ctx.check("v8: a node holds at most 4 unrevealed samples, so nobody else's samples are skipped",
                  b["bad_open"] <= C.MAX_OPEN_SAMPLES_PER_NODE and b["samples_skipped"] == 0,
                  f"{b['busy']} settlements refused (ERR_BUSY) until nodes revealed")
    elif a["bad_open"] > C.MAX_OPEN_SAMPLES_PER_NODE:
        ctx.finding("T8", "One node can fill the sample table and push out everyone else's samples",
                    f"A node that settles after every reply and never reveals held {a['bad_open']} unrevealed samples "
                    f"in a table of {a['size']}; {a['samples_skipped']} samples were skipped, so those answers were "
                    "never checked. The large v7 tables only make this slower, and they make the contract's state "
                    "expensive to digest every tick.",
                    "Cap each node at 4 unrevealed samples and 4 open checks: at the cap it can't settle or take "
                    "new work until they resolve (v8). The tables can then shrink to about a third of v7's size.")

    # T9 the execution fee reserve runs dry
    a = X.reserve_valve(old8)
    b = X.reserve_valve(fixes) if cur8 else None
    ctx.note(f"{label8}: with the fee reserve empty, {a['held_after']:,} QU of users' escrow stays held "
             f"(of {a['held_before']:,})")
    if cur8:
        ctx.check("v8: when the reserve runs dry, END_EPOCH finalizes sessions and returns the escrow",
                  b["held_after"] == 0 and b["valve"]["refunded"] == b["held_before"] and b["conserved"],
                  f"{b['valve']['sessions']} sessions finalized, {b['valve']['refunded']:,} QU refunded")
    elif a["held_after"] > 0:
        ctx.finding("T9", "If the execution fee reserve runs out, users' escrow is stranded",
                    f"Qubic stops running a contract's user procedures when its fee reserve is empty, so nobody "
                    f"can finalize a session: {a['held_after']:,} QU stayed held here. END_EPOCH still runs.",
                    "In END_EPOCH, when the reserve is low, finalize sessions past their grace period or expiry and "
                    "refund overdue requests (v8). Report the reserve in GetInfo.")

    # T10 free keeper calls
    a = X.keeper_spam(old8)
    b = X.keeper_spam(fixes) if cur8 else None
    ctx.note(f"{label8}: {a['calls']:,} junk keeper calls cost the caller {a['cost']:,} QU")
    if cur8:
        ctx.check("v8: every keeper call burns the keeper fee, which refills the contract's fee reserve",
                  b["cost"] == b["calls"] * C.DEFAULT_KEEPER_FEE and b["reserve_gain"] == b["cost"],
                  f"{b['calls']:,} junk calls cost {b['cost']:,} QU, all of it burned into the reserve")
    elif a["cost"] == 0:
        ctx.finding("T10", "Keeper calls are free, so junk calls drain the fee reserve at no cost",
                    f"{a['calls']:,} calls to ExpireSample for samples that don't exist cost the caller nothing. Qubic "
                    "has no transaction fees, and the contract pays execution time for every call.",
                    "Keeper procedures (ExpireRequest, ExpireSample, FinalizeSession, ReassignPeer) take a small "
                    "fee and burn it, which refills the contract's own reserve (v8: 100 QU, variable 19).")

    # real-size evidence from the scale run
    scale = next((r for r in ctx.results if r.number == 12), None)
    if scale and "main" in scale.data:
        big = scale.data["main"][-1]
        ctx.note(f"at real table sizes, the {big['nodes']}-node scale run ({v}) overwrote "
                 f"{big['checks_overwritten']} live checks and {big['samples_overwritten']} live samples, evicted "
                 f"{big['votes_evicted_live']} live votes, and skipped {big['checks_skipped']} checks and "
                 f"{big['samples_skipped']} samples")
        if current:
            ctx.check(f"v7 at real size, {big['nodes']} nodes: nothing live overwritten or evicted",
                      big["checks_overwritten"] == 0 and big["samples_overwritten"] == 0 and big["votes_evicted_live"] == 0)
