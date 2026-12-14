# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""
backends.py - what actually produces an answer.

  ternary   QGraft's own integer-only ternary model (the prototype's arithmetic
            model). Bit-identical on every machine, lineage seeds supported, so peer
            checks and computor checks recompute for real.
  fake      Deterministic stand-in for a 2B chat model: text and token count come
            from the input hash. Costs nothing, so hundreds of nodes fit on a laptop.
            Speed is simulated from a node profile (see scale.py).
  openai    Any OpenAI-compatible server: Ollama, llama.cpp, bitnet.cpp, OpenRouter.
            Real text and real timings. Not bit-identical across machines, so checks
            that compare outputs are reported as "not verifiable on this backend".
"""

import json
import os
import time
import urllib.request

import numpy as np

from .crypto import h
from .engine import ternary_lm as T
from .engine import evolve as E

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine", "model", "model.npz")

_WORDS = ("qubic node answer token model ternary oracle session receipt graft seed lineage "
          "check peer computor epoch quorum bond route verify signal market data proof").split()


def load_ternary_base():
    with np.load(MODEL_PATH) as f:
        w = [f["w0"], f["w1"], f["w2"]]
    for x in w:
        if x.dtype != np.int8 or not np.isin(x, (-1, 0, 1)).all():
            raise ValueError("model weights must be int8 ternary")
    return w


def output_hash(spec_hash, input_hash, text):
    return h("output", spec_hash, input_hash, text)


def output_commit(out_hash, tokens):
    """Matches SubmitAnswer / receipt commitments: covers the answer AND the tokens billed."""
    return h("commit", out_hash, tokens)


class TernaryBackend:
    name = "ternary"
    deterministic = True

    def __init__(self):
        self.base = load_ternary_base()
        self.spec_hash = h("spec", E.weights_hash(self.base))
        self._cache = {(): self.base}
        self.calls = 0

    def weights(self, seeds=()):
        key = tuple(seeds)
        if key not in self._cache:
            self._cache[key] = E.rebuild(self.base, list(key))
            if len(self._cache) > 64:
                self._cache.pop(next(iter(k for k in self._cache if k)))
        return self._cache[key]

    def run(self, prompt, max_tokens, seeds=()):
        """Returns (text, tokens). Prompts look like '23+45=' or, for QPI div/mod, '23/05=' and '23%05='."""
        self.calls += 1
        if not (len(prompt) == 6 and prompt[2] in "+-/%" and prompt[5] == "="):
            return "", 1
        out = T.generate(self.weights(seeds), [prompt])[0]
        return out[:max_tokens], min(len(out), max_tokens)


class FakeBackend:
    name = "fake"
    deterministic = True

    def __init__(self, label="stand-in-2b"):
        self.spec_hash = h("spec", label)
        self.calls = 0

    def run(self, prompt, max_tokens, seeds=()):
        self.calls += 1
        d = h("fake-gen", prompt, tuple(seeds).__repr__())
        tokens = min(max_tokens, 40 + int.from_bytes(d[:2], "little") % 220)
        words = [_WORDS[d[i % 32] % len(_WORDS)] for i in range(min(tokens, 12))]
        return " ".join(words) + f" …[{tokens} tokens]", tokens


class OpenAICompatBackend:
    name = "openai"
    deterministic = False

    def __init__(self, base_url=None, model=None, api_key=None, timeout=60):
        self.base_url = (base_url or os.environ.get("QGSIM_OPENAI_URL", "http://localhost:11434/v1")).rstrip("/")
        self.model = model or os.environ.get("QGSIM_OPENAI_MODEL", "qwen2.5:0.5b")
        self.api_key = api_key or os.environ.get("QGSIM_OPENAI_KEY", "")
        self.timeout = timeout
        self.spec_hash = h("spec", self.base_url, self.model)
        self.calls = 0
        self.last_timing = None

    def run(self, prompt, max_tokens, seeds=()):
        self.calls += 1
        body = json.dumps({"model": self.model, "messages": [{"role": "user", "content": prompt}],
                           "max_tokens": max_tokens, "temperature": 0, "seed": 0}).encode()
        req = urllib.request.Request(self.base_url + "/chat/completions", data=body,
                                     headers={"Content-Type": "application/json",
                                              **({"Authorization": f"Bearer {self.api_key}"} if self.api_key else {})})
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            data = json.loads(r.read())
        dt = time.time() - t0
        text = data["choices"][0]["message"]["content"] or ""
        tokens = int(data.get("usage", {}).get("completion_tokens") or max(1, len(text.split())))
        self.last_timing = (dt, tokens)
        return text, tokens


def make_backend(kind):
    if kind == "ternary":
        return TernaryBackend()
    if kind == "fake":
        return FakeBackend()
    if kind == "openai":
        return OpenAICompatBackend()
    raise ValueError(kind)
