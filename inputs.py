"""Professor's fixed baseline and default scenario inputs (USD billions)."""

from dataclasses import dataclass

GUIDE = "Professor's build guide, Step 7"
GUIDE_DATE = "Undated assignment"
BASE_AS_OF = "2026-06-15"
BASE_SOURCE = f"Damodaran snapshot, as supplied in {GUIDE}"

BASE_INDEX_LEVEL = 7554.29  # Damodaran June 15, 2026 snapshot in Step 7, index points.
BASE_FLOAT_CAP = 63498.44  # Damodaran June 15, 2026 snapshot in Step 7, USD billions.
AGGREGATE_DIVIDENDS = 664.90  # Step 7, aggregate dividends for calendar year 2025.


@dataclass(frozen=True)
class Scenario:
    trailing_pe: float = 24.0  # Step 7, assumed trailing multiple.
    removed_company_cap: float = 1.0  # Step 7, USD billions per removal.
    removed_company_count: int = 3  # Step 7, number of removals.
    openai_valuation: float = 852.0  # Step 7, manual private-company valuation.
    anthropic_valuation: float = 965.0  # Step 7, manual private-company valuation.
    spacex_fallback_valuation: float = 1870.0  # Step 7, manual fallback.
    spacex_float: float = 1.0  # Step 7, assumed 100% free float.
    openai_float: float = 1.0  # Step 7, assumed 100% free float.
    anthropic_float: float = 1.0  # Step 7, assumed 100% free float.
    spacex_income: float = 0.0  # Step 7, assumed net income.
    openai_income: float = -15.0  # Step 7, assumed net income.
    anthropic_income: float = -8.0  # Step 7, assumed net income.


DEFAULT_SCENARIO = Scenario()
