"""Client side of the handshake. It also keeps the last header it sent so the
demo can replay it without rebuilding anything."""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from .challenge import Challenge, PaymentEnvelope
from .gate import Mode
from .signing import BOUND_FIELDS, LEGACY_FIELDS, sign


@dataclass
class Attempt:
    status: int
    body: dict[str, Any]
    header: str | None = None
    challenge: Challenge | None = None
    sent: list[str] = field(default_factory=list)


def _get(url: str, headers: dict[str, str] | None = None) -> tuple[int, dict]:
    request = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


class LabClient:
    def __init__(
        self,
        secret: bytes,
        payer: str = "0xagent",
        *,
        mode: Mode = Mode.BOUND,
    ) -> None:
        self.secret = secret
        self.payer = payer
        self.mode = mode

    @property
    def signed_fields(self) -> tuple[str, ...]:
        return LEGACY_FIELDS if self.mode is Mode.LEGACY else BOUND_FIELDS

    def challenge_for(self, url: str) -> Challenge:
        """Ask for a quote without paying it."""
        status, body = _get(url)
        if status != 402:
            raise RuntimeError(f"expected 402, got {status}")
        return Challenge.from_dict(body["accepts"][0])

    def build_header(self, challenge: Challenge) -> str:
        payload = {
            **challenge.to_dict(),
            "payer": self.payer,
        }
        signature = sign(payload, self.secret, self.signed_fields)
        envelope = PaymentEnvelope(payload=payload, signature=signature)
        return base64.b64encode(json.dumps(envelope.to_dict()).encode()).decode()

    def pay(
        self,
        url: str,
        *,
        idempotency_key: str | None = None,
        header: str | None = None,
        challenge: Challenge | None = None,
    ) -> Attempt:
        status, body = _get(url)
        if status != 402:
            return Attempt(status, body)

        if header is None:
            if challenge is None:
                challenge = Challenge.from_dict(body["accepts"][0])
            header = self.build_header(challenge)

        headers = {"X-PAYMENT": header}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        status, body = _get(url, headers)
        return Attempt(status, body, header=header, challenge=challenge)

    def fetch(self, url: str, header: str, *, idempotency_key: str | None = None) -> Attempt:
        headers = {"X-PAYMENT": header}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        status, body = _get(url, headers)
        return Attempt(status, body, header=header)
