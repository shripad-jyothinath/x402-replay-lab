"""The 402 challenge and the payment envelope."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


@dataclass(frozen=True)
class Challenge:
    nonce: str
    resource: str
    pay_to: str
    amount_units: int
    asset: str
    network: str
    expires_at: datetime

    def to_dict(self) -> dict:
        return {
            "nonce": self.nonce,
            "resource": self.resource,
            "payTo": self.pay_to,
            "amount": str(self.amount_units),
            "asset": self.asset,
            "network": self.network,
            "expiresAt": self.expires_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, raw: dict) -> "Challenge":
        return cls(
            nonce=raw["nonce"],
            resource=raw["resource"],
            pay_to=raw["payTo"],
            amount_units=int(raw["amount"]),
            asset=raw.get("asset", "USDC"),
            network=raw.get("network", "base-sepolia"),
            expires_at=datetime.fromisoformat(raw["expiresAt"]),
        )


def new_challenge(
    resource: str,
    amount_units: int,
    pay_to: str,
    *,
    ttl_seconds: int = 300,
    now: datetime | None = None,
    asset: str = "USDC",
    network: str = "base-sepolia",
) -> Challenge:
    moment = now or datetime.now(timezone.utc)
    return Challenge(
        nonce=secrets.token_hex(16),
        resource=resource,
        pay_to=pay_to,
        amount_units=amount_units,
        asset=asset,
        network=network,
        expires_at=moment + timedelta(seconds=ttl_seconds),
    )


@dataclass(frozen=True)
class PaymentEnvelope:
    """What the client puts in the X-PAYMENT header."""

    payload: dict
    signature: str

    def to_dict(self) -> dict:
        return {"payload": self.payload, "signature": self.signature}
