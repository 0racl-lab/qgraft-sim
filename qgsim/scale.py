# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""
scale.py - discrete-event simulation of QGraft routing at network scale.

Every session, message, settlement, sample, reveal, peer check and computor vote still
goes through the contract mirror. What is simulated is TIME: each node has a number of
parallel generation slots and a speed per slot (the node profile), users think between
messages, nodes fail, and a few nodes cheat.

The node profile defaults to assumptions for a Bob-class machine running a 2B ternary
model on CPU; step 11 replaces them with measurements when a real backend is available.
"""

import heapq
import math
import random
import time
from collections import Counter

from .world import World
from . import contract as C
from .crypto import h
from .backends import FakeBackend

DEFAULT_PROFILE = {
    "slots": 4,              # parallel generations per node
    "stream_tps": 12.5,      # tokens/s per generation  -> 50 tokens/s per node
    "ttft_base": 0.35,       # prompt processing before the first token (s)
    "source": "assumed (Bob-class 4-core CPU, 2B ternary model)",
}


def guardians_layout(n):
    """One operator with 30 nodes (like the epoch-243 snapshot), some 5-node operators, the rest single."""
    layout = [("big-op", min(30, n))]
    rest = n - layout[0][1]
    mids = max(0, int(rest * 0.2) // 5)
    layout += [(f"mid-op-{i}", 5) for i in range(mids)]
    rest -= mids * 5
    layout += [(f"solo-{i}", 1) for i in range(rest)]
    return layout


def pct(values, p):
    if not values:
        return float("nan")
    v = sorted(values)
    k = min(len(v) - 1, max(0, int(math.ceil(p / 100 * len(v))) - 1))
    return v[k]


def run_scale(n_nodes, minutes=10, profile=None, settle_every=8, fixes=(), seed="scale",
              utilisation=0.6, fail_share=0.03, cheat_share=0.02, tick_seconds=2.0,
              think_mean=15.0, timeout=10.0, max_tokens=256, op_cap_bps=2500, max_sessions=None,
              verbose=False):
    t_wall = time.time()
    prof = dict(DEFAULT_PROFILE)
    prof.update(profile or {})
    rng = random.Random(f"{seed}-{n_nodes}-{settle_every}")
    w = World(seed=f"{seed}-{n_nodes}", faulty_share=0.1, sig_kind="fast", fixes=fixes)
    c = w.contract
    c.maxOperatorShareBps = op_cap_bps

    # one active model on the fake 2B backend
    proposer = h("scale-proposer")
    w.fund(proposer, 10 ** 12)
    big = FakeBackend()
    shards = [w.oracles.host_sized(f"s{i}", 50 * 2 ** 20) for i in range(25)]
    out = c.invoke("ProposeModel", proposer, c.modelDeposit + 25 * w.oracles.content_fee, shardSha256=shards,
                   shardCount=25, specHash=big.spec_hash, creator=h("scale-creator"), creatorBps=0,
                   licence=C.LICENCE_APACHE2, shortName="stand-in-2b")
    mid = out["modelId"]
    w.advance(3)
    if not c.contentReadEnabled:
        if w.confirm_shards(mid) is None:          # v6: tallied at the epoch end
            w.end_epoch()
    c.SetShareholderProposal(C.VAR_ACTIVATE_MODEL, mid)
    w.end_epoch()
    w.backends[mid] = big

    # nodes in a Guardians-like operator layout
    for op, count in guardians_layout(n_nodes):
        w.operator(op)
        for j in range(count):
            agent, _ = w.add_node(f"{op}-n{j}", op, bond=2 * c.minBond)
            agent.b["settle_every"] = settle_every
            c.invoke("SetHosting", agent.id, modelId=mid, askPerKiloToken=2000 + rng.randrange(0, 500))
            if max_sessions is not None:
                c.invoke("SetCapacity", agent.id, maxSessions=max_sessions)
    nodes = list(w.nodes)
    cheaters = set(rng.sample(range(len(nodes)), max(1, int(cheat_share * len(nodes)))))
    for i in cheaters:
        nodes[i].b["wrong_rate"] = 0.2
    slots = {n.index: [0.0] * prof["slots"] for n in nodes}

    node_tps = prof["slots"] * prof["stream_tps"]
    mean_tokens = 150.0
    msg_rate = utilisation * n_nodes * node_tps / mean_tokens
    mean_msgs = 8.0
    user_rate = msg_rate / mean_msgs
    horizon = minutes * 60.0
    arrive_until = horizon * 0.85

    ev = []
    seq = [0]

    def push(t, kind, *data):
        seq[0] += 1
        heapq.heappush(ev, (t, seq[0], kind, data))

    t = rng.expovariate(user_rate)
    while t < arrive_until:
        push(t, "arrive")
        t += rng.expovariate(user_rate)
    for i in rng.sample(range(len(nodes)), int(fail_share * len(nodes))):
        push(rng.uniform(0.1, 0.8) * horizon, "fail", i)
    k = 30.0
    while k < horizon:
        push(k, "duties")
        k += 30.0

    m = Counter()
    ttft, latency, failover, share_samples = [], [], [], []
    tokens_delivered = 0
    users = {}
    caught_at = {}
    tx0 = dict(c.tx_count)
    comp_tx0 = w.computors.tx

    def sync(now):
        target = int(now / tick_seconds) + 1
        if target > c.tick:
            w.advance(target - c.tick)

    def end_session(u):
        """Normal end: node settles what's left, then closes as host (frees its slot at once)."""
        node = u.node()
        if node.b["online"]:
            node.settle(u.session)
            c.invoke("CloseSession", node.id, sessionId=u.session)
            c.invoke("FinalizeSession", node.id, reward=c.keeper_fee(), sessionId=u.session)
        else:
            u.close()

    def open_for(u, now, exclude=C.NONE):
        out = u.open_session(mid, 400_000, 3000, exclude=exclude)
        if out["returnCode"] != C.OK:
            m["turned_away"] += 1
            push(now + 5.0, "retry_open", u.label)
            return False
        if out.get("capRelaxed"):
            m["cap_relaxed"] += 1
        return True

    peaks = {}
    while ev:
        now, _, kind, data = heapq.heappop(ev)
        if now > horizon:
            break
        sync(now)
        if kind == "arrive":
            u = w.user(f"u{len(users)}", funds=10 ** 7, sig_kind="fast")
            u.left = rng.randint(4, 12)
            u.fail_start = None
            users[u.label] = u
            if open_for(u, now):
                push(now, "send", u.label)
        elif kind == "retry_open":
            u = users[data[0]]
            if open_for(u, now, getattr(u, "exclude", C.NONE)):
                push(now, "send", u.label)
        elif kind == "send":
            u = users[data[0]]
            node = u.node()
            if not node.b["online"]:
                push(now + timeout, "failover", u.label, now)
                continue
            sl = slots[node.index]
            j = min(range(len(sl)), key=sl.__getitem__)
            start = max(now, sl[j])
            text = u.chat(f"{u.label} message {u.left}", max_tokens)
            if text is None:
                m["rejected"] += 1
                end_session(u)
                continue
            toks = int(text.rsplit("[", 1)[1].split(" ")[0])
            first = start + prof["ttft_base"]
            done = first + toks / prof["stream_tps"]
            sl[j] = done
            began = u.fail_start if u.fail_start is not None else now
            ttft.append(first - now)
            if u.fail_start is not None:
                failover.append(first - u.fail_start)
                u.fail_start = None
            latency.append(done - began)
            tokens_delivered += toks
            m["replies"] += 1
            push(done, "done", u.label)
        elif kind == "done":
            u = users[data[0]]
            u.left -= 1
            if u.left > 0:
                push(now + rng.expovariate(1.0 / think_mean), "send", u.label)
            else:
                end_session(u)
                m["sessions_completed"] += 1
        elif kind == "failover":
            u, sent = users[data[0]], data[1]
            m["failovers"] += 1
            u.fail_start = sent
            dead = u.node().index
            u.close()
            u.exclude = dead
            attempts = 0
            while attempts < 10:
                attempts += 1
                out = u.open_session(mid, 400_000, 3000, exclude=dead)
                if out["returnCode"] != C.OK:
                    break
                if out["nodeIndex"] != dead:
                    break
                m["failover_back_to_dead_node"] += 1
                u.close()
            if out["returnCode"] == C.OK:
                push(now, "send", u.label)
            else:
                push(now + 5.0, "retry_open", u.label)
        elif kind == "fail":
            nodes[data[0]].b["online"] = False
            m["nodes_failed"] += 1
        elif kind == "duties":
            done = w.run_duties(rounds=2)
            m.update({f"duty_{k}": v for k, v in done.items()})
            for name in ("sessions", "checks", "samples", "requests"):      # peak live entries, for sizing the rings
                ring = getattr(c, name)
                live = sum(1 for r in ring.slots.values() if ring.live(r))
                peaks[name] = max(peaks.get(name, 0), live)
            peaks["votes"] = max(peaks.get("votes", 0), len(c.votes))
            for sid, s in c.sessions.items():
                if s.status == C.SESSION_CLOSING and c.tick >= s.finalizeTick:
                    c.invoke("FinalizeSession", h("keeper"), reward=c.keeper_fee(), sessionId=sid)
            total = c.totalOpenSessions
            if total:
                share_samples.append(max(op.openSessions for op in c.operators) / total)
            for i in cheaters:
                if c.nodes[nodes[i].index].failed and i not in caught_at:
                    caught_at[i] = now

    # wrap up: settle and run duties so every sample is accounted for
    w.run_duties(rounds=3)                      # reveals and peer checks still inside their windows
    w.advance(C.REVEAL_WINDOW_TICKS + 2)
    w.run_duties(rounds=3)                      # whatever is left now expires or goes to computors
    tx = {k: v - tx0.get(k, 0) for k, v in c.tx_count.items() if v - tx0.get(k, 0)}
    computor_tx = w.computors.tx - comp_tx0
    for name in ("AttestCheck",):
        tx.pop(name, None)
    replies = max(1, m["replies"])
    big_op = c.operators[0]
    res = {
        "nodes": n_nodes,
        "operators": len(c.operators),
        "settle_every": settle_every,
        "op_cap_bps": op_cap_bps,
        "max_sessions": max_sessions or c.nodes[0].maxSessions,
        "sim_minutes": minutes,
        "wall_seconds": round(time.time() - t_wall, 1),
        "profile": prof,
        "users": len(users),
        "replies": m["replies"],
        "tokens": tokens_delivered,
        "tokens_per_s": round(tokens_delivered / horizon, 1),
        "capacity_tokens_per_s": round(n_nodes * node_tps, 1),
        "ttft_p50": round(pct(ttft, 50), 2), "ttft_p95": round(pct(ttft, 95), 2), "ttft_p99": round(pct(ttft, 99), 2),
        "reply_p50": round(pct(latency, 50), 1), "reply_p95": round(pct(latency, 95), 1),
        "turned_away": m["turned_away"],
        "nodes_failed": m["nodes_failed"],
        "failovers": m["failovers"],
        "failovers_recovered": len(failover),
        "failover_p50": round(pct(failover, 50), 1), "failover_p95": round(pct(failover, 95), 1),
        "failover_back_to_dead_node": m["failover_back_to_dead_node"],
        "tx_by_kind": tx,
        "user_node_tx": sum(tx.values()),
        "user_node_tx_per_1000_replies": round(sum(tx.values()) / replies * 1000),
        "computor_tx": computor_tx,
        "computor_tx_per_1000_replies": round(computor_tx / replies * 1000),
        "peer_checks": m["duty_peer_agreed"] + m["duty_peer_disputed"],
        "peer_silent": m["duty_peer_silent"],
        "computor_decided": m["duty_server_right"] + m["duty_server_slashed"],
        "disputes": m["duty_peer_disputed"],
        "cheaters": len(cheaters),
        "cheaters_caught": len(caught_at),
        "wrongly_slashed": sum(1 for i, n in enumerate(nodes) if c.nodes[n.index].failed
                               and i not in cheaters and n.b["online"]),
        "minutes_to_catch_p50": round(pct([t / 60 for t in caught_at.values()], 50), 1) if caught_at else None,
        "max_operator_share": round(max(share_samples), 3) if share_samples else 0,
        "big_operator_node_share": round(c.operators[0].nodes / n_nodes, 3),
        "cap_relaxed": m["cap_relaxed"],
        "ring_peaks": dict(peaks),
        "checks_overwritten": c.checks.overwritten_live,
        "samples_overwritten": c.samples.overwritten_live,
        "votes_evicted_live": c.votes_evicted_live,
        "checks_skipped": c.checksSkipped,
        "samples_skipped": c.samplesSkipped,
        "full_refusals": dict(c.full_refusals),
        "invariants": w.invariants(),
    }
    return res
