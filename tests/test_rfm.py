"""RFM scoring and segment rules, on hand-made inputs."""

import pandas as pd
import pytest

from retailbank import rfm


@pytest.mark.parametrize("days, expected", [
    (0, 5), (7, 5), (8, 4), (14, 4), (15, 3), (30, 3), (31, 2), (60, 2), (61, 1), (365, 1),
])
def test_recency_score_thresholds(days, expected):
    assert rfm.recency_score(pd.Series([days])).iloc[0] == expected


def test_quintile_score_uses_every_quintile_and_orders_correctly():
    values = pd.Series(range(1, 11))  # 10 customers -> two per quintile
    scores = rfm.quintile_score(values)
    assert scores.tolist() == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]


def test_quintile_score_breaks_ties_instead_of_failing():
    # Many identical values would make qcut fail on duplicate edges without the rank step.
    scores = rfm.quintile_score(pd.Series([3] * 10))
    assert sorted(scores.value_counts().tolist()) == [2, 2, 2, 2, 2]


def customer(**overrides):
    row = {"customer_id": "C", "tenure_days": 400, "recency_days": 2, "frequency": 100,
           "monetary": 1000.0, "salaried": True}
    row.update(overrides)
    return row


def segment_of(r, f, m, **overrides):
    """Segment for a customer with the given scores, applying the rules directly."""
    frame = pd.DataFrame([customer(**overrides)])
    frame[["r_score", "f_score", "m_score"]] = [r, f, m]
    for name, rule in rfm.SEGMENT_RULES:
        if bool(rule(frame).iloc[0]):
            return name
    return rfm.OTHER_SEGMENT


@pytest.mark.parametrize("r, f, m, expected", [
    (5, 5, 5, "Champions"),
    (4, 4, 4, "Champions"),
    (5, 5, 3, "Loyal"),        # frequent and recent but spends less
    (3, 4, 5, "Loyal"),        # recency 3 is not Champions
    (2, 5, 5, "At risk"),      # good customer who has gone quiet
    (1, 3, 1, "At risk"),
    (1, 2, 5, "Hibernating"),
    (5, 3, 2, "Potential"),
    (3, 1, 1, "Low engagement"),
    (3, 3, 3, rfm.OTHER_SEGMENT),
])
def test_segment_rules(r, f, m, expected):
    assert segment_of(r, f, m) == expected


def test_new_customers_take_priority_over_scores():
    assert segment_of(5, 5, 5, tenure_days=30) == "New"


def test_score_assigns_inactive_and_does_not_score_them():
    features = pd.DataFrame([
        customer(customer_id="A", frequency=0, monetary=0.0, recency_days=None),
        *[customer(customer_id=f"B{i}", frequency=10 + i, monetary=100.0 * i, recency_days=i) for i in range(10)],
    ])
    scored = rfm.score(features)
    inactive = scored.set_index("customer_id").loc["A"]
    assert inactive["segment_rfm"] == "Inactive"
    assert (inactive[["r_score", "f_score", "m_score"]] == 0).all()
    # The ten active customers fill the five quintiles exactly, untouched by the inactive one.
    assert sorted(scored.loc[scored["customer_id"] != "A", "f_score"].value_counts().tolist()) == [2] * 5


def test_summarise_shares_add_up_and_follow_segment_order():
    scored = pd.DataFrame({
        "customer_id": list("ABCD"),
        "segment_rfm": ["Champions", "Champions", "At risk", "New"],
        "monetary": [600.0, 200.0, 150.0, 50.0],
        "recency_days": [1, 3, 70, 5],
        "frequency": [100, 80, 50, 4],
        "salaried": [True, False, False, True],
    })
    summary = rfm.summarise(scored).set_index("segment")
    assert list(summary.index) == ["Champions", "At risk", "New"]
    assert summary.loc["Champions", "customers"] == 2
    assert summary.loc["Champions", "customer_share"] == pytest.approx(0.5)
    assert summary.loc["Champions", "spend_share"] == pytest.approx(0.8)
    assert summary["spend_share"].sum() == pytest.approx(1.0)
    assert summary.loc["Champions", "salaried_share"] == pytest.approx(0.5)
