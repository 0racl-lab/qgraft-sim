# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""Ground truth for the toy QPI generator, taken from compiled QPI code.

The expected answer for every div/mod task comes from compiling table.cpp,
which uses QPI's div and mod (qpi/qpi_divmod.h, the same definitions as
QGraft's mock QPI), and running it. Python never decides what is right.
The table is cached in qpi/table.txt with the hash of the sources it was built
from; without a C++ compiler the cached table is used.
"""
import hashlib
import os
import shutil
import subprocess
import tempfile

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "qpi")
SOURCES = ("qpi_divmod.h", "table.cpp")
CACHE = os.path.join(HERE, "table.txt")
_TABLE = None
SOURCE = None   # "compiled" or "cached"


def _sources_hash():
    h = hashlib.sha256()
    for name in SOURCES:
        with open(os.path.join(HERE, name), "rb") as f:
            h.update(f.read())
    return h.hexdigest()


def _compile_and_run():
    cxx = shutil.which("g++") or shutil.which("clang++")
    if not cxx:
        return None
    with tempfile.TemporaryDirectory() as d:
        exe = os.path.join(d, "table")
        subprocess.run([cxx, "-std=c++17", "-O1", "-I", HERE, os.path.join(HERE, "table.cpp"), "-o", exe],
                       check=True, capture_output=True)
        return subprocess.run([exe], check=True, capture_output=True, text=True).stdout


def table():
    """{(a, b): (div, mod)} for a, b in 0..99."""
    global _TABLE, SOURCE
    if _TABLE is not None:
        return _TABLE
    want = _sources_hash()
    text = None
    if os.path.exists(CACHE):
        with open(CACHE) as f:
            head, _, body = f.read().partition("\n")
        if head == want:
            text, SOURCE = body, "cached"
    if text is None:
        text = _compile_and_run()
        if text is None:
            raise RuntimeError("no C++ compiler and no up-to-date qpi/table.txt")
        SOURCE = "compiled"
        with open(CACHE, "w") as f:
            f.write(want + "\n" + text)
    _TABLE = {}
    for line in text.split("\n"):
        if line.strip():
            a, b, q, r = map(int, line.split())
            _TABLE[(a, b)] = (q, r)
    return _TABLE
