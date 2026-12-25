from decimal import Decimal, ROUND_HALF_UP

TICK = Decimal("0.05")


def price(value) -> Decimal:
    """Round a quoted price to the configured paper tick."""
    return (Decimal(str(value)) / TICK).quantize(Decimal(1), rounding=ROUND_HALF_UP) * TICK
