"""Money helpers. Kept local so each repo in the ladder stands alone."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

UNITS_PER_USDC = 1_000_000


def to_units(amount: str | Decimal | int) -> int:
    try:
        value = Decimal(str(amount))
    except InvalidOperation as exc:
        raise ValueError(f"not a number: {amount!r}") from exc
    if value < 0:
        raise ValueError("amount cannot be negative")
    units = value * UNITS_PER_USDC
    if units != units.to_integral_value():
        raise ValueError("USDC has 6 decimals")
    return int(units)


def from_units(units: int) -> str:
    text = f"{Decimal(units) / UNITS_PER_USDC:.6f}"
    return text.rstrip("0").rstrip(".") or "0"
