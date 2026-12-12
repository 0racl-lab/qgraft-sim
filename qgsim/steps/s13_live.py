# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
import time

from qgsim import contract as C
from qgsim.world import World
from qgsim.backends import make_backend, MODEL_PATH
from qgsim.crypto import h


def _read(path):
    with open(path, "rb") as f:
        return f.read()
from qgsim.live import NodeServer, RemoteNode
from qgsim.scale import pct

TITLE = "Live: real HTTP nodes on this machine, one killed mid-chat"
SUMMARY = ("Nodes run as HTTP servers on localhost; users reach them only over the network. "
           "Measures real per-message latency and real failover time. Run with --live.")


def run(ctx):
    if not ctx.config.get("live"):
        ctx.current.skipped = "run with --live to start real HTTP nodes on localhost"
        if ctx.verbose:
            print("    skipped: " + ctx.current.skipped)
        return
    n_nodes = ctx.config.get("live_nodes", 4)
    kind = "openai" if ctx.config.get("backend") == "openai" else "ternary"
    w = World(seed="live", sig_kind="ed25519", fixes=("open_exclude",) + tuple(ctx.config.get("fixes", ())))
    c = w.contract
    be = make_backend(kind)
    proposer = h("live-proposer")
    w.fund(proposer, 10 ** 11)
    sha = w.oracles.host_file(_read(MODEL_PATH))
    out = c.invoke("ProposeModel", proposer, c.modelDeposit + w.oracles.content_fee, shardSha256=[sha], shardCount=1,
                   specHash=be.spec_hash, creator=h("live-creator"), creatorBps=0, licence=C.LICENCE_MIT,
                   shortName="live-model")
    mid = out["modelId"]
    w.advance(3)
    if not c.contentReadEnabled:
        if w.confirm_shards(mid) is None:          # v6: tallied at the epoch end
            w.end_epoch()
    c.SetShareholderProposal(C.VAR_ACTIVATE_MODEL, mid)
    w.end_epoch()
    w.backends[mid] = be
    servers = []
    w.user_view = {}
    for i in range(n_nodes):
        w.operator(f"live-op-{i}")
        agent, _ = w.add_node(f"live-node-{i}", f"live-op-{i}", bond=2 * c.minBond)
        c.invoke("SetHosting", agent.id, modelId=mid, askPerKiloToken=1000)
        srv = NodeServer(agent)
        servers.append(srv)
        w.user_view[agent.index] = RemoteNode(srv.port)
    ctx.check(f"{n_nodes} HTTP nodes listening on localhost", all(s.port for s in servers),
              ", ".join(str(s.port) for s in servers))

    users = [w.user(f"live-user-{i}") for i in range(3)]
    lat, fail_t, answered = [], None, 0
    killed = None
    for u in users:
        u.open_session(mid, 100_000, 2000, exclude=C.NONE)
    for k in range(10):
        for j, u in enumerate(users):
            prompt = f"{10 + 7 * k % 80:02d}+{11 + 5 * j:02d}=" if kind == "ternary" else f"Question {k}: name a prime above {k * 10}."
            if j == 0 and k == 5 and killed is None:
                idx = c.sessions[u.session].nodeIndex
                killed = next(s for s in servers if s.agent.index == idx)
                killed.kill()
            t0 = time.time()
            text = u.chat(prompt, 3 if kind == "ternary" else 64)
            if text is None:
                dead = c.sessions[u.session].nodeIndex
                u.close()
                u.open_session(mid, 100_000, 2000, exclude=dead)
                text = u.chat(prompt, 3 if kind == "ternary" else 64)
                fail_t = time.time() - t0
                ctx.check("user failed over to another live node and got its answer", text is not None,
                          f"{fail_t * 1000:.0f} ms including the refused connection")
            else:
                lat.append(time.time() - t0)
            answered += text is not None
    ctx.check("all 30 messages answered over HTTP", answered == 30)
    ctx.note(f"per-message round trip incl. signing: p50 {pct(lat, 50) * 1000:.0f} ms, p95 {pct(lat, 95) * 1000:.0f} ms "
             f"({kind} backend)")
    for srv in servers:
        if srv is not killed:
            for sid in list(srv.agent.sessions):
                srv.agent.settle(sid)
    done = w.run_duties()
    w.advance(C.PEER_WINDOW_TICKS + 1)                 # the killed node can't do its peer checks
    done.update(w.run_duties())
    ctx.check("samples from live sessions revealed and checked", done.get("server_slashed", 0) == 0, dict(done))
    ctx.check("QU conserved in the live run", w.ledger.conserved())
    ctx.current.data["live"] = {"p50_ms": round(pct(lat, 50) * 1000), "p95_ms": round(pct(lat, 95) * 1000),
                                "failover_ms": round((fail_t or 0) * 1000), "backend": kind, "nodes": n_nodes}
    for srv in servers:
        if srv is not killed:
            srv.kill()
