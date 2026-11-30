"""Fetch each market input independently and label any fallback explicitly."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

import pandas as pd

try:
    import yfinance as yf
except ImportError:
    yf = None

from eventstudy import ANNOUNCEMENT, MILESTONES
from inputs import BASE_AS_OF, BASE_INDEX_LEVEL, BASE_SOURCE, GUIDE, GUIDE_DATE, Scenario

NEW_YORK = ZoneInfo("America/New_York")
FALLBACK_FILE = Path(__file__).parent / "data" / "tesla_event_fallback.csv"
FALLBACK_RETRIEVED = "2026-11-30"
FALLBACK_SOURCES = {
    "TSLA": "Yahoo Finance historical TSLA split-adjusted closes, bundled CSV",
    "^GSPC": "S&P Dow Jones Indices via FRED (SP500), bundled CSV",
}
EVENT_DATES = pd.DatetimeIndex(session for _, session in MILESTONES.values())


@dataclass(frozen=True)
class Source:
    status: str
    source: str
    as_of: str
    retrieved_at: str = ""
    details: str = ""


@dataclass(frozen=True)
class Quote:
    value: float
    provenance: Source


@dataclass(frozen=True)
class MarketData:
    spacex: Quote
    sp500: Quote
    event_closes: pd.DataFrame
    event_sources: dict[str, Source]
    refreshed_at: str


def now_et() -> datetime:
    return datetime.now(NEW_YORK)


def positive_number(value: float, label: str) -> float:
    number = float(value) if value is not None else float("nan")
    if not isfinite(number) or number <= 0:
        raise ValueError(f"{label} was missing, nonpositive or invalid")
    return number


def yahoo_ticker(symbol: str, offline: bool = False):
    if offline:
        raise RuntimeError("Offline mode")
    if yf is None:
        raise RuntimeError("yfinance or a required dependency is unavailable")
    return yf.Ticker(symbol)


def daily_closes(ticker: str, **window) -> pd.Series:
    history = yahoo_ticker(ticker).history(
        interval="1d", auto_adjust=False, timeout=12, **window
    )
    if history.empty or "Close" not in history:
        raise ValueError(f"{ticker} returned no daily closes")
    closes = history["Close"].dropna()
    # Keep the exchange's session date when removing the timezone.
    closes.index = pd.DatetimeIndex(closes.index).tz_localize(None).normalize()
    if closes.empty or not closes.index.is_unique:
        raise ValueError(f"{ticker} returned empty or duplicate session dates")
    return closes.sort_index()


def fetch_spacex(scenario: Scenario, offline: bool, report: Callable[[str], None]) -> Quote:
    try:
        ticker = yahoo_ticker("SPCX", offline)
        info = ticker.get_info()
        dollars = positive_number(info.get("marketCap"), "SPCX market cap")
        if info.get("currency") != "USD":
            raise ValueError("SPCX quote currency is missing or differs from USD")
        # The quote endpoint may format its time as text. Chart metadata
        # carries the same regular-market trade time as a Unix timestamp.
        timestamp = info.get("regularMarketTime")
        if not isinstance(timestamp, (int, float)):
            timestamp = ticker.get_history_metadata()["regularMarketTime"]
        quote_time = datetime.fromtimestamp(timestamp, NEW_YORK)
        now = now_et()
        if not now - timedelta(days=7) <= quote_time <= now + timedelta(minutes=5):
            raise ValueError("SPCX quote timestamp was stale or in the future")
        details = "Yahoo-reported equity market cap divided by 1 billion. Share counts can lag."
        if info.get("regularMarketPrice"):
            price = positive_number(info["regularMarketPrice"], "SPCX regular-market price")
            details += f" Quote price: ${price:,.2f}. Implied share count: {dollars / price / 1e9:,.3f}B."
        return Quote(dollars / 1e9, Source(
            "LIVE", "Yahoo Finance via yfinance, SPCX marketCap",
            quote_time.isoformat(timespec="seconds"), now.isoformat(timespec="seconds"), details,
        ))
    except Exception as exc:
        report(f"SPCX: {exc}. Using the manual SpaceX fallback valuation.")
        return Quote(scenario.spacex_fallback_valuation, Source(
            "FALLBACK", GUIDE, GUIDE_DATE, details="Classroom valuation fallback for SPCX."
        ))


def fetch_sp500(offline: bool, report: Callable[[str], None]) -> Quote:
    try:
        if offline:
            raise RuntimeError("Offline mode")
        closes = daily_closes("^GSPC", period="5d")
        latest = closes.index[-1].date()
        now = now_et()
        if not now.date() - timedelta(days=7) <= latest <= now.date():
            raise ValueError("^GSPC bar date was stale or in the future")
        value = positive_number(closes.iloc[-1], "^GSPC")
        return Quote(value, Source(
            "LIVE", "Yahoo Finance via yfinance, ^GSPC daily bar",
            latest.isoformat(), now.isoformat(timespec="seconds"),
            "Display only. The latest daily bar may still be in progress.",
        ))
    except Exception as exc:
        report(f"^GSPC: {exc}. Showing the June 15 historical level as a display fallback.")
        return Quote(BASE_INDEX_LEVEL, Source(
            "FALLBACK", BASE_SOURCE, BASE_AS_OF, details="Historical snapshot for display."
        ))


def milestone_closes(closes: pd.Series, ticker: str) -> pd.Series:
    # Require exact sessions so partial data cannot silently shift a milestone.
    selected = closes.reindex(EVENT_DATES)
    for close in selected:
        positive_number(close, f"{ticker} required event close")
    return selected


def fetch_event_closes(ticker: str, offline: bool, report: Callable[[str], None]) -> tuple[pd.Series, Source]:
    span = f"{EVENT_DATES[0].date()} to {EVENT_DATES[-1].date()}"
    try:
        if offline:
            raise RuntimeError("Offline mode")
        closes = daily_closes(
            ticker, start=ANNOUNCEMENT.date().isoformat(),
            end=(EVENT_DATES[-1].date() + timedelta(days=1)).isoformat(),
        )
        return milestone_closes(closes, ticker), Source(
            "LIVE", f"Yahoo Finance via yfinance, {ticker} historical Close",
            span, now_et().isoformat(timespec="seconds"),
            "Historical daily closes accessed through yfinance. Its in-process history cache may be used.",
        )
    except Exception as exc:
        report(f"{ticker} event history: {exc}. Using the bundled historical closes.")
        fallback = pd.read_csv(FALLBACK_FILE, parse_dates=["date"], index_col="date")
        return milestone_closes(fallback[ticker], ticker), Source(
            "FALLBACK", FALLBACK_SOURCES[ticker], span, FALLBACK_RETRIEVED,
            "Verified historical milestone closes from the bundled CSV.",
        )


def load_market_data(
    scenario: Scenario, *, offline: bool = False, report: Callable[[str], None] = print
) -> MarketData:
    spacex = fetch_spacex(scenario, offline, report)
    sp500 = fetch_sp500(offline, report)
    tesla, tesla_source = fetch_event_closes("TSLA", offline, report)
    benchmark, benchmark_source = fetch_event_closes("^GSPC", offline, report)
    return MarketData(
        spacex, sp500, pd.DataFrame({"TSLA": tesla, "^GSPC": benchmark}),
        {"TSLA": tesla_source, "^GSPC": benchmark_source},
        now_et().isoformat(timespec="seconds"),
    )
