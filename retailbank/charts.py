"""Static charts for the report (PNG).

Style rules: one y-axis per chart, thin 2px lines, recessive grid, direct labels
instead of legends where there are few series, and the colour-blind-safe palette
below assigned in fixed order.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import PercentFormatter  # noqa: E402

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
GREY = "#9c9c9c"
TEXT, TEXT_SECONDARY, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": TEXT_SECONDARY,
    "xtick.color": TEXT_SECONDARY, "ytick.color": TEXT_SECONDARY, "axes.titlesize": 12,
    "axes.titleweight": "bold", "axes.titlecolor": TEXT, "axes.titlelocation": "left",
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 100,
})


def _save(fig, path: Path) -> None:
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _month_labels(ax, months: pd.Series) -> None:
    ax.set_xticks(months)
    ax.set_xticklabels([m.strftime("%b") for m in months])


def activity(monthly: pd.DataFrame, path: Path) -> None:
    """Two small panels instead of one dual-axis chart."""
    months = pd.to_datetime(monthly["month"])
    fig, (left, right) = plt.subplots(1, 2, figsize=(10, 3.4))
    left.plot(months, monthly["active_rate"], color=BLUE, linewidth=2, marker="o", markersize=4)
    left.set_title("Share of customers active in the month")
    left.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    left.set_ylim(0.8, 1.0)
    left.set_yticks([0.80, 0.84, 0.88, 0.92, 0.96, 1.00])
    right.plot(months, monthly["transactions_per_active"], color=BLUE, linewidth=2, marker="o", markersize=4)
    right.set_title("Transactions per active customer")
    right.set_ylim(0, 14)
    for ax in (left, right):
        _month_labels(ax, months)
    _save(fig, path)


def channel_shift(shares: pd.DataFrame, path: Path) -> None:
    data = shares.pivot(index="month", columns="channel", values="share")
    data.index = pd.to_datetime(data.index)
    fig, ax = plt.subplots(figsize=(8, 4))
    for channel, color in [("BRANCH", ORANGE), ("MOBILE", BLUE), ("INTERNET", AQUA)]:
        ax.plot(data.index, data[channel], color=color, linewidth=2)
        last = data[channel].iloc[-1]
        ax.annotate(f"{channel.title()} {last:.0%}", (data.index[-1], last), xytext=(8, 0),
                    textcoords="offset points", va="center", color=TEXT, fontsize=10)
    ax.set_title("Transfers and bill payments by channel, share of transactions")
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_ylim(0, 0.6)
    _month_labels(ax, data.index)
    _save(fig, path)


def digital_by_age(by_age: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 3.8))
    y = range(len(by_age))
    for i, row in enumerate(by_age.itertuples()):
        ax.plot([row.digital_share_jan, row.digital_share_dec], [i, i], color=GRID, linewidth=3, zorder=1)
    ax.scatter(by_age["digital_share_jan"], y, color=GREY, s=60, zorder=2, label="January")
    ax.scatter(by_age["digital_share_dec"], y, color=BLUE, s=60, zorder=3, label="December")
    for i, row in enumerate(by_age.itertuples()):
        ax.annotate(f"+{row.change * 100:.0f} pts", (row.digital_share_dec, i), xytext=(10, 0),
                    textcoords="offset points", va="center", color=TEXT_SECONDARY, fontsize=9)
    ax.set_yticks(list(y))
    ax.set_yticklabels(by_age["age_band"])
    ax.invert_yaxis()
    ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_xlim(0, 1.05)
    ax.set_title("Digital share of transfers and bill payments, by age band")
    ax.legend(loc="lower right", frameon=False)
    _save(fig, path)


def rfm_segments(summary: pd.DataFrame, path: Path) -> None:
    data = summary[summary["customers"] >= 20]  # tiny segments are listed in the table instead
    fig, ax = plt.subplots(figsize=(8, 4.2))
    y = range(len(data))
    height = 0.38
    ax.barh([i - height / 2 for i in y], data["customer_share"], height=height - 0.04, color=BLUE,
            label="Share of customers")
    ax.barh([i + height / 2 for i in y], data["spend_share"], height=height - 0.04, color=ORANGE,
            label="Share of spend")
    for i, row in enumerate(data.itertuples()):
        ax.annotate(f"{row.customer_share:.0%}", (row.customer_share, i - height / 2), xytext=(4, 0),
                    textcoords="offset points", va="center", fontsize=9, color=TEXT)
        ax.annotate(f"{row.spend_share:.0%}", (row.spend_share, i + height / 2), xytext=(4, 0),
                    textcoords="offset points", va="center", fontsize=9, color=TEXT)
    ax.set_yticks(list(y))
    ax.set_yticklabels(data["segment"])
    ax.invert_yaxis()
    ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_xlim(0, 0.7)
    ax.grid(axis="y", visible=False)
    ax.set_title("RFM segments: customers and spend")
    ax.legend(loc="lower right", frameon=False)
    _save(fig, path)


def early_warning(evaluation: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 3.8))
    y = range(len(evaluation))
    height = 0.38
    ax.barh([i - height / 2 for i in y], evaluation["precision"], height=height - 0.04, color=BLUE,
            label="Precision: flagged customers who lapsed")
    ax.barh([i + height / 2 for i in y], evaluation["recall"], height=height - 0.04, color=ORANGE,
            label="Recall: lapsing customers flagged")
    for i, row in enumerate(evaluation.itertuples()):
        ax.annotate(f"{row.precision:.0%}", (row.precision, i - height / 2), xytext=(4, 0),
                    textcoords="offset points", va="center", fontsize=9, color=TEXT)
        ax.annotate(f"{row.recall:.0%}", (row.recall, i + height / 2), xytext=(4, 0),
                    textcoords="offset points", va="center", fontsize=9, color=TEXT)
    ax.set_yticks(list(y))
    ax.set_yticklabels(evaluation["rule"])
    ax.invert_yaxis()
    ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_xlim(0, 1.1)
    ax.grid(axis="y", visible=False)
    ax.set_title("Early-warning rules scored at 30 Sep, tested on Oct-Dec")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2, frameon=False)
    _save(fig, path)
