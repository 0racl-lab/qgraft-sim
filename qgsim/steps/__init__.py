# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""
The stepped test. Steps 1-10 share one world and build on each other; 11-13 build their
own; 14 audits everything. Each step records checks (pass/fail), notes and findings.
"""

import importlib
import time

STEP_MODULES = [
    "s01_genesis", "s02_models", "s03_nodes", "s04_requests", "s05_sessions",
    "s06_receipts", "s07_checks", "s08_failover", "s09_evolution", "s10_economics",
    "s11_calibrate", "s12_scale", "s13_live", "s14_exhaustion", "s15_audit",
]


class StepResult:
    def __init__(self, number, title):
        self.number = number
        self.title = title
        self.checks = []          # (name, passed, detail)
        self.notes = []
        self.data = {}
        self.skipped = None
        self.seconds = 0.0

    @property
    def passed(self):
        return all(ok for _, ok, _ in self.checks)


class Context:
    def __init__(self, config):
        self.config = config
        self.world = None
        self.results = []
        self.findings = {}        # id -> dict(title, detail, step, fix)
        self.shared = {}
        self.current = None
        self.verbose = config.get("verbose", True)

    # recording helpers used by steps
    def check(self, name, ok, detail=""):
        self.current.checks.append((name, bool(ok), str(detail)))
        if self.verbose:
            mark = "PASS" if ok else "FAIL"
            print(f"    [{mark}] {name}" + (f"  ({detail})" if detail else ""))
        return ok

    def note(self, text):
        self.current.notes.append(text)
        if self.verbose:
            print(f"      - {text}")

    def finding(self, fid, title, detail, fix):
        if fid not in self.findings:
            self.findings[fid] = {"title": title, "detail": detail, "fix": fix, "step": self.current.number}
            if self.verbose:
                print(f"    [FINDING {fid}] {title}")

    def invariants(self, label=""):
        inv = self.world.invariants()
        self.check("QU conserved: minted = balances + burned", inv["QU conserved (minted = balances + burned)"])
        self.check("no account below zero", inv["no negative balances"])
        if "recheck_fee" in self.world.contract.fixes:
            self.check("contract holds exactly what it owes", inv["contract holds exactly what it owes"])
        else:
            self.check("contract balance = what it owes, minus only the BEGIN_EPOCH re-check fees",
                       inv["shortfall explained by BEGIN_EPOCH re-check fees"],
                       f"shortfall {inv['shortfall']:,} QU")
        return inv


def run_steps(config, only=None, upto=None):
    ctx = Context(config)
    last = upto or (only if only else len(STEP_MODULES))
    for n, name in enumerate(STEP_MODULES, start=1):
        if n > last:
            break
        mod = importlib.import_module(f"qgsim.steps.{name}")
        res = StepResult(n, mod.TITLE)
        ctx.current = res
        quiet = only is not None and n != only and n < 11
        if only is not None and n != only and n >= 11:
            continue
        saved = ctx.verbose
        ctx.verbose = saved and not quiet
        if ctx.verbose:
            print(f"\nStep {n:02d}  {mod.TITLE}")
            print(f"    {mod.SUMMARY}")
        t0 = time.time()
        try:
            mod.run(ctx)
        except Exception as e:                       # a crash is a failed check, not a lost report
            import traceback
            ctx.check(f"step ran without crashing", False, f"{type(e).__name__}: {e}")
            if ctx.verbose:
                traceback.print_exc()
        res.seconds = time.time() - t0
        ctx.verbose = saved
        if not quiet:
            ctx.results.append(res)
    return ctx
