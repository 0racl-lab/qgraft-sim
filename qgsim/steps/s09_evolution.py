# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""Real Aigarth-style evolution on the ternary model, judged by the contract mirror."""
import numpy as np

from qgsim import contract as C
from qgsim.crypto import h
from qgsim.engine import ternary_lm as T
from qgsim.engine import evolve as E
from qgsim.agents import MinerAgent

TITLE = "Evolution: hidden tests, miners, champion, graft, royalties"
SUMMARY = ("Shareholders open a QPI lineage on the ternary model: QPI's div and mod, where a zero divisor gives 0. "
           "Expected answers come from compiled QPI code. Computors commit to secret tests, "
           "miners hill-climb seeds on public practice data, computors judge on the hidden tests, and the "
           "winner's seeds are grafted and earn royalties.")

PRACTICE_N = 1500
HIDDEN_N = 1000


def _int(x):
    return int(round(x * 10000))


def run(ctx):
    w = ctx.world
    c = w.contract
    mt = ctx.shared["m_tern"]
    base = w.backends[mt].base
    quick = ctx.config.get("quick")
    budget = 30 if quick else 60
    lid = 0

    c.SetShareholderProposal(C.VAR_OPEN_LINEAGE, lid + 256 * mt)
    w.end_epoch()
    lin = c.lineages[lid]
    ctx.check("vote opens lineage 0 on the ternary model", lin.open == 1 and lin.modelId == mt)

    # public practice data and guard (miners see these)
    practice = T.make_problems(np.random.default_rng(1001), PRACTICE_N, "qpi")
    guard = T.make_problems(np.random.default_rng(1002), 600, "mix", subtract_share=0.5)
    guard_tf = T.token_accuracy(base, *T.training_examples(guard))
    species = E.Species("qpi-divmod", "qpi", "+-", practice, guard, guard_tf - 0.01, 0)
    from qgsim.engine import qpi_ref
    ctx.note("generator qpi-divmod-v1: expected answers from QPI's div and mod, compiled and run "
             + ("just now" if qpi_ref.SOURCE == "compiled" else "(cached table)") + " from qgsim/engine/qpi/")

    rounds = ctx.config.get("evo_rounds") or (2 if quick else 5)
    best = None
    for rnd in range(rounds):                        # at least two epochs, so a second round is exercised
        got, miners = _round(ctx, w, c, lid, lin, base, species, guard, budget, rnd, rnd == 0)
        best = got or best
        if best and rnd >= 1 and not ctx.config.get("evo_rounds"):
            break
    ctx.check("evolution produced a graft within the epochs run" if best else "no graft yet (allowed: hidden tests decide)",
              True, f"{rounds} epoch(s) max")

    # 5. people use the evolved organism; seed authors earn royalties
    if best:
        users = [w.user(f"lineage-user-{i}") for i in range(4)]
        for u in users:
            u.open_session(mt, 50_000, 3000, lineage=lid)
            for i in range(8):
                u.chat(f"{60 + i:02d}{'/%'[i % 2]}{(3 * i) % 12:02d}=", max_tokens=3)   # QPI div/mod tasks, some with a zero divisor
            u.node().settle(u.session)
        done = w.run_duties()
        ctx.check("answers from the evolved organism pass peer checks (everyone rebuilds the same weights)",
                  done.get("server_slashed", 0) == 0, dict(done))
        pool = lin.royaltyPool
        ctx.check("10% of lineage fees go to the royalty pool", pool > 0, f"{pool:,} QU")
        b0 = w.ledger.balance(best.id)
        before = {m.label: w.ledger.balance(m.id) for m in miners}
        w.end_epoch()
        got = w.ledger.balance(best.id) - b0
        ctx.shared["royalties"] = {"pool": pool, "paid": {m.label: w.ledger.balance(m.id) - before[m.label]
                                                          for m in miners}}
        ctx.check("royalties paid to the seed author at epoch end", got > 0 and got <= pool,
                  f"{best.label} earned {got:,} QU")
    ctx.invariants()


