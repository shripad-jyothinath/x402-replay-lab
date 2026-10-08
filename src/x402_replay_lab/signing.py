"""Canonical signing for lab payment payloads.

Real x402 payloads are signed with EIP-712 and settled with EIP-3009
`transferWithAuthorization`. This lab uses HMAC-SHA256 over canonical JSON so
the whole thing runs offline. The verification order is the part being studied,
not the signature scheme.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Iterable

# The legacy field set: everything except the resource being paid for.
# This is the bug from the free-riding paper, reproduced in one line.
LEGACY_FIELDS: tuple[str, ...] = (
    "nonce",
    "payTo",
    "amount",
    "asset",
    "network",
)

# The bound field set: the resource is part of what was signed.
BOUND_FIELDS: tuple[str, ...] = LEGACY_FIELDS + ("resource",)


def canonical(payload: dict, fields: Iterable[str] | None = None) -> bytes:
    selected = (
        {name: payload[name] for name in fields} if fields is not None else payload
    )
    return json.dumps(selected, sort_keys=True, separators=(",", ":")).encode()


def sign(payload: dict, secret: bytes, fields: Iterable[str] | None = None) -> str:
    return hmac.new(secret, canonical(payload, fields), hashlib.sha256).hexdigest()


def verify(
    payload: dict,
    signature: str,
    secret: bytes,
    fields: Iterable[str] | None = None,
) -> bool:
    expected = sign(payload, secret, fields)
    return hmac.compare_digest(expected, signature)
