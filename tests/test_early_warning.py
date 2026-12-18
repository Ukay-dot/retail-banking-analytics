"""Early-warning rules and their evaluation, on hand-made inputs."""

import pandas as pd
import pytest

from retailbank import early_warning as ew


def features(**columns):
    defaults = {"baseline_txns": 30, "outcome_txns": 30, "days_since_last": 2, "baseline_monthly": 10.0,
                "recent_monthly": 10.0, "baseline_salaries": 3, "last_two_months_salaries": 2}
    defaults.update(columns)
    return pd.DataFrame([defaults])


@pytest.mark.parametrize("outcome, expected", [(7, True), (7.5, False), (8, False), (0, True)])
def test_lapsed_is_below_a_quarter_of_baseline(outcome, expected):
    assert bool(ew.lapsed(features(baseline_txns=30, outcome_txns=outcome)).iloc[0]) is expected


@pytest.mark.parametrize("days, expected", [(29, False), (30, True), (45, True)])
def test_recent_silence(days, expected):
    assert bool(ew.rule_recent_silence(features(days_since_last=days)).iloc[0]) is expected


@pytest.mark.parametrize("recent, expected", [(4.9, True), (5.0, False), (12.0, False)])
def test_activity_drop_is_relative_to_own_baseline(recent, expected):
    assert bool(ew.rule_activity_drop(features(baseline_monthly=10.0, recent_monthly=recent)).iloc[0]) is expected


@pytest.mark.parametrize("baseline, last_two, expected", [
    (3, 0, True),   # was paid, now is not
    (2, 0, True),
    (1, 0, False),  # one payment is not an established salary
    (0, 0, False),  # never salaried: nothing has stopped
    (3, 1, False),
])
def test_salary_stopped(baseline, last_two, expected):
    flags = ew.rule_salary_stopped(features(baseline_salaries=baseline, last_two_months_salaries=last_two))
    assert bool(flags.iloc[0]) is expected


def test_combined_is_either_rule():
    frame = pd.concat([
        features(recent_monthly=2.0),                                      # activity drop only
        features(baseline_salaries=3, last_two_months_salaries=0),        # salary stopped only
        features(),                                                        # neither
    ], ignore_index=True)
    assert ew.rule_combined(frame).tolist() == [True, True, False]


def test_evaluation_counts_and_ratios():
    # 10 customers, 4 lapsed. The rule flags 5: 3 of the lapsed and 2 others.
    flags = pd.Series([1, 1, 1, 0, 1, 1, 0, 0, 0, 0])
    outcome = pd.Series([1, 1, 1, 1, 0, 0, 0, 0, 0, 0])
    e = ew.evaluate("test", flags, outcome)
    assert (e.true_positives, e.false_positives, e.false_negatives, e.true_negatives) == (3, 2, 1, 4)
    assert e.flagged == 5 and e.population == 10
    assert e.precision == pytest.approx(0.6)
    assert e.recall == pytest.approx(0.75)
    assert e.base_rate == pytest.approx(0.4)
    assert e.lift == pytest.approx(1.5)


def test_evaluation_of_a_rule_that_flags_nobody_is_zero_not_an_error():
    e = ew.evaluate("none", pd.Series([0, 0, 0]), pd.Series([1, 0, 0]))
    assert e.precision == 0.0 and e.recall == 0.0 and e.lift == 0.0


def test_evaluate_all_has_one_row_per_rule():
    frame = pd.concat([features(outcome_txns=0, recent_monthly=1.0), features()], ignore_index=True)
    result = ew.evaluate_all(frame)
    assert list(result["rule"]) == list(ew.RULES)
    assert set(result.columns) == {"rule", "flagged", "lapsed_and_flagged", "precision", "recall", "lift"}
