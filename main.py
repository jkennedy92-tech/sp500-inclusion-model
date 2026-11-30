"""Run the S&P 500 inclusion model and save its results."""

import argparse
import csv
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from data import MarketData, Source, load_market_data
from eventstudy import calculate_returns, save_chart
from inputs import (
    AGGREGATE_DIVIDENDS, BASE_AS_OF, BASE_FLOAT_CAP, BASE_INDEX_LEVEL, BASE_SOURCE,
    DEFAULT_SCENARIO, GUIDE, GUIDE_DATE, Scenario,
)
from mechanics import Rebalance, calculate
from tieout import Check, verify

BASE = Source("MANUAL", BASE_SOURCE, BASE_AS_OF, details="Fixed classroom snapshot.")
ASSUMPTION = Source("MANUAL", GUIDE, GUIDE_DATE, details="Prescribed classroom assumption.")


@dataclass(frozen=True)
class Result:
    rebalance: Rebalance
    checks: tuple[Check, ...]
    events: pd.DataFrame


@dataclass(frozen=True)
class Row:
    section: str
    metric: str
    value: float | str | None
    unit: str
    provenance: Source


def evaluate(scenario: Scenario, market: MarketData) -> Result:
    rebalance = calculate(scenario, market.spacex.value)
    checks = verify(rebalance)
    return Result(rebalance, checks, calculate_returns(market.event_closes))


def summary_rows(result: Result, market: MarketData, scenario: Scenario, edited_at: str = "") -> list[Row]:
    def assumption_source(field: str) -> Source:
        if getattr(scenario, field) != getattr(DEFAULT_SCENARIO, field):
            return Source("MANUAL", "Dashboard session override", edited_at)
        return ASSUMPTION

    scenario_source = GUIDE if scenario == DEFAULT_SCENARIO else "Step 7 defaults and dashboard overrides"
    m = result.rebalance
    base_calc = Source("CALCULATED", "Fixed Damodaran snapshot", BASE_AS_OF, market.refreshed_at)
    swap_calc = Source(
        "CALCULATED", f"Fixed Damodaran snapshot + {scenario_source} + {market.spacex.provenance.status} SPCX",
        f"{BASE_AS_OF} (base); {market.spacex.provenance.as_of} (SpaceX)", market.refreshed_at,
    )
    event_sources = {ticker: f"{ticker} ({source.status}, {source.source})"
                     for ticker, source in market.event_sources.items()}
    rows = [
        Row("Market data", "SpaceX valuation used", market.spacex.value, "USD bn", market.spacex.provenance),
        Row("Market data", "S&P 500 level (display only)", market.sp500.value, "points", market.sp500.provenance),
        Row("Historical base", "Index level", BASE_INDEX_LEVEL, "points", BASE),
        Row("Historical base", "Float-adjusted aggregate cap", BASE_FLOAT_CAP, "USD bn", BASE),
        Row("Historical base", "Aggregate dividends", AGGREGATE_DIVIDENDS, "USD bn", Source("MANUAL", GUIDE, "2025")),
        Row("Historical base", "Index units", m.index_units, "points per USD bn", base_calc),
        Row("Historical base", "Index dividend", m.index_dividend, "points",
            Source("CALCULATED", "Damodaran index units × Step 7 aggregate dividends",
                   f"{BASE_AS_OF} (units); 2025 (dividends)", market.refreshed_at)),
        Row("Scenario inputs", "Assumed trailing P/E", scenario.trailing_pe, "x", assumption_source("trailing_pe")),
        Row("Scenario inputs", "Cap per removed company", scenario.removed_company_cap, "USD bn",
            assumption_source("removed_company_cap")),
        Row("Scenario inputs", "Companies removed", scenario.removed_company_count, "companies",
            assumption_source("removed_company_count")),
        Row("Scenario inputs", "SpaceX fallback valuation", scenario.spacex_fallback_valuation, "USD bn",
            assumption_source("spacex_fallback_valuation")),
        Row("Index mechanics", "Float-adjusted cap added", m.cap_added, "USD bn", swap_calc),
        Row("Index mechanics", "Cap removed", m.cap_removed, "USD bn",
            Source("CALCULATED", "Cap per removal × number of removals",
                   edited_at or GUIDE_DATE, market.refreshed_at)),
        Row("Index mechanics", "New aggregate cap", m.new_cap, "USD bn", swap_calc),
        Row("Index mechanics", "New index units", m.new_index_units, "points per USD bn", swap_calc),
        Row("Index mechanics", "Index level after swap", m.index_level_after, "points", swap_calc),
        Row("Index mechanics", "Combined weight", m.combined_weight * 100, "%", swap_calc),
        Row("Index mechanics", "Base earnings", m.base_earnings, "USD bn",
            Source("CALCULATED", "Historical aggregate cap ÷ scenario trailing P/E", BASE_AS_OF, market.refreshed_at)),
        Row("Index mechanics", "New earnings", m.new_earnings, "USD bn",
            Source("CALCULATED", "Base earnings + scenario net incomes", BASE_AS_OF, market.refreshed_at)),
        Row("Index mechanics", "New index P/E", m.new_pe, "x", swap_calc),
    ]
    for company, weight in zip(m.companies, m.weights):
        key = company.name.lower()
        source = market.spacex.provenance if key == "spacex" else assumption_source(f"{key}_valuation")
        rows.extend((
            Row(company.name, "Valuation", company.valuation, "USD bn", source),
            Row(company.name, "Free float", company.free_float * 100, "%", assumption_source(f"{key}_float")),
            Row(company.name, "Net income", company.income, "USD bn", assumption_source(f"{key}_income")),
            Row(company.name, "Float-adjusted cap added", company.cap_added, "USD bn", swap_calc),
            Row(company.name, "Index weight", weight * 100, "%", swap_calc),
        ))
    for check in result.checks:
        rows.append(Row("Tie-out", check.label, check.actual, "", Source(
            "TIE", GUIDE, BASE_AS_OF, market.refreshed_at,
            f"Target {check.target}; absolute tolerance {check.tolerance}",
        )))
    for _, event in result.events.iterrows():
        date = event["session_date"].isoformat()
        section = f"Tesla event study | {event['milestone']}"
        rows.append(Row(section, "Target date", event["target_date"].isoformat(), "",
                        Source("REFERENCE", "S&P DJI inclusion calendar and anniversary convention", date)))
        for ticker, unit in (("TSLA", "USD/share"), ("^GSPC", "points")):
            source = market.event_sources[ticker]
            rows.append(Row(section, f"{ticker} close", event[ticker], unit, Source(
                source.status, source.source, date, source.retrieved_at, source.details,
            )))
        for column, label, source, unit in (
            ("tesla_return", "Tesla cumulative return", event_sources["TSLA"], "%"),
            ("sp500_return", "S&P 500 cumulative return", event_sources["^GSPC"], "%"),
            ("abnormal_return", "Abnormal return", " minus ".join(event_sources.values()), "pp"),
        ):
            rows.append(Row(section, label, event[column] * 100, unit, Source(
                "CALCULATED", source, date, market.refreshed_at,
                "Cumulative price returns relative to the 2020-11-16 close.",
            )))
    return rows


