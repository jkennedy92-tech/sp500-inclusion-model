"""Interactive front end for the same model used by main.py."""

from dataclasses import fields, replace
import os

import altair as alt
import pandas as pd
import streamlit as st

from data import Source, load_market_data, now_et
from inputs import BASE_AS_OF, BASE_FLOAT_CAP, BASE_INDEX_LEVEL, DEFAULT_SCENARIO, Scenario
from main import evaluate, summary_csv, summary_rows

st.set_page_config(page_title="S&P 500 inclusion model", page_icon="📈", layout="wide")
st.markdown(
    """
    <style>
    .stMainBlockContainer { max-width: 1230px; padding-top: 3.3rem; }
    h1 { letter-spacing: -0.04em; }
    [data-testid="stMetric"] { background: white; border-radius: 0.75rem; }
    [data-testid="stMetricValue"] { font-variant-numeric: tabular-nums; }
    </style>
    """,
    unsafe_allow_html=True,
)

# Values are applied as one scenario. Widget edits stay in the current browser session.
if "scenario" not in st.session_state:
    st.session_state.scenario = DEFAULT_SCENARIO


def reset_scenario() -> None:
    st.session_state.scenario = DEFAULT_SCENARIO
    st.session_state.scenario_edited_at = ""
    for field in fields(Scenario):
        st.session_state.pop(field.name, None)


def assumption(label: str, key: str, *, minimum=None, maximum=None, step=1.0, help=None):
    default = getattr(DEFAULT_SCENARIO, key)
    is_float_assumption = key.endswith("_float")
    display_value = default * 100 if is_float_assumption else default
    value = st.number_input(
        label, min_value=minimum, max_value=maximum, value=display_value,
        step=step, key=key, help=help,
    )
    return value / 100 if is_float_assumption else value


with st.sidebar:
    st.header("Scenario assumptions")
    with st.form("assumptions", border=False):
        controls = {}
        with st.expander("Index assumptions", expanded=True):
            controls["trailing_pe"] = assumption("Base trailing P/E (×)", "trailing_pe", minimum=0.01, step=0.25)
            controls["removed_company_cap"] = assumption("Cap per removed company ($bn)", "removed_company_cap", minimum=0.0)
            controls["removed_company_count"] = assumption("Companies removed", "removed_company_count", minimum=0, step=1)
        for label, key in (("SpaceX", "spacex"), ("OpenAI", "openai"), ("Anthropic", "anthropic")):
            with st.expander(label):
                if key == "spacex":
                    controls["spacex_fallback_valuation"] = assumption(
                        "Fallback valuation ($bn)", "spacex_fallback_valuation", minimum=0.0,
                        help="Used when the Yahoo Finance SPCX market cap is unavailable or offline mode is enabled.",
                    )
                else:
                    controls[f"{key}_valuation"] = assumption("Valuation ($bn)", f"{key}_valuation", minimum=0.0)
                controls[f"{key}_float"] = assumption("Free float (%)", f"{key}_float", minimum=0.0, maximum=100.0)
                controls[f"{key}_income"] = assumption("Net income ($bn)", f"{key}_income")
        if st.form_submit_button("Apply assumptions", type="primary", width="stretch"):
            st.session_state.scenario = Scenario(**controls)
            st.session_state.scenario_edited_at = now_et().isoformat(timespec="seconds")
    st.button("Reset to assignment defaults", on_click=reset_scenario, width="stretch")
    st.divider()
    offline = st.toggle("Use offline data", value=os.getenv("SP500_OFFLINE") == "1", key="use_offline")
    refresh = st.button("Refresh market data", width="stretch")

st.title("S&P 500 inclusion model")
st.caption("Hypothetical addition of SpaceX, OpenAI and Anthropic using the June 15, 2026 index snapshot.")

