"""Two verification gates: the one I wrote first, and the one that works.

`legacy` verifies the signature and the amount, then serves whatever resource
the caller asked for. `bound` also binds the payment to the resource, checks
expiry, and consumes the nonce.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import Enum
from typing import Callable

from .challenge import Challenge, PaymentEnvelope, new_challenge
from .money import from_units
from .signing import BOUND_FIELDS, LEGACY_FIELDS, verify


class Mode(str, Enum):
    LEGACY = "legacy"
    BOUND = "bound"


@dataclass(frozen=True)
class SettleResult:
    status: int
    code: str
    detail: str
    cached: bool = False

    @property
    def ok(self) -> bool:
        return self.status == 200

    def to_body(self) -> dict:
        body = {
            "ok": self.ok,
            "code": self.code,
            "detail": self.detail,
            "cached": self.cached,
        }
        return body


class PaymentGate:
    def __init__(
        self,
        secret: bytes,
        pay_to: str,
        *,
        mode: Mode = Mode.BOUND,
        clock: Callable[[], datetime] | None = None,
        ttl_seconds: int = 300,
    ) -> None:
        self.secret = secret
        self.pay_to = pay_to
        self.mode = mode
        self.ttl_seconds = ttl_seconds
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._issued: dict[str, Challenge] = {}
        self._consumed: set[str] = set()
        self._idempotent: dict[str, SettleResult] = {}

    @property
    def signed_fields(self) -> tuple[str, ...]:
        return LEGACY_FIELDS if self.mode is Mode.LEGACY else BOUND_FIELDS

    @property
    def consumed_nonces(self) -> frozenset[str]:
        return frozenset(self._consumed)

    def quote(
        self,
        resource: str,
        amount_units: int,
        *,
        ttl_seconds: int | None = None,
    ) -> Challenge:
        challenge = new_challenge(
            resource,
            amount_units,
            self.pay_to,
            ttl_seconds=self.ttl_seconds if ttl_seconds is None else ttl_seconds,
            now=self._clock(),
        )
        self._issued[challenge.nonce] = challenge
        return challenge

    def settle(
        self,
        envelope: PaymentEnvelope,
        expected_resource: str,
        *,
        idempotency_key: str | None = None,
    ) -> SettleResult:
        # A retry of a request that already succeeded should return the first
        # answer, not a replay error. The client cannot tell the difference
        # between "lost response" and "double charge" otherwise.
        if idempotency_key and idempotency_key in self._idempotent:
            return replace(self._idempotent[idempotency_key], cached=True)

        payload = envelope.payload
        if not verify(payload, envelope.signature, self.secret, self.signed_fields):
            return SettleResult(402, "signature.invalid", "payload signature does not verify")

        challenge = self._issued.get(str(payload.get("nonce", "")))
        if challenge is None:
            return SettleResult(402, "challenge.unknown", "nonce was not issued by this gate")

        if payload.get("payTo") != challenge.pay_to:
            return SettleResult(402, "payee.mismatch", "payment is addressed to another payee")

        try:
            paid = int(payload.get("amount", -1))
        except (TypeError, ValueError):
            return SettleResult(402, "amount.invalid", "amount is not an integer")

        if paid < challenge.amount_units:
            return SettleResult(
                402,
                "amount.short",
                f"paid {from_units(paid)}, price is {from_units(challenge.amount_units)}",
            )

        if self.mode is Mode.BOUND:
            if challenge.expires_at <= self._clock():
                return SettleResult(402, "challenge.expired", "the quote has expired")
            if challenge.resource != expected_resource:
                return SettleResult(
                    402,
                    "resource.mismatch",
                    f"paid for {challenge.resource}, asked for {expected_resource}",
                )
            if challenge.nonce in self._consumed:
                return SettleResult(409, "payment.replayed", "this nonce was already settled")
            self._consumed.add(challenge.nonce)

        result = SettleResult(
            200,
            "ok",
            f"settled {from_units(paid)} for {expected_resource}",
        )
        if idempotency_key:
            self._idempotent[idempotency_key] = result
        return result