def summary_csv(rows: list[Row]) -> str:
    file = StringIO(newline="")
    writer = csv.writer(file)
    writer.writerow(("section", "metric", "value", "unit", "status", "source",
                     "as_of", "retrieved_at", "details"))
    for row in rows:
        source = row.provenance
        writer.writerow((row.section, row.metric, row.value, row.unit, source.status,
                         source.source, source.as_of, source.retrieved_at, source.details))
    return file.getvalue()


def save_results(result: Result, market: MarketData, rows: list[Row], output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    source_note = " | ".join(f"{symbol}: {source.status.lower()} · {source.source}"
                             for symbol, source in market.event_sources.items())
    # Stage both files before replacing the previous successful outputs.
    with TemporaryDirectory(dir=output) as temp:
        staged = Path(temp)
        save_chart(result.events, source_note, staged / "tesla_event_study.png")
        (staged / "summary.csv").write_text(summary_csv(rows), encoding="utf-8", newline="")
        for name in ("tesla_event_study.png", "summary.csv"):
            (staged / name).replace(output / name)


def print_summary(result: Result, market: MarketData, rows: list[Row], output: Path) -> None:
    print(f"\nS&P 500 inclusion model | Run {market.refreshed_at}")
    print("\nTie-out")
    for check in result.checks:
        print(f"  TIE  {check.label:<24} {check.actual:,.6f} (target {check.target:,.4f})")
    sections = ("Market data", "Historical base", "Scenario inputs", "Index mechanics",
                "SpaceX", "OpenAI", "Anthropic")
    for section in sections:
        print(f"\n{section}")
        for row in rows:
            if row.section != section:
                continue
            value = f"{row.value:,.6f}".rstrip("0").rstrip(".") if isinstance(row.value, (float, int)) else row.value
            source = row.provenance
            print(f"  {row.metric:<29} {value if value is not None else 'N/M'} {row.unit}"
                  f"  [{source.status} · {source.source} · {source.as_of}]")
    print("\nTesla event study | Cumulative price returns")
    for ticker, source in market.event_sources.items():
        print(f"  {ticker}: {source.status} · {source.source} · retrieved {source.retrieved_at}")
    print(result.events.assign(
        tesla_return=result.events["tesla_return"].map("{:+.2%}".format),
        sp500_return=result.events["sp500_return"].map("{:+.2%}".format),
        abnormal_return=result.events["abnormal_return"].map(lambda value: f"{value * 100:+.2f} pp"),
    )[["milestone", "session_date", "tesla_return", "sp500_return", "abnormal_return"]].to_string(index=False))
    print(f"\nSaved {output / 'summary.csv'} and {output / 'tesla_event_study.png'}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Skip Yahoo and use documented fallbacks.")
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()

    market = load_market_data(DEFAULT_SCENARIO, offline=args.offline)
    try:
        result = evaluate(DEFAULT_SCENARIO, market)
    except (AssertionError, RuntimeError) as exc:
        parser.exit(1, f"Tie-out failed. Results were withheld. {exc}\n")
    rows = summary_rows(result, market, DEFAULT_SCENARIO)
    save_results(result, market, rows, args.output_dir)
    print_summary(result, market, rows, args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
