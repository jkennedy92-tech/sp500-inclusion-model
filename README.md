# S&P 500 inclusion model

A classroom model of adding SpaceX, OpenAI and Anthropic to the S&P 500. The model uses the professor’s June 15, 2026 index snapshot and refreshes available market data when run.

## Run the model

Install Python 3.12 and open a terminal in the project folder. On macOS or Linux, run the following commands. If the environment is already set up, start with the activation command.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

On Windows PowerShell, run the environment’s Python directly.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Each successful run prints the three tie-outs and saves [summary.csv](summary.csv) and [tesla_event_study.png](tesla_event_study.png). Use `python main.py --offline` to exercise every fallback. Add `--output-dir some_folder` to retain outputs in a separate location.

## Open the dashboard

```bash
python -m streamlit run app.py --server.address 127.0.0.1
```

On Windows, use `.\.venv\Scripts\python.exe` in place of `python`. Open [http://127.0.0.1:8501](http://127.0.0.1:8501). Edit the inputs in the sidebar and select **Apply assumptions**. **Download scenario CSV** saves the applied results and their sources from the current session. **Refresh market data** requests current quotes and loads event history through yfinance, which may cache historical responses. **Use offline data** switches to the documented fallbacks.

## Data and checks

| Status | Inputs |
| --- | --- |
| Manual | The June 15, 2026 Damodaran level and float-adjusted aggregate cap, 2025 dividends, P/E of 24×, three removals at $1B each, private valuations, net incomes and assumed free floats |
| Live | Yahoo Finance via yfinance supplies SPCX market cap, the latest `^GSPC` daily value and historical TSLA and `^GSPC` closes |
| Fallback | The guide’s $1,870B SpaceX valuation, the June 15 index level for display and [six sourced historical closes per series](data/SOURCES.md) |

The current index quote is display-only. The official float-adjusted denominator is proprietary, so the model uses the professor’s fixed snapshot for index units and the index dividend. The private valuations, net incomes and free floats are classroom inputs. Dollar figures are in billions unless indicated. The event study uses price returns from the November 16, 2020 session close. Abnormal returns are Tesla’s cumulative return less the S&P 500’s, in percentage points.

Run `python -m unittest discover -s tests -v` to verify the calculations, fallback behavior and dashboard interactions. See [AUDIT.md](AUDIT.md) for the independent calculations and reflection notes.

## Daily refresh

[The workflow](.github/workflows/refresh.yml) is scheduled for 6:17 p.m. Eastern every day, after the regular U.S. market close. GitHub uses UTC by default. The workflow explicitly sets `America/New_York`, so the target is 22:17 UTC during daylight saving time and 23:17 UTC during standard time. GitHub may queue the run after that time. [GitHub workflow scheduling](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onschedule)

With Actions enabled, open **Actions → Daily S&P 500 model refresh → Run workflow** and select the default branch. Each successful run stores its CSV and chart together as a 30-day artifact on the run’s summary page. [Run a workflow manually](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)
