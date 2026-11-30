"""Exercise the Streamlit controls against the bundled offline data."""

from csv import DictReader
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


class DashboardTest(unittest.TestCase):
    @patch.dict("os.environ", {"SP500_OFFLINE": "1"})
    @patch("data.yf")
    @patch("streamlit.download_button", wraps=st.download_button)
    def test_scenario_controls_recalculate_and_reset(self, download, vendor):
        app = AppTest.from_file(str(APP)).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "5.49%")
        self.assertEqual(app.metric[1].value, "25.62×")
        self.assertEqual(app.metric[2].value, "$1,870.00B")
        self.assertEqual(app.metric[3].value, "7,554.29")

        app.number_input(key="openai_float").set_value(0.0)
        app.number_input(key="spacex_fallback_valuation").set_value(1000.0)
        next(button for button in app.button if button.label == "Apply assumptions").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "3.00%")
        self.assertEqual(app.metric[2].value, "$1,000.00B")
        self.assertEqual(app.metric[3].value, "7,554.29")
        check_table = app.dataframe[-1].value
        self.assertEqual(check_table["Status"].tolist(), ["TIE", "TIE", "TIE"])

        rows = {(row["section"], row["metric"]): row
                for row in DictReader(StringIO(download.call_args.args[1]))}
        spacex = rows["Market data", "SpaceX valuation used"]
        self.assertEqual((float(spacex["value"]), spacex["status"], spacex["source"]),
                         (1000.0, "FALLBACK", "Dashboard session override"))
        self.assertTrue(spacex["as_of"])
        openai = rows["OpenAI", "Free float"]
        self.assertEqual((float(openai["value"]), openai["status"], openai["source"]),
                         (0.0, "MANUAL", "Dashboard session override"))
        self.assertEqual(rows["Historical base", "Index level"]["value"], "7554.29")
        self.assertEqual(rows["Tesla event study | Inclusion", "Abnormal return"]["unit"], "pp")

        next(button for button in app.button if button.label == "Refresh market data").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "3.00%")

        next(button for button in app.button if button.label == "Reset to assignment defaults").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input(key="openai_float").value, 100.0)
        self.assertEqual(app.metric[0].value, "5.49%")
        vendor.Ticker.assert_not_called()


if __name__ == "__main__":
    unittest.main()
