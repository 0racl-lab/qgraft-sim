# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
from qgsim import contract as C
from qgsim.backends import make_backend, MODEL_PATH
from qgsim.crypto import h


def _read(path):
    with open(path, "rb") as f:
        return f.read()

TITLE = "Model listing: ProposeModel, shard checks, shareholder vote"
SUMMARY = ("Two models are proposed with shard hashes. Every shard is confirmed (by ContentRead, or in v5 by "
           "computors until ContentRead is live); a vote activates them.")


def run(ctx):
    w = ctx.world
    c = w.contract
    proposer = h("proposer")
    creator0, creator1 = h("creator-0"), h("creator-1")
    for who, name in ((proposer, "model proposer"), (creator0, "creator of qg-ternary-demo"),
                      (creator1, "creator of stand-in-2b")):
        w.ledger.name(who, name)
    w.fund(proposer, 10 ** 11)
    oracle = c.contentReadEnabled
    fees = w.oracles.content_fee if oracle else 0
    ctx.note("shard checks by " + ("the ContentRead oracle" if oracle else
                                   "computor attestation (v5: ContentRead is off until shareholders switch it on)"))

    # model 0: QGraft's own ternary demo model; one real shard (the weights file)
    tern = make_backend("ternary")
    shard0 = w.oracles.host_file(_read(MODEL_PATH))
    burned0 = w.ledger.burned
    out0 = c.invoke("ProposeModel", proposer, c.modelDeposit + fees, shardSha256=[shard0], shardCount=1,
                    specHash=tern.spec_hash, creator=creator0, creatorBps=500, licence=C.LICENCE_MIT,
                    shortName="qg-ternary-demo")
    ctx.check("ternary demo model proposed", out0["returnCode"] == C.OK)
    if oracle:
        ctx.check("ContentRead fee is destroyed, not paid to anyone", w.ledger.burned - burned0 == fees)
    else:
        ctx.check("no oracle fee needed: only the deposit is held", w.ledger.burned == burned0
                  and c.heldDeposits == c.modelDeposit)

    # model 1: a 2B-class ternary stand-in, 10 shards of 50 MB (~0.5 GB; each under ContentRead's 64 MiB limit,
    # and at most 16 shards so ProposeModel fits QPI's 1,024-byte input limit)
    kind = ctx.config.get("backend", "fake")
    big = make_backend(kind)
    shards1 = [w.oracles.host_sized(f"2b-shard-{i}", 50 * 2 ** 20) for i in range(10)]
    out1 = c.invoke("ProposeModel", proposer, c.modelDeposit + 10 * fees, shardSha256=shards1, shardCount=10,
                    specHash=big.spec_hash, creator=creator1, creatorBps=0, licence=C.LICENCE_APACHE2,
                    shortName="stand-in-2b")
    ctx.check("2B stand-in proposed as 10 shards", out1["returnCode"] == C.OK)

    # rejected or stuck proposals
    bad_lic = c.invoke("ProposeModel", proposer, c.modelDeposit + fees, shardSha256=[shard0], shardCount=1,
                       specHash=h("x"), creator=creator0, creatorBps=0, licence=9, shortName="bad-licence")
    ctx.check("unknown licence refused and fully refunded", bad_lic["returnCode"] == C.ERR_BAD_INPUT)
    too_big = w.oracles.host_sized("oversized-shard", 70 * 2 ** 20)
    out2 = c.invoke("ProposeModel", proposer, c.modelDeposit + fees, shardSha256=[too_big], shardCount=1,
                    specHash=h("big"), creator=creator0, creatorBps=0, licence=C.LICENCE_MIT,
                    shortName="oversized")
    missing = h("never-hosted")
    out3 = c.invoke("ProposeModel", proposer, c.modelDeposit + fees, shardSha256=[missing], shardCount=1,
                    specHash=h("gone"), creator=creator0, creatorBps=0, licence=C.LICENCE_MIT,
                    shortName="missing-file")
    underpaid = c.invoke("ProposeModel", proposer, 1000, shardSha256=[shard0], shardCount=1, specHash=h("y"),
                         creator=creator0, creatorBps=0, licence=C.LICENCE_MIT, shortName="underpaid")
    ctx.check("underpaid proposal refused", underpaid["returnCode"] == C.ERR_PAYMENT)

    w.advance(3)                                  # oracle replies arrive
    if not oracle and "sampled_shards" in c.fixes:  # v6: one assigned shard per computor, tallied at epoch end
        sent = w.report_shards()
        total = c._shard_total()
        w.end_epoch()
        t = c.last_tally
        ctx.check(f"{sent} computors each checked one assigned shard ({total} shards in all)",
                  sent == C.COMPUTORS and t[out0["modelId"]]["min_checkers"] >= 3 and t[out1["modelId"]]["min_checkers"] >= 3,
                  f"each shard of the two real models confirmed by at least "
                  f"{min(t[out0['modelId']]['min_checkers'], t[out1['modelId']]['min_checkers'])} computors")
        ctx.check("epoch-end tally: the oversized and the missing shard are flagged; both stay VERIFYING",
                  t[out2["modelId"]]["missing"] and t[out3["modelId"]]["missing"])
        per = w.metrics["shard_max_per_computor"]
        ctx.check("no computor downloads more than one shard (<= 64 MiB) per epoch", per <= C.SHARD_MAX_SIZE,
                  f"max {per / 2**20:.0f} MiB per computor, {w.metrics['shard_bytes'] / 2**30:.1f} GiB across the network")
        whole = sum(min(w.oracles.files.get(x, 0), C.SHARD_MAX_SIZE) for x in shards1) * C.QUORUM
        ctx.note(f"for comparison, v5's whole-model vote moves about {whole / 2**30:.0f} GiB for the 2B model alone")
        ctx.shared["shard_gib_v6"] = w.metrics["shard_bytes"] / 2**30
    elif not oracle:                              # v5: computors download every shard and vote
        verdicts = {k: w.attest_shards(o["modelId"]).get("available") for k, o in
                    (("tern", out0), ("big", out1), ("oversized", out2), ("missing", out3))}
        ctx.check("451 computors attest both models' shards download and match",
                  verdicts["tern"] is True and verdicts["big"] is True)
        ctx.check("computors attest the oversized and the missing shard as unavailable",
                  verdicts["oversized"] is False and verdicts["missing"] is False)
    m0, m1 = c.models[out0["modelId"]], c.models[out1["modelId"]]
    ctx.check("both models confirmed -> CANDIDATE",
              m0.status == C.MODEL_CANDIDATE and m1.status == C.MODEL_CANDIDATE,
              f"{bin(m1.shardsVerified).count('1')}/10 shards confirmed for the 2B stand-in")
    ctx.check("shard over 64 MiB never confirms (stays VERIFYING)", c.models[out2["modelId"]].status == C.MODEL_VERIFYING)
    ctx.check("file nobody hosts never confirms (stays VERIFYING)", c.models[out3["modelId"]].status == C.MODEL_VERIFYING)

    # shareholders vote both in; activation happens at END_EPOCH and returns the deposit
    bal = w.ledger.balance(proposer)
    c.SetShareholderProposal(C.VAR_ACTIVATE_MODEL, out0["modelId"])
    c.SetShareholderProposal(C.VAR_ACTIVATE_MODEL, out1["modelId"])
    c.SetShareholderProposal(C.VAR_ACTIVATE_MODEL, out2["modelId"])     # not a candidate: ignored
    rep = w.end_epoch()
    ctx.check("vote activates both candidates, ignores the unverified one",
              [a for _, _, a in rep["applied"]] == [True, True, False])
    ctx.check("deposits returned to the proposer on activation",
              w.ledger.balance(proposer) - bal == 2 * 1_000_000_000)
    ctx.check("2 active models", c.activeModels == 2)
    stuck = [m for m in c.models if m.status == C.MODEL_VERIFYING and m.deposit > 0]
    ctx.check("proposals that never verified still hold their deposits", len(stuck) == 2)
    if stuck and "withdraw_stuck" not in c.fixes:
        ctx.finding("F9", "A proposal whose shards never verify keeps its deposit forever",
                    f"{len(stuck)} proposals here (an oversized shard, a file nobody hosts) stay VERIFYING with "
                    f"{sum(m.deposit for m in stuck):,} QU of deposits held. No procedure returns or burns them, "
                    "and their ContentRead queries are never retried, so the money is locked and the model slot "
                    "(16 maximum) is used up.",
                    "Let the proposer withdraw after a few epochs if the model is still VERIFYING or a CANDIDATE "
                    "nobody voted in (minus fees already destroyed), or let a shareholder vote reject and free it.")
    w.backends[out0["modelId"]] = tern
    w.backends[out1["modelId"]] = big
    ctx.shared["m_tern"], ctx.shared["m_big"] = out0["modelId"], out1["modelId"]
    ctx.note(f"model {out0['modelId']}: qg-ternary-demo (real integer engine, bit-identical checks)")
    ctx.note(f"model {out1['modelId']}: stand-in-2b on the '{kind}' backend")

    # BEGIN_EPOCH re-checks one random shard and pays the oracle fee from the contract balance
    w.advance(3)
    if "recheck_fee" not in c.fixes:
        if c.shortfall() > 0:
            ctx.finding("F1", "BEGIN_EPOCH pays its ContentRead re-check fee out of money the contract owes",
                        f"After the first epoch with active models, the contract holds {c.shortfall():,} QU less "
                        "than its escrow, bonds and pools add up to. QGraft.h says the fee is 'topped up from "
                        "the dividend share by vote', but nothing moves that money, so each epoch's re-check "
                        "is paid from users' escrow and nodes' bonds.",
                        "Take the fee from dividendPool, then verifierPool, and skip the re-check when they "
                        "can't cover it (implemented here as fix 'recheck_fee').")
    ctx.invariants()
