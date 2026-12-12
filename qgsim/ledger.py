# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""
ledger.py - QU balances, transfers and burns.

The invariant every step checks:  minted == sum(balances) + burned.
QU is never created after genesis; it only moves or is destroyed.
"""


class LedgerError(Exception):
    pass


class Ledger:
    def __init__(self):
        self.balances = {}
        self.minted = 0
        self.minted_to = {}
        self.burned = 0
        self.names = {}

    def name(self, who, label):
        self.names[who] = label

    def label(self, who):
        return self.names.get(who, who.hex()[:8])

    def mint(self, who, amount):
        """Genesis only: give an account starting QU."""
        self.balances[who] = self.balances.get(who, 0) + amount
        self.minted_to[who] = self.minted_to.get(who, 0) + amount
        self.minted += amount

    def balance(self, who):
        return self.balances.get(who, 0)

    def transfer(self, src, dst, amount):
        if amount < 0:
            raise LedgerError("negative transfer")
        if amount == 0:
            return
        if self.balance(src) < amount:
            raise LedgerError(f"{self.label(src)} has {self.balance(src)}, needs {amount}")
        self.balances[src] -= amount
        self.balances[dst] = self.balances.get(dst, 0) + amount

    def burn(self, src, amount):
        if amount < 0:
            raise LedgerError("negative burn")
        if amount == 0:
            return
        if self.balance(src) < amount:
            raise LedgerError(f"{self.label(src)} can't burn {amount}")
        self.balances[src] -= amount
        self.burned += amount

    def conserved(self):
        return self.minted == sum(self.balances.values()) + self.burned

    def no_negative(self):
        return all(v >= 0 for v in self.balances.values())
