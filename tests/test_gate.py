from datetime import datetime, timezone

import pytest

from x402_replay_lab.challenge import PaymentEnvelope
from x402_replay_lab.gate import Mode, PaymentGate
from x402_replay_lab.money import to_units
from x402_replay_lab.signing import BOUND_FIELDS, LEGACY_FIELDS, sign

SECRET = b"test-secret"
PAY_TO = "0xmerchant"
NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
PRICE = to_units("0.01")


def gate(mode: Mode) -> PaymentGate:
    return PaymentGate(SECRET, PAY_TO, mode=mode, clock=lambda: NOW)


def envelope(challenge, mode: Mode, **overrides) -> PaymentEnvelope:
    fields = LEGACY_FIELDS if mode is Mode.LEGACY else BOUND_FIELDS
    payload = {**challenge.to_dict(), "payer": "0xagent", **overrides}
    return PaymentEnvelope(payload=payload, signature=sign(payload, SECRET, fields))


def test_legacy_accepts_the_same_payment_twice():
    g = gate(Mode.LEGACY)
    challenge = g.quote("/api/cheap", PRICE)
    env = envelope(challenge, Mode.LEGACY)

    assert g.settle(env, "/api/cheap").status == 200
    assert g.settle(env, "/api/cheap").status == 200


def test_bound_rejects_a_replay():
    g = gate(Mode.BOUND)
    challenge = g.quote("/api/cheap", PRICE)
    env = envelope(challenge, Mode.BOUND)

    assert g.settle(env, "/api/cheap").status == 200
    second = g.settle(env, "/api/cheap")
    assert second.status == 409
    assert second.code == "payment.replayed"
    assert g.consumed_nonces == frozenset({challenge.nonce})


def test_bound_rejects_an_expired_quote():
    g = gate(Mode.BOUND)
    challenge = g.quote("/api/cheap", PRICE, ttl_seconds=-1)
    result = g.settle(envelope(challenge, Mode.BOUND), "/api/cheap")
    assert result.status == 402
    assert result.code == "challenge.expired"


def test_legacy_ignores_expiry():
    g = gate(Mode.LEGACY)
    challenge = g.quote("/api/cheap", PRICE, ttl_seconds=-1)
    assert g.settle(envelope(challenge, Mode.LEGACY), "/api/cheap").status == 200


def test_bound_rejects_a_cheap_quote_on_an_expensive_resource():
    g = gate(Mode.BOUND)
    challenge = g.quote("/api/cheap", PRICE)
    result = g.settle(envelope(challenge, Mode.BOUND), "/api/expensive")
    assert result.code == "resource.mismatch"


def test_legacy_allows_the_free_ride():
    g = gate(Mode.LEGACY)
    challenge = g.quote("/api/cheap", PRICE)
    result = g.settle(envelope(challenge, Mode.LEGACY), "/api/expensive")
    assert result.status == 200
    assert "expensive" in result.detail


def test_tampering_with_the_amount_breaks_the_signature():
    g = gate(Mode.BOUND)
    challenge = g.quote("/api/cheap", PRICE)
    env = envelope(challenge, Mode.BOUND)
    env.payload["amount"] = "1"
    result = g.settle(env, "/api/cheap")
    assert result.code == "signature.invalid"


def test_unknown_nonce_is_rejected():
    g = gate(Mode.BOUND)
    challenge = g.quote("/api/cheap", PRICE)
    env = envelope(challenge, Mode.BOUND, nonce="00" * 16)
    assert g.settle(env, "/api/cheap").code == "challenge.unknown"


def test_wrong_payee_is_rejected():
    g = gate(Mode.BOUND)
    challenge = g.quote("/api/cheap", PRICE)
    env = envelope(challenge, Mode.BOUND, payTo="0xsomeone-else")
    assert g.settle(env, "/api/cheap").code == "payee.mismatch"


def test_underpayment_is_rejected():
    g = gate(Mode.BOUND)
    challenge = g.quote("/api/cheap", PRICE)
    env = envelope(challenge, Mode.BOUND, amount="1")
    assert g.settle(env, "/api/cheap").code == "amount.short"


def test_idempotent_retry_returns_the_first_result():
    g = gate(Mode.BOUND)
    challenge = g.quote("/api/cheap", PRICE)
    env = envelope(challenge, Mode.BOUND)

    first = g.settle(env, "/api/cheap", idempotency_key="order-1")
    second = g.settle(env, "/api/cheap", idempotency_key="order-1")

    assert first.status == 200 and not first.cached
    assert second.status == 200 and second.cached
    assert len(g.consumed_nonces) == 1