def _round(ctx, w, c, lid, lin, base, species, guard, budget, rnd, first):
    mt = ctx.shared["m_tern"]
    say = ctx.check
    # 1. computors commit to secret hidden tests
    ctx.note(f"epoch {c.epoch}: mining round {rnd + 1}")
    secret = h("hidden-tests", w.seed, c.epoch)
    out = w.computors.vote_until_decided("CommitHiddenTests", lambda: (h(secret),), lineageId=lid)
    say("451 computors agree on the hidden-test commitment", out.get("decided") and lin.testCommit == h(secret))
    rng = np.random.default_rng(int.from_bytes(secret[:8], "little"))
    hidden_sub = T.make_problems(rng, HIDDEN_N, "qpi")                          # the skill: QPI div and mod
    hidden_add = T.make_problems(rng, HIDDEN_N // 2, "mix", subtract_share=0.5)  # guard: + and -
    hidden_guard_floor = T.accuracy(base, hidden_add) - 0.02

    # 2. miners work and submit
    miners = ctx.shared.setdefault("miners", [MinerAgent(w, f"miner-{k}", budget) for k in range(2)]
                                   + [MinerAgent(w, "miner-cheat", cheat=True)])
    for k, m in enumerate(miners):
        if first:
            w.fund(m.id, 10 ** 8)
        m.submission = None
        species.lineage = list(lin.seeds)
        if m.cheat:
            seeds, claim = [int(x) for x in np.random.default_rng(66).integers(0, 2 ** 62, 5)], 9999
        else:
            seeds, score = E.mine(base, species, m.budget, np.random.default_rng(500 + k + 10 * rnd))
            claim = _int(score)
        m.seeds, m.claim = seeds, claim
        if not seeds:
            ctx.note(f"  {m.label} found nothing better this epoch")
            continue
        o = c.invoke("SubmitLineage", m.id, c.submitDeposit, seeds=seeds, lineageId=lid, claimedPracticeScore=claim)
        m.submission = o.get("submissionId")
        ctx.note(f"  {m.label}: {len(seeds)} seeds, claims practice score {claim / 100:.2f}%")
    late = c.invoke("RevealHiddenTests", h("anyone"), lineageId=lid, secret=b"wrong secret")
    say("a wrong secret can't open the hidden tests", late["returnCode"] == C.ERR_BAD_REVEAL)
    rv = c.invoke("RevealHiddenTests", h("anyone"), lineageId=lid, secret=secret)
    say("hidden tests revealed after submissions closed", rv["returnCode"] == C.OK and lin.revealed)
    after = c.invoke("SubmitLineage", miners[0].id, c.submitDeposit, seeds=[1], lineageId=lid, claimedPracticeScore=1)
    say("no submissions once the tests are public", after["returnCode"] == C.ERR_WRONG_STATE)

    # 3. computors score the champion and every challenger on the SAME hidden tests
    champ_w = E.rebuild(base, lin.seeds)
    champ_ans = T.generate(champ_w, [p for p, _ in hidden_sub])
    champ_score = _int(T.accuracy(champ_w, hidden_sub))
    out = w.computors.vote_until_decided("AttestChampion", lambda: (h(E.outputs_hash(champ_ans)), champ_score),
                                         lineageId=lid)
    say("champion re-scored on this epoch's hidden tests", out.get("decided") and lin.championScore == champ_score,
              f"champion {champ_score / 100:.1f}%")
    stalled = _attest_all(ctx, w, c, lin, base, species, miners, hidden_sub, hidden_add, hidden_guard_floor)
    if stalled and "vote_epoch_key" not in c.fixes:
        ctx.check("QGraft.h: computors can't attest this epoch's submissions (vote already decided last epoch)",
                  True, f"{stalled} submission(s) refused")
        ctx.finding("F7", "After the first epoch, AttestEvolution can't judge new submissions",
                    "Submission ids restart at 0 every epoch, but CastVote keys the evolution vote by submissionId "
                    "alone. Epoch 2's submission 0 finds epoch 1's decided vote and gets WRONG_STATE, so nothing "
                    "is verified or grafted until the 2,048-slot vote ring wraps, and cheaters' deposits are "
                    "returned as 'unjudged'. Evolution stalls after its first epoch.",
                    "Key the vote by epoch and submission (subjectId = epoch * 65536 + submissionId), as "
                    "CommitHiddenTests and AttestChampion already do; implemented here as fix 'vote_epoch_key'.")
        c.fixes.add("vote_epoch_key")
        ctx.note("switching on fix 'vote_epoch_key' from here so the rest of the flow can be shown")
        _attest_all(ctx, w, c, lin, base, species, miners, hidden_sub, hidden_add, hidden_guard_floor)
    cheat = miners[-1]
    say("cheater's claim didn't reproduce: rejected, deposit burned",
              c.submissions[cheat.submission].status == C.SUB_REJECTED)

    # 4. END_EPOCH grafts the best challenger that beats the champion
    bal = {m.label: w.ledger.balance(m.id) for m in miners}
    rep = w.end_epoch()
    winners = [m for m in miners if not m.cheat and m.submission is not None and m.hidden > champ_score]
    if winners:
        best = max(winners, key=lambda m: m.hidden)
        say("best verified challenger grafted onto the lineage",
                  rep["grafted"] and lin.seeds[-len(best.seeds):] == best.seeds,
                  f"{best.label}: +{len(best.seeds)} seeds, hidden {champ_score / 100:.1f}% -> {best.hidden / 100:.1f}%")
        say("new champion score recorded", lin.championScore == best.hidden)
        nw = E.rebuild(base, lin.seeds)
        ctx.note(f"lineage now {len(lin.seeds)} seeds ({len(lin.seeds) * 8} bytes) changing "
                 f"{E.diff_count(base, nw)} of {sum(x.size for x in base):,} weights")
    else:
        say("no challenger beat the champion on hidden tests: nothing grafted", not rep["grafted"])
        best = None
    ctx.shared.setdefault("evolution", []).append({
        "epoch": int(c.epoch) - 1, "championBefore": champ_score / 100, "championAfter": lin.championScore / 100,
        "grafted": best.label if best else None, "seedsAfter": len(lin.seeds),
        "entries": [{"miner": m.label, "seeds": len(m.seeds or []), "claimPct": (m.claim or 0) / 100,
                     "hiddenPct": (getattr(m, "hidden", 0) or 0) / 100,
                     "result": ("rejected: claim did not reproduce" if m.cheat else
                                "grafted" if best is m else "verified, no gain")}
                    for m in miners if m.submission is not None]})
    burn = "exhaust_burn" in c.fixes
    def expected(m):
        # v7: a verified submission that didn't beat the champion keeps 75% of its deposit
        return c.submitDeposit if (not burn or m.hidden > champ_score) else c.submitDeposit * 3 // 4
    honest_back = all(w.ledger.balance(m.id) - bal[m.label] == expected(m)
                      for m in miners if not m.cheat and m.submission is not None)
    say("honest miners get their deposits back" + (" (75% if they didn't beat the champion, v7)" if burn else ""),
        honest_back)
    say("cheater's deposit stays burned", w.ledger.balance(cheat.id) == bal[cheat.label])

    return best, miners


def _attest_all(ctx, w, c, lin, base, species, miners, hidden_sub, hidden_add, hidden_guard_floor):
    stalled = 0
    for m in miners:
        if m.submission is None:
            continue
        wts = E.rebuild(base, list(lin.seeds) + m.seeds)
        ans = T.generate(wts, [p for p, _ in hidden_sub])
        hs = _int(T.accuracy(wts, hidden_sub))
        guard_ok = T.accuracy(wts, hidden_add) >= hidden_guard_floor
        species.lineage = []
        claim_ok = _int(species.practice_score(wts)) == m.claim
        m.hidden = hs
        out = w.computors.vote_until_decided("AttestEvolution",
                                             lambda: (h(E.outputs_hash(ans)), hs, guard_ok, claim_ok),
                                             submissionId=m.submission)
        if not out.get("decided"):
            stalled += 1
            continue
        ctx.note(f"  {m.label}: hidden {hs / 100:.1f}%, guard {'ok' if guard_ok else 'FAILED'}, "
                 f"claim {'reproduced' if claim_ok else 'did NOT reproduce'}")
    return stalled
