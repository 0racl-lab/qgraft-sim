# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""
live.py - real network path on localhost.

Each node runs a small HTTP server in its own thread. Users reach nodes only over HTTP
(the off-chain path); the contract mirror stays in-process as "the chain". One node is
killed mid-conversation to measure real failover time on this machine.
"""

import json
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOCK = threading.Lock()          # the contract mirror and agents aren't thread-safe


def _enc(obj):
    if isinstance(obj, bytes):
        return {"__b": obj.hex()}
    if isinstance(obj, (list, tuple)):
        return [_enc(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _enc(v) for k, v in obj.items()}
    return obj


def _dec(obj):
    if isinstance(obj, dict):
        if set(obj) == {"__b"}:
            return bytes.fromhex(obj["__b"])
        return {k: _dec(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_dec(x) for x in obj]
    return obj


class NodeServer:
    def __init__(self, agent):
        self.agent = agent
        agent_ref = agent

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = _dec(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                with LOCK:
                    if self.path == "/chat":
                        out = agent_ref.chat(body["sid"], body["prompt"], body["max_tokens"])
                    elif self.path == "/receipt":
                        agent_ref.accept_receipt(body["sid"], body["reply"], tuple(body["state"]), body["sig"])
                        out = {"ok": True}
                    else:
                        out = None
                data = json.dumps(_enc(out)).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def kill(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.agent.b["online"] = False


class RemoteNode:
    """What a user sees: a node reachable only over HTTP."""

    def __init__(self, port, timeout=3.0):
        self.url = f"http://127.0.0.1:{port}"
        self.timeout = timeout
        self.calls = 0
        self.seconds = 0.0

    def _post(self, path, obj):
        data = json.dumps(_enc(obj)).encode()
        req = urllib.request.Request(self.url + path, data=data, headers={"Content-Type": "application/json"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return _dec(json.loads(r.read()))
        finally:
            self.calls += 1
            self.seconds += time.time() - t0

    def chat(self, sid, prompt, max_tokens):
        try:
            return self._post("/chat", {"sid": sid, "prompt": prompt, "max_tokens": max_tokens})
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError):
            return None

    def accept_receipt(self, sid, reply, state, sig):
        try:
            self._post("/receipt", {"sid": sid, "reply": reply, "state": list(state), "sig": sig})
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError):
            pass
