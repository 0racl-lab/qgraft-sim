#!/usr/bin/env python3
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""Run the QGraft stepped simulation. See README.md."""
import argparse
import sys

from qgsim.steps import run_steps, STEP_MODULES
from qgsim import report
from qgsim.contract import VERSIONS


def main():
    ap = argparse.ArgumentParser(description="QGraft stepped simulation")
    ap.add_argument("--step", type=int, help="run steps up to N quietly, then show step N")
    ap.add_argument("--upto", type=int, help="run steps 1..N")
    ap.add_argument("--backend", default="fake", choices=["fake", "openai"],
                    help="what answers for the 2B stand-in (openai = any OpenAI-compatible server)")
    ap.add_argument("--contract", default="v8", choices=["v3", "v4", "v5", "v6", "v7", "v8"],
                    help="v3 = before the fixes, v4 = fixes, v5 = + optional oracles, v6 = + sampled shard checks, "
                         "v7 = + table-exhaustion fixes, v8 = + execution-fee fixes")
    ap.add_argument("--legacy", action="store_true", help="same as --contract v3 (reproduces the findings)")
    ap.add_argument("--scale", default="66,300,600", help="network sizes for step 12")
    ap.add_argument("--minutes", type=float, default=10, help="simulated minutes per scale run")
    ap.add_argument("--live", action="store_true", help="run step 13: real HTTP nodes on localhost")
    ap.add_argument("--live-nodes", type=int, default=4)
    ap.add_argument("--seed", default="qgsim")
    ap.add_argument("--quick", action="store_true", help="smaller scale runs (for tests and CI)")
    ap.add_argument("--out", default="reports")
    args = ap.parse_args()

    version = "v3" if args.legacy else args.contract
    fixes = VERSIONS[version]
    config = {"backend": args.backend, "fixes": fixes, "version": version, "seed": args.seed, "live": args.live,
              "live_nodes": args.live_nodes, "quick": args.quick, "minutes": args.minutes,
              "scale": [int(x) for x in args.scale.split(",") if x]}
    ctx = run_steps(config, only=args.step, upto=args.upto)
    paths = report.write(ctx, args.out)
    report.print_summary(ctx, paths)
    sys.exit(0 if all(r.passed for r in ctx.results) else 1)


if __name__ == "__main__":
    main()
