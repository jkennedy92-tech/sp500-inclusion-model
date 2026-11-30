"""Tesla event returns from daily closes and a chart for the saved run."""

from pathlib import Path

import pandas as pd

ANNOUNCEMENT = pd.Timestamp("2020-11-16")
INCLUSION = pd.Timestamp("2020-12-21")
# S&P DJI announced inclusion November 16, effective before the open December 21.
# Exclude AIV: its pre-inclusion spinoff distorted the comparison.
# Use the prior trading session when an anniversary falls on a nontrading day.
# Of these specific anniversaries, only March 21, 2021 (Sunday) needs rolling.
MILESTONES = {
    "Announcement": (ANNOUNCEMENT, ANNOUNCEMENT),
    "Inclusion": (INCLUSION, INCLUSION),
    "+1 month": (INCLUSION + pd.DateOffset(months=1), pd.Timestamp("2021-01-21")),
    "+3 months": (INCLUSION + pd.DateOffset(months=3), pd.Timestamp("2021-03-19")),
    "+6 months": (INCLUSION + pd.DateOffset(months=6), pd.Timestamp("2021-06-21")),
    "+12 months": (INCLUSION + pd.DateOffset(months=12), pd.Timestamp("2021-12-21")),
}


def calculate_returns(closes: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for label, (target, session) in MILESTONES.items():
        tesla, sp500 = closes.loc[session, ["TSLA", "^GSPC"]]
        tesla_return = tesla / closes.at[ANNOUNCEMENT, "TSLA"] - 1
        sp500_return = sp500 / closes.at[ANNOUNCEMENT, "^GSPC"] - 1
        rows.append({
            "milestone": label,
            "target_date": target.date(),
            "session_date": session.date(),
            "TSLA": tesla,
            "^GSPC": sp500,
            "tesla_return": tesla_return,
            "sp500_return": sp500_return,
            "abnormal_return": tesla_return - sp500_return,
        })
    return pd.DataFrame(rows)


def save_chart(events: pd.DataFrame, source_note: str, path: Path) -> None:
    from math import ceil, floor

    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1440, 760), "#ffffff")
    draw = ImageDraw.Draw(image)
    title, body, small = (ImageFont.load_default(size=size) for size in (36, 21, 17))
    navy, muted = "#172940", "#475569"
    draw.text((58, 42), "Tesla's S&P 500 inclusion", font=title, fill=navy)
    draw.text((58, 91), "Cumulative price returns since the November 16, 2020 close",
              font=body, fill=muted)

    series = (
        ("tesla_return", "Tesla", "#087c71"),
        ("sp500_return", "S&P 500", "#365587"),
        ("abnormal_return", "Tesla minus S&P 500", "#aa5d33"),
    )
    dates = events["session_date"].tolist()
    columns = [column for column, _, _ in series]
    minimum = min(0, floor(events[columns].min().min() * 4) / 4)
    maximum = max(0.25, ceil(events[columns].max().max() * 4) / 4)
    left, top, right, bottom = 115, 198, 1354, 588

    def x(date):
        return left + (right - left) * (date - dates[0]).days / (dates[-1] - dates[0]).days

    def y(value):
        return bottom - (bottom - top) * (value - minimum) / (maximum - minimum)

    for step in range(round(minimum * 4), round(maximum * 4) + 1):
        tick = step / 4
        draw.line((left, y(tick), right, y(tick)), fill="#e2e8f0" if step else "#94a3b8", width=2)
        draw.text((left - 15, y(tick)), f"{tick:.0%}", font=small, fill=muted, anchor="rm")

    legend_x = left
    for column, label, color in series:
        draw.line((legend_x, 155, legend_x + 27, 155), fill=color, width=4)
        draw.text((legend_x + 36, 155), label, font=small, fill=navy, anchor="lm")
        legend_x += 72 + round(draw.textlength(label, font=small))
        points = [(x(date), y(value)) for date, value in zip(dates, events[column])]
        draw.line(points, fill=color, width=5, joint="curve")
        for px, py in points:
            draw.ellipse((px - 5, py - 5, px + 5, py + 5), fill=color)

    labels = (("Nov 16", "2020"), ("Dec 21", "Inclusion"), ("+1 month",),
              ("+3 months",), ("+6 months",), ("+12 months",))
    for date, lines in zip(dates, labels, strict=True):
        for line, label in enumerate(lines):
            draw.text((x(date), bottom + 20 + line * 21), label, font=small, fill=muted, anchor="mt")
    for offset, note in enumerate(source_note.split(" | ")):
        draw.text((58, 675 + offset * 25), note, font=small, fill=muted)
    image.save(path, format="PNG")
