# Calculation audit and reflection notes

## Base and rebalance

The calculations below were recomputed independently using Python’s decimal arithmetic and the Step 7 assumptions. Dollar values are in billions. The index level and index dividend are in points. The level check uses a tolerance of 0.00000001 points for floating-point roundoff.

| Metric | Independent calculation using the SpaceX fallback | Result |
| --- | --- | ---: |
| Base index units | 7,554.29 ÷ 63,498.44 | 0.1189681195 |
| Index dividend | 664.90 × base index units | 79.10190268 |
| Float-adjusted cap added | 1,870 × 100% + 852 × 100% + 965 × 100% | 3,687.00 |
| Cap removed | 1 × 3 | 3.00 |
| New aggregate cap | 63,498.44 + 3,687 − 3 | 67,182.44 |
| New index units | 7,554.29 ÷ 67,182.44 | 0.1124444126 |
| Index level after the swap | 67,182.44 × new index units | 7,554.29 |
| Index weights | Each float-adjusted addition ÷ 67,182.44 | 2.7835%, 1.2682%, 1.4364% |
| Combined weight | 3,687 ÷ 67,182.44 | 5.4880% |
| Base earnings | 63,498.44 ÷ 24 | 2,645.7683 |
| New earnings | Base earnings + 0 − 15 − 8 | 2,622.7683 |
| New P/E | 67,182.44 ÷ new earnings | 25.6151× |

The 0.1189681195 units differ from the guide’s 0.1190 target by 0.0000318805. The 79.10190268 dividend differs from 79.12 by 0.01809732. Both satisfy their stated tolerances. The model uses full precision through the calculation.

The saved November 30, 2026 run used all four Yahoo feeds. Its SpaceX valuation was $1,858.98B, giving a 5.4725% combined weight and 25.6109× pro forma P/E. The S&P 500 daily value of 7,348.79 was captured intraday. The base and post-swap level both remained 7,554.29.

The Yahoo SPCX market cap divided by the same quote’s price implied approximately 13.581B shares. SpaceX’s 10-Q lists 8,246,541,218 Class A and 5,334,522,491 Class B shares as of October 15, 2026, which sum to approximately 13.581B. The filing is a dated cross-check for share count. The model uses Yahoo’s returned cap on each refresh. [SpaceX 10-Q cover page](https://www.sec.gov/Archives/edgar/data/1181412/000162828026066880/R1.htm)

## Tesla event study

Both series start at the November 16, 2020 closing price. The December 21, 2020 inclusion close gives a 59.2443% Tesla price return and a 1.8751% S&P 500 price return, for an abnormal return of 57.3691 percentage points. At +12 months the corresponding values are 129.9811%, 28.1871% and 101.7940 percentage points. The test suite checks all six rows. The live results and the sourced CSV agree at the precision shown. Interpret the gap as a benchmark-relative price return. [Closing-price sources and exact dates](data/SOURCES.md)

## Issues and resolutions

- **Package and feed access.** Package installation initially hit DNS and download timeouts. Reusing compatible local packages and verifying the downloaded yfinance wheels against PyPI unblocked testing. Once downloads recovered, a fresh install from requirements.txt succeeded in an isolated Python 3.12 environment and passed the dependency check. Yahoo supplied SPCX, the display level and both historical series.
- **Trading dates.** The three-month inclusion anniversary landed on a Sunday. The study uses the preceding Friday, March 19, 2021. Missing required observations switch the affected series to the bundled data.
- **Market data outages.** Forced offline mode, simulated feed exceptions and incomplete history all produced labeled outputs. A forced dividend tie-out failure left the previous CSV intact and withheld the model results.
- **Source dates.** The instructions say which valuation assumptions to use and omit observation dates for the OpenAI, Anthropic and SpaceX fallback figures. These are labeled as undated classroom inputs. The historical base has the June 15, 2026 date and the aggregate dividends refer to 2025.
- **Dashboard and scheduling.** The dashboard uses the same calculation and tie-outs as the CLI. Streamlit and local Chrome tests exercised scenario recalculation and the output tabs. The workflow passed actionlint and YAML validation. Its installation, tests and refresh commands succeeded locally in a clean environment. The hosted schedule and artifact upload require a GitHub repository with Actions enabled.
- **Scenario export.** The dashboard’s CSV uses the same format as the command-line model. It includes the current applied scenario and identifies changed assumptions as session overrides. Historical prices remain provider-sourced when yfinance serves them from its in-process history cache.
