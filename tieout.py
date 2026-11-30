"""Run the required assertions before showing or exporting results."""

from dataclasses import dataclass
from math import isclose

from inputs import BASE_INDEX_LEVEL
from mechanics import Rebalance


@dataclass(frozen=True)
class Check:
    label: str
    actual: float
    target: float
    tolerance: float


def verify(result: Rebalance) -> tuple[Check, ...]:
    if not __debug__:
        raise RuntimeError("Run Python without -O so the required tie-out assertions execute.")
    checks = (
        Check("Base index units", result.index_units, 0.1190, 0.001),
        Check("Index dividend", result.index_dividend, 79.12, 0.1),
        Check("Index level after swap", result.index_level_after, BASE_INDEX_LEVEL, 1e-8),
    )
    for check in checks:
        # The last check allows for floating-point roundoff only.
        assert isclose(check.actual, check.target, rel_tol=0, abs_tol=check.tolerance), (
            f"{check.label}: got {check.actual:.10f}, expected {check.target} "
            f"within {check.tolerance}"
        )
    return checks