scenario = st.session_state.scenario
edited_at = st.session_state.get("scenario_edited_at", "")
if ("market" not in st.session_state or refresh or st.session_state.get("offline") != offline):
    with st.spinner("Loading market data…"):
        messages = []
        st.session_state.market = load_market_data(DEFAULT_SCENARIO, offline=offline, report=messages.append)
        st.session_state.feed_messages = messages
        st.session_state.offline = offline

market = st.session_state.market
if (
    market.spacex.provenance.status == "FALLBACK"
    and scenario.spacex_fallback_valuation != DEFAULT_SCENARIO.spacex_fallback_valuation
):
    # The user can change the fallback valuation without reloading the feeds.
    market = replace(market, spacex=replace(
        market.spacex, value=scenario.spacex_fallback_valuation,
        provenance=Source("FALLBACK", "Dashboard session override", edited_at,
                          details="User-entered valuation fallback for SPCX."),
    ))

try:
    result = evaluate(scenario, market)
except (AssertionError, RuntimeError, ValueError) as exc:
    st.error(f"Results withheld. {exc}")
    st.stop()

m = result.rebalance
pe = f"{m.new_pe:.2f}×" if m.new_pe is not None else "N/M"
top = st.columns(4)
top[0].metric("Combined weight", f"{m.combined_weight:.2%}", border=True,
              help="Float-adjusted capitalization of the three additions as a share of the new aggregate cap.")
top[1].metric("Pro forma P/E", pe, border=True, help="N/M indicates nonpositive pro forma earnings.")
top[2].metric("SpaceX valuation used", f"${market.spacex.value:,.2f}B", border=True,
              help=f"{market.spacex.provenance.status} · {market.spacex.provenance.as_of}")
top[3].metric("S&P 500 · display only", f"{market.sp500.value:,.2f}", border=True,
              help=f"{market.sp500.provenance.status} · {market.sp500.provenance.as_of}")
st.caption(f"SpaceX: {market.spacex.provenance.status} · S&P 500 display: {market.sp500.provenance.status}"
           f" · Feed refresh: {market.refreshed_at.replace('T', ' ')}")
st.download_button(
    "Download scenario CSV", summary_csv(summary_rows(result, market, scenario, edited_at)),
    file_name="sp500_scenario.csv", mime="text/csv", on_click="ignore",
)

if st.session_state.feed_messages:
    with st.expander(f"Fallbacks active ({len(st.session_state.feed_messages)})"):
        for message in st.session_state.feed_messages:
            st.write(message)

overview, study, provenance = st.tabs(["Index mechanics", "Tesla event study", "Data sources & checks"])

with overview:
    st.subheader("Constituent additions")
    company_table = pd.DataFrame(
        [{
            "Company": company.name,
            "Valuation ($bn)": company.valuation,
            "Free float (%)": company.free_float * 100,
            "Cap added ($bn)": company.cap_added,
            "Net income ($bn)": company.income,
            "Index weight (%)": weight * 100,
        } for company, weight in zip(m.companies, m.weights)]
    )
    formats = {name: st.column_config.NumberColumn(format="%.2f") for name in company_table.columns[1:]}
    st.dataframe(company_table, hide_index=True, width="stretch", column_config=formats)

    st.subheader("Index before and after the swap")
    st.caption(f"Added USD {m.cap_added:,.2f} billion of float-adjusted cap and removed USD {m.cap_removed:,.2f} billion.")
    comparison = pd.DataFrame([
        ("Index level (points)", f"{BASE_INDEX_LEVEL:,.2f}", f"{m.index_level_after:,.2f}"),
        ("Aggregate capitalization ($bn)", f"{BASE_FLOAT_CAP:,.2f}", f"{m.new_cap:,.2f}"),
        ("Index units (points per $bn)", f"{m.index_units:.6f}", f"{m.new_index_units:.6f}"),
        ("Aggregate earnings ($bn)", f"{m.base_earnings:,.2f}", f"{m.new_earnings:,.2f}"),
        ("Trailing P/E", f"{scenario.trailing_pe:.2f}×", pe),
    ], columns=["Metric", "Historical base / scenario assumptions", "Pro forma"])
    st.dataframe(comparison, hide_index=True, width="stretch")

