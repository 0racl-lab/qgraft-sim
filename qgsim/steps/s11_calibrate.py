# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
import os
import platform
import threading
import time

from qgsim.backends import TernaryBackend, OpenAICompatBackend
from qgsim.scale import DEFAULT_PROFILE

TITLE = "Calibrate: measure this machine and the chosen backend"
SUMMARY = ("Times the integer engine here, and the real model if one is configured, so step 12's node "
           "profile is measured rather than assumed where possible.")


def run(ctx):
    ctx.note(f"machine: {platform.machine()}, {os.cpu_count()} CPU threads, Python {platform.python_version()}")
    tern = TernaryBackend()
    prompts = [f"{a:02d}+{b:02d}=" for a, b in zip(range(10, 90, 4), range(15, 95, 4))]
    t0 = time.time()
    for _ in range(5):
        for p in prompts:
            tern.run(p, 3)
    dt = time.time() - t0
    n = 5 * len(prompts)
    ctx.check("ternary integer engine runs here", dt > 0, f"{n} answers in {dt:.2f}s = {n / dt:.0f} answers/s")
    a = [tern.run(p, 3)[0] for p in prompts]
    b = [TernaryBackend().run(p, 3)[0] for p in prompts]
    ctx.check("two separate engine instances give bit-identical answers", a == b)

    profile = dict(DEFAULT_PROFILE)
    if ctx.config.get("backend") == "openai":
        be = OpenAICompatBackend()
        try:
            t0 = time.time()
            be.run("Say OK.", 1)
            ttft = time.time() - t0
            t0 = time.time()
            _, toks = be.run("Explain in one paragraph what a blockchain oracle does.", 128)
            stream_tps = toks / max(1e-6, time.time() - t0 - ttft)
            res = []

            def one():
                res.append(be.run("List five uses for a ternary language model.", 96)[1])
            t0 = time.time()
            th = [threading.Thread(target=one) for _ in range(4)]
            [x.start() for x in th]
            [x.join() for x in th]
            node_tps = sum(res) / (time.time() - t0)
            profile = {"slots": max(1, round(node_tps / max(stream_tps, 1e-6))), "stream_tps": round(stream_tps, 1),
                       "ttft_base": round(ttft, 2), "source": f"measured: {be.model} at {be.base_url}"}
            ctx.check("real model measured", True,
                      f"first token ~{ttft:.2f}s, {stream_tps:.1f} tok/s per stream, {node_tps:.1f} tok/s with 4 at once")
        except Exception as e:                        # no server running: keep the assumed profile
            ctx.note(f"couldn't reach {be.base_url} ({type(e).__name__}); keeping the assumed profile")
    node_tps = profile["slots"] * profile["stream_tps"]
    ctx.note(f"node profile for step 12: {profile['slots']} slots x {profile['stream_tps']} tok/s = {node_tps:g} tok/s per node, "
             f"first token after {profile['ttft_base']}s ({profile['source']})")
    ctx.shared["profile"] = profile
