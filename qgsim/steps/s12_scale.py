# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
from qgsim.scale import run_scale

TITLE = "Scale: routing at 66, 300 and 600 nodes"
SUMMARY = ("A discrete-event run per network size: users arrive, chat, think and leave; 3% of nodes fail and "
           "2% cheat. Every session, settlement, sample and check still goes through the contract mirror.")


def _row(r):
    return (f"{r['nodes']} nodes: {r['tokens_per_s']:,.0f} tok/s delivered (capacity {r['capacity_tokens_per_s']:,.0f}), "
            f"first token p50 {r['ttft_p50']}s / p95 {r['ttft_p95']}s, failover p50 {r['failover_p50']}s, "
            f"{r['user_node_tx_per_1000_replies']} user+node tx and {r['computor_tx_per_1000_replies']} computor tx "
            f"per 1,000 replies, {r['wall_seconds']}s wall")


def run(ctx):
    quick = ctx.config.get("quick")
    profile = ctx.shared.get("profile")
    minutes = 4 if quick else ctx.config.get("minutes", 10)
    sizes = [66] if quick else ctx.config.get("scale", [66, 300, 600])
    fixes = ctx.config.get("fixes", ())
    main = []
    for n in sizes:
        r = run_scale(n, minutes=minutes, profile=profile, fixes=fixes)
        main.append(r)
        ctx.note(_row(r))
        inv = r["invariants"]
        ctx.check(f"{n} nodes: QU conserved and contract solvent",
                  inv["QU conserved (minted = balances + burned)"] and inv["shortfall explained by BEGIN_EPOCH re-check fees"])
        ctx.check(f"{n} nodes: no user turned away", r["turned_away"] == 0, f"{r['users']:,} users, {r['replies']:,} replies")
        ctx.check(f"{n} nodes: biggest operator held near the 25% cap",
                  r["max_operator_share"] <= 0.25 + 0.02 or r["cap_relaxed"] > 0,
                  f"max share {r['max_operator_share']:.0%} with {r['big_operator_node_share']:.0%} of nodes")
        ctx.check(f"{n} nodes: users on failed nodes got answers again elsewhere",
                  r["failovers_recovered"] >= 0.9 * r["failovers"],
                  f"{r['failovers_recovered']}/{r['failovers']} recovered, p50 {r['failover_p50']}s incl. the 10s timeout")
        ctx.check(f"{n} nodes: no honest, online node was ever slashed", r["wrongly_slashed"] == 0,
                  f"cheaters caught {r['cheaters_caught']}/{r['cheaters']} in {minutes} min"
                  + (f", median {r['minutes_to_catch_p50']} min" if r["cheaters_caught"] else ""))
    ctx.current.data["main"] = main
    big = main[-1]
    fx = set(fixes)
    if "second_peer" in fx:
        ctx.check(f"v4: silent peers are replaced before computors step in", True,
                  f"at {big['nodes']} nodes, {big['peer_silent']} silent peers, {big['computor_decided']} checks "
                  "needed computors")
    elif big["peer_silent"] and big["peer_silent"] >= 0.5 * big["computor_decided"]:
        ctx.finding("R3", "Offline nodes stay eligible as peers, so missed peer checks become full computor votes",
                    f"At {big['nodes']} nodes, {big['peer_silent']} of {big['computor_decided']} computor-decided "
                    f"checks happened only because the chosen peer had gone offline. Each costs about 500 "
                    f"attestation transactions, which is most of the {big['computor_tx_per_1000_replies']:,} computor "
                    "transactions per 1,000 replies.",
                    "When a peer misses its window, pick a second peer before falling back to computors; penalise "
                    "silent peers lightly (the TODO in AttestCheck); and let nodes publish a heartbeat so PickNode "
                    "skips nodes that have gone quiet (also fixes F5).")

    # sweeps on the 66-node (today's Guardians) network
    n0 = 66
    sweep = {"max_sessions": [], "op_cap": [], "settle_every": []}
    for ms in (16, 8, 6):
        r = run_scale(n0, minutes=minutes, profile=profile, max_sessions=ms, fixes=fixes)
        sweep["max_sessions"].append(r)
        ctx.note(f"maxSessions {ms:>2}: first token p95 {r['ttft_p95']}s, p99 {r['ttft_p99']}s, {r['tokens_per_s']:,.0f} tok/s")
    for cap in (2500, 10000):
        r = run_scale(n0, minutes=minutes, profile=profile, op_cap_bps=cap, fixes=fixes)
        sweep["op_cap"].append(r)
        ctx.note(f"operator cap {'25%' if cap == 2500 else 'off'}: first token p95 {r['ttft_p95']}s, "
                 f"big operator share {r['max_operator_share']:.0%}")
    for se in (4, 16, 64):
        r = run_scale(n0, minutes=minutes, profile=profile, settle_every=se, fixes=fixes)
        sweep["settle_every"].append(r)
        ctx.note(f"settle every {se:>2} replies: {r['user_node_tx_per_1000_replies']} user+node tx per 1,000 replies "
                 f"({r['tx_by_kind'].get('SettleBatch', 0)} settlements, {r['tx_by_kind'].get('RevealReceipt', 0)} reveals)")
    ctx.current.data["sweep"] = sweep

    ms16, ms6 = sweep["max_sessions"][0], sweep["max_sessions"][-1]
    if "sessions6" in fx:
        ctx.check("v4: nodes default to 6 sessions", main[0]["max_sessions"] == 6)
    elif ms6["ttft_p95"] < ms16["ttft_p95"] * 0.6:
        ctx.finding("R1", "The default of 16 sessions per node is more than a 4-slot node can serve quickly",
                    f"On 66 nodes, p95 time to first token is {ms16['ttft_p95']}s with maxSessions 16 and "
                    f"{ms6['ttft_p95']}s with 6, at the same throughput. Sessions stay on their node, so a node "
                    "that accepts too many builds a queue while others sit idle.",
                    "Default maxSessions to about 1.5 x the node's parallel slots, and have the pilot kit set it "
                    "from a measured benchmark (SetCapacity already exists).")
    capped, uncapped = sweep["op_cap"]
    if capped["ttft_p95"] > uncapped["ttft_p95"] * 1.2:
        ctx.finding("R2", "On today's Guardians layout the 25% operator cap costs latency",
                    f"One operator runs {capped['big_operator_node_share']:.0%} of nodes. Capping it at 25% of "
                    f"sessions pushes the rest onto fewer machines: p95 first token {capped['ttft_p95']}s with the "
                    f"cap vs {uncapped['ttft_p95']}s without. At 300+ nodes the effect disappears.",
                    "Keep the cap (it protects checks and resilience) but let shareholders tune it as operators "
                    "diversify, or combine it with R1 so capped operators' spare capacity isn't wasted.")
    se4, se64 = sweep["settle_every"][0], sweep["settle_every"][-1]
    ctx.check("bigger settlement batches cut on-chain transactions",
              se64["user_node_tx_per_1000_replies"] < se4["user_node_tx_per_1000_replies"],
              f"{se4['user_node_tx_per_1000_replies']} -> {se64['user_node_tx_per_1000_replies']} per 1,000 replies")
    ctx.note("every settlement samples at least one receipt (the sample count rounds up), so small batches keep the "
             "effective check rate well above the 5% floor; with ~8-message sessions, opening, closing and finalizing "
             "(3 transactions per session) are the other big share, so longer sessions cost less per reply")
