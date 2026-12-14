# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""report.py - writes reports/REPORT.md and reports/results.json after a run."""

import datetime
import json
import os


def _scale_table(rows):
    out = ["| Nodes | Operators | Delivered tok/s | Capacity tok/s | First token p50 / p95 / p99 | Reply p95 | "
           "Failovers (p50) | Cheaters caught | User+node tx / 1k replies | Computor tx / 1k replies | Wall time |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['nodes']} | {r['operators']} | {r['tokens_per_s']:,.0f} | {r['capacity_tokens_per_s']:,.0f} | "
                   f"{r['ttft_p50']}s / {r['ttft_p95']}s / {r['ttft_p99']}s | {r['reply_p95']}s | "
                   f"{r['failovers_recovered']}/{r['failovers']} ({r['failover_p50']}s) | "
                   f"{r['cheaters_caught']}/{r['cheaters']} | {r['user_node_tx_per_1000_replies']} | "
                   f"{r['computor_tx_per_1000_replies']} | {r['wall_seconds']}s |")
    return out


def _fkey(kv):
    return (kv[0][0], int(kv[0][1:]))


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, bytes):
        return o.hex()
    if isinstance(o, float) and o != o:
        return None
    return o


def write(ctx, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    cfg = ctx.config
    total = sum(len(r.checks) for r in ctx.results)
    passed = sum(ok for r in ctx.results for _, ok, _ in r.checks)
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    L = ["# QGraft simulation report", "",
         f"Run {now}. Contract: **QGraft.h {cfg.get('version', '?')}** "
         f"({ {'v3': 'before the fixes', 'v4': 'fixes, oracles required', 'v5': 'fixes + optional oracles', 'v6': 'v5 + sampled shard checks', 'v7': 'v6 + table-exhaustion fixes', 'v8': 'v7 + execution-fee fixes'}.get(cfg.get('version'), 'custom') }). "
         f"Backend for the 2B stand-in: `{cfg.get('backend')}`.", "",
         f"**{passed}/{total} checks passed. {len(ctx.findings)} findings.**", ""]
    if ctx.findings:
        L += ["## Findings", "",
              "Issues the simulation surfaced in `contracts/QGraft.h` (F) and in routing defaults (R). "
              "In a v3 run (`--contract v3`) these are the issues v4 fixed; in v4 and v5 runs only open ones remain.", ""]
        for fid, f in sorted(ctx.findings.items(), key=_fkey):
            L += [f"### {fid}. {f['title']}", "", f"Found in step {f['step']:02d}. {f['detail']}", "",
                  f"**Proposed fix:** {f['fix']}", ""]
    L += ["## Steps", ""]
    for r in ctx.results:
        n_ok = sum(ok for _, ok, _ in r.checks)
        status = "skipped" if r.skipped else f"{n_ok}/{len(r.checks)} checks"
        L += [f"### Step {r.number:02d}. {r.title}", "", f"_{status}, {r.seconds:.1f}s_", ""]
        if r.skipped:
            L += [f"Skipped: {r.skipped}.", ""]
            continue
        for name, ok, detail in r.checks:
            L.append(f"- {'✅' if ok else '❌'} {name}" + (f" — {detail}" if detail else ""))
        if r.notes:
            L.append("")
            for note in r.notes:
                L.append(f"  - {note}")
        L.append("")
        if "main" in r.data:
            L += ["**Network sizes**", ""] + _scale_table(r.data["main"]) + [""]
            prof = r.data["main"][0]["profile"]
            L += [f"Node profile: {prof['slots']} parallel slots x {prof['stream_tps']} tokens/s, first token after "
                  f"{prof['ttft_base']}s ({prof['source']}). Load: users arrive at about 60% of capacity, "
                  "send 4-12 messages each, and think ~15s between messages. Delivered throughput is below 60% "
                  "because the first minutes are ramp-up.", ""]
            sw = r.data["sweep"]
            L += ["**Sweeps on the 66-node network**", "", "| Setting | First token p95 | p99 | Delivered tok/s | "
                  "User+node tx / 1k replies | Biggest operator share |", "|---|---|---|---|---|---|"]
            for key, label in (("max_sessions", "maxSessions {max_sessions}"), ("op_cap", "operator cap {cap}"),
                               ("settle_every", "settle every {settle_every} replies")):
                for x in sw[key]:
                    lab = label.format(max_sessions=x["max_sessions"], settle_every=x["settle_every"],
                                       cap="25%" if x["op_cap_bps"] == 2500 else "off")
                    L.append(f"| {lab} | {x['ttft_p95']}s | {x['ttft_p99']}s | {x['tokens_per_s']:,.0f} | "
                             f"{x['user_node_tx_per_1000_replies']} | {x['max_operator_share']:.0%} |")
            L.append("")
        if "flows" in r.data:
            L += ["**Where the money went (net change per group, QU)**", "", "| Group | Net |", "|---|---|"]
            L += [f"| {k} | {v:+,} |" for k, v in r.data["flows"].items()] + [""]
            L += ["**Transactions by procedure**", "", "| Procedure | Count |", "|---|---|"]
            L += [f"| {k} | {v:,} |" for k, v in r.data["tx"].items()]
            L += [f"| computor attestations | {r.data['computor_tx']:,} |", ""]
    L += ["## What this does and doesn't show", "",
          "- The contract mirror follows QGraft.h procedure by procedure, but it is Python, not the compiled "
          "contract. K12 and signatures are stand-ins (SHA3-256, Ed25519 or a fast keyed hash).",
          "- Timing at scale comes from the node profile, not from real machines; step 11 measures a real model "
          "when one is configured, and step 13 measures the real HTTP path on this machine.",
          "- Oracles are local stubs with the proposed fee and callback shape.",
          "- Money is exact: every step checks that QU is conserved and that the contract holds what it owes.", ""]
    md = os.path.join(out_dir, "REPORT.md")
    with open(md, "w") as f:
        f.write("\n".join(L))
    js = os.path.join(out_dir, "results.json")
    with open(js, "w") as f:
        json.dump(_clean({"config": cfg, "passed": passed, "total": total, "findings": ctx.findings,
                          "steps": [{"number": r.number, "title": r.title, "skipped": r.skipped, "seconds": r.seconds,
                                     "checks": r.checks, "notes": r.notes, "data": r.data} for r in ctx.results]}),
                  f, indent=1, default=str)
    return [md, js]


def print_summary(ctx, paths):
    total = sum(len(r.checks) for r in ctx.results)
    passed = sum(ok for r in ctx.results for _, ok, _ in r.checks)
    print("\n" + "=" * 72)
    print(f"{passed}/{total} checks passed across {len(ctx.results)} steps")
    for r in ctx.results:
        if not r.passed:
            print(f"  step {r.number:02d} has failures")
    if ctx.findings:
        print(f"{len(ctx.findings)} findings:")
        for fid, f in sorted(ctx.findings.items(), key=_fkey):
            print(f"  {fid}  {f['title']}")
    for p in paths:
        print(f"wrote {p}")
