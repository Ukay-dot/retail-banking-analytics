"""RFM segmentation: score customers on recency, frequency and monetary value.

Each measure is scored 1 (worst) to 5 (best).

* Frequency and monetary value are scored by quintile: 5 means "in the top fifth
  of customers".
* Recency is scored on fixed day thresholds instead. A current account is used
  every few days, so recency quintiles would put customers who last transacted
  3-8 days ago in the bottom two scores and call them "at risk". A business
  threshold ("nothing for over a month") means the same thing for every customer.
"""

from __future__ import annotations

import pandas as pd

NEW_CUSTOMER_DAYS = 90
# Upper bound (days since last transaction) for recency scores 5, 4, 3 and 2; older is 1.
RECENCY_THRESHOLDS = [(7, 5), (14, 4), (30, 3), (60, 2)]

# Checked in order; the first rule that matches names the segment.
SEGMENT_RULES = [
    ("New", lambda d: d["tenure_days"] < NEW_CUSTOMER_DAYS),
    ("Inactive", lambda d: d["frequency"] == 0),
    ("Champions", lambda d: (d["r_score"] >= 4) & (d["f_score"] >= 4) & (d["m_score"] >= 4)),
    ("At risk", lambda d: (d["r_score"] <= 2) & (d["f_score"] >= 3)),
    ("Loyal", lambda d: (d["r_score"] >= 3) & (d["f_score"] >= 4)),
    ("Hibernating", lambda d: (d["r_score"] <= 2) & (d["f_score"] <= 2)),
    ("Potential", lambda d: (d["r_score"] >= 4) & (d["f_score"] == 3)),
    ("Low engagement", lambda d: (d["r_score"] >= 3) & (d["f_score"] <= 2)),
]
OTHER_SEGMENT = "Needs attention"
SEGMENT_ORDER = ["Champions", "Loyal", "Potential", "Low engagement", "Needs attention", "At risk", "Hibernating",
                 "Inactive", "New"]


def quintile_score(values: pd.Series, higher_is_better: bool = True) -> pd.Series:
    """Score 1-5 by quintile. Ties are broken by order of appearance so every quintile is used."""
    ranks = values.rank(method="first", ascending=higher_is_better)
    return pd.qcut(ranks, 5, labels=[1, 2, 3, 4, 5]).astype(int)


def recency_score(days: pd.Series) -> pd.Series:
    """5 = transacted within a week ... 1 = nothing for more than 60 days."""
    result = pd.Series(1, index=days.index)
    for limit, value in reversed(RECENCY_THRESHOLDS):
        result[days <= limit] = value
    return result


def score(features: pd.DataFrame) -> pd.DataFrame:
    """Add r/f/m scores and a segment. Scores use only customers who have transacted."""
    out = features.copy()
    scored = out["frequency"] > 0
    out[["r_score", "f_score", "m_score"]] = 0
    out.loc[scored, "r_score"] = recency_score(out.loc[scored, "recency_days"])
    out.loc[scored, "f_score"] = quintile_score(out.loc[scored, "frequency"])
    out.loc[scored, "m_score"] = quintile_score(out.loc[scored, "monetary"])
    out["segment_rfm"] = OTHER_SEGMENT
    assigned = pd.Series(False, index=out.index)
    for name, rule in SEGMENT_RULES:
        match = rule(out) & ~assigned
        out.loc[match, "segment_rfm"] = name
        assigned |= match
    return out


def summarise(scored: pd.DataFrame) -> pd.DataFrame:
    """Customers, share of customers, share of spend and typical behaviour per segment."""
    summary = scored.groupby("segment_rfm").agg(
        customers=("customer_id", "count"),
        spend=("monetary", "sum"),
        median_recency_days=("recency_days", "median"),
        median_transactions=("frequency", "median"),
        salaried_share=("salaried", "mean"),
    )
    summary["customer_share"] = summary["customers"] / summary["customers"].sum()
    summary["spend_share"] = summary["spend"] / summary["spend"].sum()
    order = [s for s in SEGMENT_ORDER if s in summary.index]
    return summary.loc[order].reset_index().rename(columns={"segment_rfm": "segment"})
