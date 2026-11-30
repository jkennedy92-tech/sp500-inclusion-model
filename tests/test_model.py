"""Independent classroom tie-out and isolated market-feed failure tests."""

import io
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd

from data import EVENT_DATES, NEW_YORK, FALLBACK_FILE, load_market_data
from inputs import BASE_INDEX_LEVEL, DEFAULT_SCENARIO
from main import evaluate, main
from mechanics import calculate


class ModelAudit(unittest.TestCase):
    def test_mechanics_against_independent_decimal_calculation(self):
        result = calculate(DEFAULT_SCENARIO, 1870)
        expected = {
            "index_units": 0.1189681195317554,
            "index_dividend": 79.10190267666418,
            "cap_added": 3687,
            "cap_removed": 3,
            "new_cap": 67182.44,
            "new_index_units": 0.11244441255780528,
            "index_level_after": 7554.29,
            "combined_weight": 0.05488041220295065,
            "base_earnings": 2645.768333333333,
            "new_earnings": 2622.768333333333,
            "new_pe": 25.61508736633875,
        }
        for metric, value in expected.items():
            with self.subTest(metric=metric):
                self.assertAlmostEqual(getattr(result, metric), value, places=10)
        for weight, expected_weight in zip(
            result.weights, (0.02783465441267093, 0.01268188532598697, 0.01436387246429275)
        ):
            self.assertAlmostEqual(weight, expected_weight, places=12)

    def test_event_returns_against_independent_decimal_calculation(self):
        market = load_market_data(DEFAULT_SCENARIO, offline=True, report=lambda _: None)
        result = evaluate(DEFAULT_SCENARIO, market)
        self.assertEqual(len(result.checks), 3)
        self.assertEqual(str(result.events.iloc[3]["target_date"]), "2021-03-21")
        self.assertEqual(str(result.events.iloc[3]["session_date"]), "2021-03-19")
        expected_abnormal = (0, 0.57369132267545, 1.00824105654567,
                             0.52581212271751, 0.35646099804071, 1.01794046540084)
        for actual, expected in zip(result.events["abnormal_return"], expected_abnormal, strict=True):
            self.assertAlmostEqual(actual, expected, places=12)
        self.assertAlmostEqual(result.events.iloc[-1]["tesla_return"], 1.29981125899649, places=12)
        self.assertAlmostEqual(result.events.iloc[-1]["sp500_return"], 0.28187079359565, places=12)

    def test_nonpositive_earnings_has_no_meaningful_pe(self):
        scenario = replace(DEFAULT_SCENARIO, spacex_income=-3000)
        self.assertIsNone(calculate(scenario, 1870).new_pe)

    def test_tieout_failure_withholds_print_and_saved_results(self):
        with TemporaryDirectory() as temp, redirect_stdout(io.StringIO()) as stdout:
            output = Path(temp)
            previous_csv = output / "summary.csv"
            previous_csv.write_text("previous successful run")
            with patch("sys.argv", ["main.py", "--offline", "--output-dir", temp]), patch(
                "mechanics.AGGREGATE_DIVIDENDS", 0
            ), self.assertRaises(SystemExit) as error:
                main()
            self.assertEqual(error.exception.code, 1)
            self.assertNotIn("Index mechanics", stdout.getvalue())
            self.assertNotIn("TIE ", stdout.getvalue())
            self.assertEqual(previous_csv.read_text(), "previous successful run")
            self.assertFalse((output / "tesla_event_study.png").exists())


class MarketFallbacks(unittest.TestCase):
    def test_offline_skips_vendor_completely(self):
        messages = []
        with patch("data.yf") as vendor:
            market = load_market_data(DEFAULT_SCENARIO, offline=True, report=messages.append)
        vendor.Ticker.assert_not_called()
        self.assertEqual(market.spacex.value, 1870)
        self.assertEqual(market.sp500.value, BASE_INDEX_LEVEL)
        self.assertEqual([item.status for item in market.event_sources.values()], ["FALLBACK", "FALLBACK"])
        self.assertEqual(len(messages), 4)

    def test_vendor_exception_has_four_independent_fallbacks(self):
        messages = []
        with patch("data.yf") as vendor:
            vendor.Ticker.side_effect = OSError("simulated network error")
            market = load_market_data(DEFAULT_SCENARIO, report=messages.append)
        self.assertEqual(vendor.Ticker.call_count, 4)
        self.assertTrue(all("simulated network error" in message for message in messages))
        self.assertEqual(market.spacex.provenance.status, "FALLBACK")
        self.assertEqual(market.sp500.provenance.as_of, "2026-06-15")
        self.assertEqual(len(market.event_closes), 6)

    def test_live_inputs_and_partial_history_fallback_preserve_baseline(self):
        now = datetime(2026, 11, 30, 16, tzinfo=NEW_YORK)
        fixture = pd.read_csv(FALLBACK_FILE, index_col="date", parse_dates=True)
        messages = []
        with patch("data.now_et", return_value=now), patch("data.yf") as vendor:
            ticker = vendor.Ticker
            ticker.return_value.get_info.return_value = {
                "marketCap": 2_000_000_000_000, "currency": "USD", "regularMarketTime": now.timestamp(),
            }
            ticker.return_value.history.side_effect = [
                pd.DataFrame({"Close": [8000]}, index=[pd.Timestamp("2026-11-30", tz=NEW_YORK)]),
                fixture[["TSLA"]].rename(columns={"TSLA": "Close"}),
                pd.DataFrame({"Close": [3600]}, index=EVENT_DATES[:1]),
            ]
            market = load_market_data(DEFAULT_SCENARIO, report=messages.append)
        result = evaluate(DEFAULT_SCENARIO, market).rebalance
        self.assertEqual(market.spacex.value, 2000)
        self.assertEqual(market.sp500.value, 8000)
        self.assertEqual(market.spacex.provenance.status, "LIVE")
        self.assertEqual(market.sp500.provenance.as_of, "2026-11-30")
        self.assertEqual(market.event_sources["TSLA"].status, "LIVE")
        self.assertEqual(market.event_sources["^GSPC"].status, "FALLBACK")
        self.assertEqual(len(messages), 1)
        self.assertAlmostEqual(result.index_level_after, 7554.29)
        self.assertAlmostEqual(result.index_dividend, 79.10190267666418)
        self.assertAlmostEqual(result.new_cap, 67312.44)


if __name__ == "__main__":
    unittest.main()
