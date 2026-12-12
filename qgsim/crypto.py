# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""
crypto.py - hashing and signatures for the simulation.

Stand-ins, clearly labelled:
  * h()        stands in for qpi.K12. It is SHA3-256 over a canonical encoding,
               so the structure (what is hashed, in what order) matches the
               contract even though the hash function differs.
  * Ed25519    stands in for Qubic's FourQ/SchnorrQ signatures. Same job: the user
               signs a receipt state, the contract checks it against the user's id.
               Pure Python (RFC 8032), no dependencies.
  * FastSigner a keyed-hash "signature" for large runs where thousands of Ed25519
               operations in pure Python would be slow. The contract mirror verifies
               it through a key registry. Simulation only: it is not a real signature.
"""

import hashlib
import os

ZERO = bytes(32)


def _enc(x):
    if isinstance(x, bytes):
        return x
    if isinstance(x, bool):
        return b"\x01" if x else b"\x00"
    if isinstance(x, int):
        return (x & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    if isinstance(x, str):
        return x.encode()
    raise TypeError(f"can't hash {type(x)}")


def h(*parts):
    """K12 stand-in over the concatenated canonical encoding of the parts."""
    m = hashlib.sha3_256()
    for p in parts:
        m.update(_enc(p))
    return m.digest()


def short(b):
    return b.hex()[:10]


# ----------------------------------------------------------------- Ed25519 (RFC 8032)
_p = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_d = -121665 * pow(121666, _p - 2, _p) % _p
_I = pow(2, (_p - 1) // 4, _p)


def _sha512(m):
    return hashlib.sha512(m).digest()


def _xrecover(y):
    xx = (y * y - 1) * pow(_d * y * y + 1, _p - 2, _p)
    x = pow(xx, (_p + 3) // 8, _p)
    if (x * x - xx) % _p != 0:
        x = (x * _I) % _p
    if x % 2 != 0:
        x = _p - x
    return x


_By = 4 * pow(5, _p - 2, _p) % _p
_B = (_xrecover(_By), _By, 1, _xrecover(_By) * _By % _p)


def _add(P, Q):
    x1, y1, z1, t1 = P
    x2, y2, z2, t2 = Q
    a = (y1 - x1) * (y2 - x2) % _p
    b = (y1 + x1) * (y2 + x2) % _p
    c = t1 * 2 * _d * t2 % _p
    dd = z1 * 2 * z2 % _p
    e, f, g, hh = b - a, dd - c, dd + c, b + a
    return (e * f % _p, g * hh % _p, f * g % _p, e * hh % _p)


def _mul(s, P):
    Q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            Q = _add(Q, P)
        P = _add(P, P)
        s >>= 1
    return Q


def _encode_point(P):
    x, y, z, _ = P
    zi = pow(z, _p - 2, _p)
    x, y = x * zi % _p, y * zi % _p
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def _decode_point(s):
    y = int.from_bytes(s, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    x = _xrecover(y)
    if (x & 1) != sign:
        x = _p - x
    P = (x, y, 1, x * y % _p)
    if (-x * x + y * y - 1 - _d * x * x * y * y) % _p != 0:
        raise ValueError("point not on curve")
    return P


def _eq(P, Q):
    x1, y1, z1, _ = P
    x2, y2, z2, _ = Q
    return (x1 * z2 - x2 * z1) % _p == 0 and (y1 * z2 - y2 * z1) % _p == 0


class Ed25519Signer:
    scheme = "ed25519"

    def __init__(self, seed=None):
        self.seed = seed or os.urandom(32)
        hh = _sha512(self.seed)
        a = int.from_bytes(hh[:32], "little")
        a &= (1 << 254) - 8
        a |= 1 << 254
        self._a = a
        self._prefix = hh[32:]
        self.public = _encode_point(_mul(a, _B))

    def sign(self, msg):
        r = int.from_bytes(_sha512(self._prefix + msg), "little") % _L
        R = _encode_point(_mul(r, _B))
        k = int.from_bytes(_sha512(R + self.public + msg), "little") % _L
        S = (r + k * self._a) % _L
        return R + S.to_bytes(32, "little")


def ed25519_verify(public, msg, sig):
    if len(sig) != 64 or len(public) != 32:
        return False
    try:
        A = _decode_point(public)
        R = _decode_point(sig[:32])
    except ValueError:
        return False
    S = int.from_bytes(sig[32:], "little")
    if S >= _L:
        return False
    k = int.from_bytes(_sha512(sig[:32] + public + msg), "little") % _L
    return _eq(_mul(S, _B), _add(R, _mul(k, A)))


# ----------------------------------------------------------------- fast stand-in
FAST_KEYS = {}      # public id -> secret, the "registry" the fast verifier uses


class FastSigner:
    scheme = "fast"

    def __init__(self, seed=None):
        self.seed = seed or os.urandom(32)
        self.public = h("fast-pub", self.seed)
        FAST_KEYS[self.public] = self.seed

    def sign(self, msg):
        return h("fast-sig", self.seed, msg) + h("fast-sig2", self.seed, msg)


def verify(public, msg, sig):
    """Signature check the contract mirror uses (qpi.signatureValidity stand-in)."""
    if public in FAST_KEYS:
        s = FAST_KEYS[public]
        return sig == h("fast-sig", s, msg) + h("fast-sig2", s, msg)
    return ed25519_verify(public, msg, sig)


def make_signer(kind, label, world_seed=b""):
    seed = h("key", world_seed, label)
    return Ed25519Signer(seed) if kind == "ed25519" else FastSigner(seed)
