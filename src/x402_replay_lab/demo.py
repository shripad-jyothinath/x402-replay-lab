"""Scripted comparison of the two gates, used by `x402-lab demo`."""

from __future__ import annotations

from .client import LabClient
from .gate import Mode, PaymentGate
from .server import PRICES, LabServer

SECRET = b"x402-replay-lab-secret"
PAY_TO = "0xmerchant"


def _run(mode: Mode) -> list[tuple[str, int, str]]:
    gate = PaymentGate(SECRET, PAY_TO, mode=mode)
    client = LabClient(SECRET, mode=mode)
    rows: list[tuple[str, int, str]] = []

    with LabServer(gate) as server:
        base = server.url

        honest = client.pay(base + "/api/cheap")
        rows.append(("honest payment", honest.status, honest.body.get("code", "")))

        replay = client.fetch(base + "/api/cheap", honest.header or "")
        rows.append(("replay the same header", replay.status, replay.body.get("code", "")))

        expired = gate.quote("/api/cheap", PRICES["/api/cheap"], ttl_seconds=-600)
        expired_attempt = client.fetch(
            base + "/api/cheap", client.build_header(expired)
        )
        rows.append(
            ("pay with an expired quote", expired_attempt.status, expired_attempt.body.get("code", ""))
        )

        cheap = gate.quote("/api/cheap", PRICES["/api/cheap"])
        free_ride = client.fetch(base + "/api/expensive", client.build_header(cheap))
        rows.append(
            ("cheap quote on /api/expensive", free_ride.status, free_ride.body.get("code", ""))
        )

        first = client.pay(base + "/api/cheap", idempotency_key="order-1")
        second = client.pay(base + "/api/cheap", idempotency_key="order-1")
        suffix = "cached" if second.body.get("cached") else "fresh"
        rows.append(("retry with idempotency key", second.status, f"{suffix}"))

    return rows


def run_demo() -> None:
    for mode in (Mode.LEGACY, Mode.BOUND):
        print(f"\n=== {mode.value} gate ===")
        rows = _run(mode)
        width = max(len(name) for name, _, _ in rows) + 2
        print(f"{'scenario'.ljust(width)} {'status':>6}  code")
        for name, status, code in rows:
            print(f"{name.ljust(width)} {status:>6}  {code}")

    print(
        "\nlegacy verifies the signature and the amount, then serves whatever was\n"
        "asked for. It never consumes the nonce and never compares the resource.\n"
        "bound signs the resource, checks expiry, and consumes the nonce.\n"
        "The idempotency key is what makes a network retry safe under bound mode."
    )
