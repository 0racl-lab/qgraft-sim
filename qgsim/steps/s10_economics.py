# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
from qgsim import contract as C

TITLE = "Epoch economics and governance: verifier pay, dividends, guarded votes"
SUMMARY = ("Shareholders vote a dividend share; computors are paid for the checks they attested; "
           "a vote that would break the fee split is refused.")


def run(ctx):
    w = ctx.world
    c = w.contract
    mt, mb = ctx.shared["m_tern"], ctx.shared["m_big"]

    # governance: one valid change, one that would leave no room for creator royalties
    c.SetShareholderProposal(C.VAR_SHAREHOLDER_BPS, 2000)
    c.SetShareholderProposal(C.VAR_NODE_BPS, 9000)
    c.SetShareholderProposal(C.VAR_MAX_OPERATOR_SHARE_BPS, 3000)
    rep = w.end_epoch()
    applied = {var: ok for var, _, ok in rep["applied"]}
    ctx.check("vote sets 20% of the burn share to go to shareholders", applied[C.VAR_SHAREHOLDER_BPS] and c.shareholderBps == 2000)
    ctx.check("vote for a 90% node share refused: no room left for creator royalties",
              not applied[C.VAR_NODE_BPS] and c.nodeBps == 6000)
    ctx.check("operator cap raised to 30% by vote", c.maxOperatorShareBps == 3000)

    # traffic this epoch, including one check the computors must decide
    users = [w.user(f"epoch-user-{i}") for i in range(6)]
    for u in users:
        u.open_session(mb, 120_000, 3000)
        for i in range(8):
            u.chat(f"epoch question {i}")
        u.node().settle(u.session)
    hosts = [n for n in w.nodes if c.nodes[n.index].ask.get(mt, 0) > 0 and c.nodes[n.index].status == C.NODE_ACTIVE]
    for n in hosts:
        n.b["peer"] = "silent"
    v = w.user("epoch-verify")
    v.open_session(mt, 50_000, 3000)
    for i in range(4):
        v.chat(f"{20 + i}+{30 + i}=", max_tokens=3)
    w.run_duties()
    w.advance(61)
    done = w.run_duties()
    if "second_peer" in c.fixes:                     # v4 tries a second (also silent) peer first
        w.advance(61)
        done.update(w.run_duties())
    for n in hosts:
        n.b["peer"] = "honest"
    ctx.check("computors attested checks this epoch", c.totalAttests > 0, f"{c.totalAttests} attestations, {dict(done)}")

    div_pool, ver_pool = c.dividendPool, c.verifierPool
    sh_before = {s: w.ledger.balance(s) for s in w.shareholder_ids}
    cp_before = {i: w.ledger.balance(w.computors.ids[i]) for i in range(C.COMPUTORS)}
    counts = list(c.attestCount)
    total = c.totalAttests
    rep = w.end_epoch()
    per_share = div_pool // C.COMPUTORS
    paid_sh = {s: w.ledger.balance(s) - sh_before[s] for s in w.shareholder_ids}
    ctx.check("dividends paid per share", per_share > 0 and all(paid_sh[s] == per_share * n for s, n in w.shareholder_ids.items()),
              f"{rep['dividends']:,} QU over 676 shares")
    per_attest = ver_pool // total if total else 0
    ok = all(w.ledger.balance(w.computors.ids[i]) - cp_before[i] == per_attest * counts[i] for i in range(C.COMPUTORS))
    ctx.check("verifier pool split by attestation count (exact)", ok)
    checks_decided = max(1, done.get("server_right", 0) + done.get("server_slashed", 0))
    if per_attest == 0:
        ctx.check("pool too small to pay 1 QU per attestation: it carries over, nothing lost",
                  c.verifierPool == ver_pool, f"{ver_pool:,} QU over {total:,} attestations")
        ctx.finding("F8", "Computors are effectively unpaid for checks at these fee levels",
                    f"This epoch's verifier pool was {ver_pool:,} QU against {total:,} attestations "
                    f"(about {total // checks_decided} per decided check, since every computor that sees the "
                    "check attests until 451 agree). That is under 1 QU per attestation, so nobody is paid and "
                    "the pool just carries over. The work per check is fixed while the pool scales with prices.",
                    "Pay per decided check (split among the computors whose vote matched the outcome), cap "
                    "attestations at the quorum, or set a minimum check fee. Worth modelling before the pilot.")
    else:
        ctx.check("verifier pool paid out", rep["verifierPaid"] > 0, f"{rep['verifierPaid']:,} QU")
    stuck = [k for k, m in enumerate(c.models) if m.status == C.MODEL_VERIFYING and m.deposit > 0]
    if "withdraw_stuck" in c.fixes and stuck:
        from qgsim.crypto import h as _h
        got = sum(c.invoke("WithdrawProposal", _h("proposer"), modelId=k).get("refunded", 0) for k in stuck)
        share = 9 if "exhaust_burn" in c.fixes else 10      # v7 burns 10% so withdrawals aren't free
        ctx.check("with the fix, the proposer recovers deposits of models that never verified"
                  + (" (90%, v7)" if share == 9 else ""),
                  got == len(stuck) * 1_000_000_000 * share // 10, f"{got:,} QU back")
    if "sampled_shards" in c.fixes and not c.contentReadEnabled:
        # v6: sampled reports each epoch, tallied at END_EPOCH
        gone = c.models[mb].shardSha256[3]
        size = w.oracles.files.pop(gone)
        w.report_shards()
        w.end_epoch()
        ctx.check("v6: a shard of an active model vanishes; its assigned computors report it -> failed check",
                  c.models[mb].failedChecks == 1, f"{c.last_tally[mb]['min_checkers']}+ computors per shard")
        w.oracles.files[gone] = size
        w.report_shards()
        w.end_epoch()
        ctx.check("re-hosted next epoch: the reports confirm every shard and the count resets",
                  c.models[mb].failedChecks == 0)
        c.SetShareholderProposal(C.VAR_CONTENTREAD, 1)
        q0 = w.oracles.queries["content"]
        w.end_epoch()
        w.advance(3)
        pools = c.dividendPool + c.verifierPool
        ran = w.oracles.queries["content"] == q0 + 1
        ctx.check("ContentRead switched on by vote: sampled reports stop and the oracle takes over when the pools can pay",
                  c.contentReadEnabled and (ran or pools < w.oracles.content_fee),
                  "re-check ran" if ran else f"skipped: pools hold {pools:,} QU, fee {w.oracles.content_fee:,}")
        ctx.check("and the contract stays exactly solvent", c.balanced())
    elif "oracle_optional" in c.fixes and not c.contentReadEnabled:
        # v5: availability is re-checked by computors while ContentRead is off
        gone = c.models[mb].shardSha256[3]
        size = w.oracles.files.pop(gone)
        out = w.attest_shards(mb)
        ctx.check("v5: a shard of an active model vanishes; computors find it unavailable -> failed check",
                  out.get("available") is False and c.models[mb].failedChecks == 1)
        w.oracles.files[gone] = size
        w.end_epoch()
        out = w.attest_shards(mb)
        ctx.check("re-hosted next epoch: computors confirm it again and the count resets",
                  out.get("available") is True and c.models[mb].failedChecks == 0)
        # shareholders switch ContentRead on once the oracle is live
        c.SetShareholderProposal(C.VAR_CONTENTREAD, 1)
        q0 = w.oracles.queries["content"]
        rep = w.end_epoch()                          # END_EPOCH pays dividends, then BEGIN_EPOCH re-checks
        w.advance(3)
        pools = c.dividendPool + c.verifierPool
        ran = w.oracles.queries["content"] == q0 + 1
        ctx.check("ContentRead switched on by vote: the epoch re-check uses the oracle when the pools can pay",
                  c.contentReadEnabled and (ran or pools < w.oracles.content_fee),
                  "re-check ran" if ran else f"skipped: pools hold {pools:,} QU, fee {w.oracles.content_fee:,}")
        if not ran:
            ctx.note("dividends empty the dividend pool at END_EPOCH, before BEGIN_EPOCH runs, so the re-check "
                     "depends on the verifier pool; with small fees it is often skipped. Shareholders would need "
                     "to leave some dividend share unpaid, or fund it some other way")
        ctx.check("and its fee comes out of the pools, so the contract stays exactly solvent", c.balanced())
    elif "recheck_fee" in c.fixes:
        ctx.check("re-check fee now comes out of the pools, so the contract stays exactly solvent", c.balanced())
    if "recheck_fee" in c.fixes and c.recheck_skipped:
        ctx.finding("F11", "With the F1 fix, the ContentRead re-check is usually skipped: the pools are too small",
                    f"The re-check was skipped in {c.recheck_skipped} epoch(s) because the dividend and verifier "
                    f"pools together held less than the {w.oracles.content_fee:,} QU fee. Dividends empty the "
                    "dividend pool at END_EPOCH, just before BEGIN_EPOCH runs, and the verifier pool is small "
                    "(see F8). Paying from escrow (v3) was wrong; paying from the pools leaves it unfunded.",
                    "Give availability checks their own small share of fees (an 'availability' bps that accrues "
                    "until it covers the fee), or keep computor AttestShards votes as the periodic check even "
                    "after ContentRead is live and use the oracle only for new models.")
    else:
        ctx.check("F1 shortfall grows by one ContentRead fee per epoch", c.shortfall() == c.recheck_fees,
                  f"{c.recheck_fees // w.oracles.content_fee} epochs x {w.oracles.content_fee:,} QU")
    ctx.invariants()
