# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""
oracles.py - local stand-ins for the ContentRead and HttpRead Oracle Machines.

Same shape as the proposed oracles (github.com/0racl-lab/qubic-oracle-designs):
  * the contract pays a query fee, which is destroyed (burned), never paid to anyone;
  * the reply arrives later through a notification callback;
  * ContentRead answers "is there a file with this SHA-256, and how big is it";
  * HttpRead answers an approved endpoint's value pinned to a timestamp.
"""

from .crypto import h


class Oracles:
    def __init__(self, ledger, content_fee=10_000, http_fee=10_000, delay_ticks=2):
        self.ledger = ledger
        self.content_fee = content_fee
        self.http_fee = http_fee
        self.delay_ticks = delay_ticks
        self.contract = None
        self.files = {}              # sha256 -> size (what node operators actually host)
        self.endpoints = {}          # name -> (value, timestamp)
        self.pending = []            # (due_tick, callback, queryId, success, reply)
        self.next_id = 1
        self.fees_destroyed = 0
        self.queries = {"content": 0, "http": 0}

    def host_file(self, data):
        sha = h("sha256-standin", data)
        self.files[sha] = len(data)
        return sha

    def host_sized(self, label, size):
        """Register a file by size without holding its bytes (for big model shards)."""
        sha = h("sha256-standin", label)
        self.files[sha] = size
        return sha

    def drop_file(self, sha):
        self.files.pop(sha, None)

    def _pay(self, fee):
        if self.ledger.balance(self.contract.ADDRESS) < fee:
            return False
        self.ledger.burn(self.contract.ADDRESS, fee)
        self.fees_destroyed += fee
        return True

    def query_content(self, sha, max_size, callback, payer_is_contract_balance=False):
        if not self._pay(self.content_fee):
            return -1
        qid = self.next_id
        self.next_id += 1
        self.queries["content"] += 1
        size = self.files.get(sha)
        ok = size is not None and size <= max_size
        self.pending.append((self.contract.tick + self.delay_ticks, callback, qid, ok,
                             {"size": size} if ok else None))
        return qid

    def query_http(self, query, callback):
        if not self._pay(self.http_fee):
            return -1
        qid = self.next_id
        self.next_id += 1
        self.queries["http"] += 1
        ep = self.endpoints.get(query)
        ok = ep is not None
        self.pending.append((self.contract.tick + self.delay_ticks, callback, qid, ok,
                             {"value": ep[0], "timestamp": ep[1]} if ok else None))
        return qid

    def deliver(self, tick):
        due = [p for p in self.pending if p[0] <= tick]
        self.pending = [p for p in self.pending if p[0] > tick]
        for _, cb, qid, ok, reply in due:
            cb(qid, ok, reply)
        return len(due)