with study:
    st.subheader("Tesla’s S&P 500 inclusion")
    st.caption("Cumulative price returns from the November 16, 2020 close. Month offsets start on the December 21 inclusion date.")
    events = result.events.copy()
    series = {"tesla_return": "Tesla", "sp500_return": "S&P 500", "abnormal_return": "Tesla minus S&P 500"}
    plot_data = events.melt(
        id_vars=["milestone", "session_date"], value_vars=list(series), var_name="series", value_name="return",
    )
    plot_data["series"] = plot_data["series"].map(series)
    chart = alt.Chart(plot_data).mark_line(point=True, strokeWidth=2.5).encode(
        x=alt.X("session_date:T", title=None, scale=alt.Scale(padding=12),
                axis=alt.Axis(format="%b %Y", labelOverlap=True)),
        y=alt.Y("return:Q", title="Cumulative return", axis=alt.Axis(format=".0%")),
        color=alt.Color("series:N", title=None, scale=alt.Scale(
            domain=list(series.values()), range=["#087c71", "#365587", "#aa5d33"]),
            legend=alt.Legend(orient="top", columns=3, labelLimit=180)),
        tooltip=[alt.Tooltip("milestone:N", title="Milestone"),
                 alt.Tooltip("session_date:T", title="Session", format="%b %d, %Y"),
                 alt.Tooltip("series:N", title="Series"), alt.Tooltip("return:Q", title="Return", format="+.2%")],
    ).properties(height=320).interactive(bind_y=False)
    st.altair_chart(chart, width="stretch")
    display = pd.DataFrame({
        "Milestone": events["milestone"],
        "Session": events["session_date"],
        "Tesla": events["tesla_return"].map("{:+.2%}".format),
        "S&P 500": events["sp500_return"].map("{:+.2%}".format),
        "Abnormal return": events["abnormal_return"].map(lambda value: f"{value * 100:+.2f} pp"),
    })
    st.dataframe(display, hide_index=True, width="stretch")
    st.caption("The three-month anniversary fell on Sunday, March 21, 2021. The table uses the March 19 close.")

with provenance:
    st.subheader("Source and observation dates")
    dated_sources = {
        "SpaceX market cap": market.spacex.provenance,
        "S&P 500 display level": market.sp500.provenance,
        "Tesla event closes": market.event_sources["TSLA"],
        "S&P 500 event closes": market.event_sources["^GSPC"],
    }
    edited = scenario != DEFAULT_SCENARIO
    table = [
        ("Historical index base", "MANUAL", BASE_AS_OF, "Damodaran snapshot supplied in Step 7", ""),
        ("Aggregate dividends", "MANUAL", "2025", "Aggregate dividends supplied in Step 7", ""),
        ("Scenario assumptions", "MANUAL", edited_at if edited else "Undated assignment",
         "User scenario based on Step 7" if edited else "Professor’s defaults in Step 7", ""),
    ]
    table.extend((label, source.status, source.as_of, source.source, source.retrieved_at)
                 for label, source in dated_sources.items())
    st.dataframe(pd.DataFrame(
        table, columns=["Input", "Status", "Observed / as of", "Source", "Retrieved"]
    ), hide_index=True, width="stretch")
    st.caption("Live inputs are retrieved at refresh. The S&P 500 display may show a partial trading session or the latest available close.")

    st.subheader("Assignment tie-outs")
    checks = pd.DataFrame(
        [(check.label, "TIE", f"{check.actual:,.6f}", f"{check.target:,.4f}", f"{check.tolerance:.8g}")
         for check in result.checks],
        columns=["Check", "Status", "Actual", "Target", "Absolute tolerance"],
    )
    st.dataframe(checks, hide_index=True, width="stretch")
