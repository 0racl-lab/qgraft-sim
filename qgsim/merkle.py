# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""
merkle.py - receipt leaves, roots and proofs, matching QGraft.h's RevealReceipt.

Leaf  = K12(sessionId, receiptIndex, inputHash, outputCommit, outputTokens)
Node  = K12(left, right)
The tree is padded with zero hashes to a power of two; the proof length is its depth.
"""

from .crypto import h, ZERO


def leaf(session_id, receipt_index, input_hash, output_commit, output_tokens):
    return h(session_id, receipt_index, input_hash, output_commit, output_tokens)


def _levels(leaves):
    n = 1
    while n < len(leaves):
        n *= 2
    level = list(leaves) + [ZERO] * (n - len(leaves))
    levels = [level]
    while len(level) > 1:
        level = [h(level[i], level[i + 1]) for i in range(0, len(level), 2)]
        levels.append(level)
    return levels


def root(leaves):
    if not leaves:
        return ZERO
    return _levels(leaves)[-1][0]


def proof(leaves, index):
    levels = _levels(leaves)
    out = []
    i = index
    for level in levels[:-1]:
        out.append(level[i ^ 1])
        i //= 2
    return out


def verify(leaf_hash, index, proof_list, expected_root):
    """Exactly the loop in RevealReceipt."""
    x = leaf_hash
    for sib in proof_list:
        x = h(x, sib) if index % 2 == 0 else h(sib, x)
        index //= 2
    return x == expected_root
