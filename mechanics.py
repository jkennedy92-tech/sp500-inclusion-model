"""Calculate the hypothetical rebalance using the fixed historical snapshot."""

from dataclasses import dataclass
from math import isfinite

from inputs import AGGREGATE_DIVIDENDS, BASE_FLOAT_CAP, BASE_INDEX_LEVEL, Scenario


@dataclass(frozen=True)
class Company:
    name: str
    valuation: float
    free_float: float
    income: float

    @property
    def cap_added(self) -> float:
        return self.valuation * self.free_float


@dataclass(frozen=True)
class Rebalance:
    companies: tuple[Company, ...]
    index_units: float
    index_dividend: float
    cap_added: float
    cap_removed: float
    new_cap: float
    new_index_units: float
    index_level_after: float
    weights: tuple[float, ...]
    combined_weight: float
    base_earnings: float
    new_earnings: float
    new_pe: float | None


def calculate(scenario: Scenario, spacex_valuation: float) -> Rebalance:
    companies = (
        Company("SpaceX", spacex_valuation, scenario.spacex_float, scenario.spacex_income),
        Company("OpenAI", scenario.openai_valuation, scenario.openai_float, scenario.openai_income),
        Company("Anthropic", scenario.anthropic_valuation, scenario.anthropic_float, scenario.anthropic_income),
    )
    for company in companies:
        if (
            not isfinite(company.valuation) or company.valuation < 0
            or not 0 <= company.free_float <= 1 or not isfinite(company.income)
        ):
            raise ValueError(f"Invalid valuation, free float or net income for {company.name}.")
    if not isfinite(scenario.trailing_pe) or scenario.trailing_pe <= 0:
        raise ValueError("Trailing P/E must be positive.")
    if (
        not isfinite(scenario.removed_company_cap) or scenario.removed_company_cap < 0
        or not isinstance(scenario.removed_company_count, int) or scenario.removed_company_count < 0
    ):
        raise ValueError("Removed cap and company count must be nonnegative.")

    index_units = BASE_INDEX_LEVEL / BASE_FLOAT_CAP
    cap_added = sum(company.cap_added for company in companies)
    cap_removed = scenario.removed_company_cap * scenario.removed_company_count
    if cap_removed >= BASE_FLOAT_CAP:
        raise ValueError("Removed cap must be less than the historical aggregate cap.")

    new_cap = BASE_FLOAT_CAP + cap_added - cap_removed
    # Reset the multiplier at the swap so constituent changes alone cannot move the index.
    new_index_units = BASE_INDEX_LEVEL / new_cap
    weights = tuple(company.cap_added / new_cap for company in companies)
    base_earnings = BASE_FLOAT_CAP / scenario.trailing_pe
    new_earnings = base_earnings + sum(company.income for company in companies)

    return Rebalance(
        companies=companies,
        index_units=index_units,
        index_dividend=AGGREGATE_DIVIDENDS * index_units,
        cap_added=cap_added,
        cap_removed=cap_removed,
        new_cap=new_cap,
        new_index_units=new_index_units,
        index_level_after=new_cap * new_index_units,
        weights=weights,
        combined_weight=sum(weights),
        base_earnings=base_earnings,
        new_earnings=new_earnings,
        # P/E has no useful interpretation when aggregate earnings are zero or negative.
        new_pe=new_cap / new_earnings if new_earnings > 0 else None,
    )
