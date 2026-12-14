#!/usr/bin/env python3
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""Train the simulation's ternary base model (qg-ternary-demo).

It learns addition and subtraction well and QPI's div and mod only a little,
so the evolution step has a real QPI skill to improve. Every div/mod answer in
its training data comes from compiled QPI code (qgsim/engine/qpi_ref.py).

    python3 tools/train_model.py            # writes qgsim/engine/model/model.npz
"""
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from qgsim.engine import ternary_lm as T  # noqa: E402

SEED = 7
STEPS = int(os.environ.get("STEPS", 20000))
QPI_SHARE = float(os.environ.get("QPI_SHARE", 0.06))
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "qgsim", "engine", "model", "model.npz")


def main():
    rng = np.random.default_rng(SEED)
    corpus = T.make_problems(rng, 30000, "mix", subtract_share=0.5, qpi_share=QPI_SHARE)
    t0 = time.time()
    base = T.train_base(rng, corpus, steps=STEPS, log_every=2000)
    fresh = np.random.default_rng(SEED + 1)
    for op in "+-/%":
        print(f"  {op}: {T.accuracy(base, T.make_problems(fresh, 1000, op)):.1%}")
    np.savez(OUT, w0=base[0], w1=base[1], w2=base[2])
    print(f"wrote {OUT} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
