"""Early-warning rules for customers who are drifting away, and how to evaluate them.

The rules are written from features up to the scoring date only. Whether a
customer actually lapsed is measured afterwards, in the three months that follow,
so the evaluation is an honest test on unseen months.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

LAPSE_THRESHOLD = 0.25  # lapsed: next-quarter activity below 25% of the customer's own baseline


def lapsed(features: pd.DataFrame) -> pd.Series:
    """Outcome: customer-initiated transactions in the next three months fell below 25% of baseline."""
    return features["outcome_txns"] < LAPSE_THRESHOLD * features["baseline_txns"]


def rule_recent_silence(features: pd.DataFrame, days: int = 30) -> pd.Series:
    """Naive rule: no transaction in the last `days` days. Included as the comparison."""
    return features["days_since_last"] >= days


def rule_activity_drop(features: pd.DataFrame, ratio: float = 0.5) -> pd.Series:
    """Recent monthly activity fell below `ratio` of the customer's own baseline."""
    return features["recent_monthly"] < ratio * features["baseline_monthly"]


def rule_salary_stopped(features: pd.DataFrame) -> pd.Series:
    """Salary was paid in at least two baseline months but in neither of the last two months."""
    return (features["baseline_salaries"] >= 2) & (features["last_two_months_salaries"] == 0)


def rule_combined(features: pd.DataFrame) -> pd.Series:
    return rule_activity_drop(features) | rule_salary_stopped(features)


RULES = {
    "No transaction in 30 days": rule_recent_silence,
    "Activity fell by half": rule_activity_drop,
    "Salary stopped": rule_salary_stopped,
    "Activity fell by half OR salary stopped": rule_combined,
}


@dataclass(frozen=True)
class Evaluation:
    rule: str
    flagged: int
    true_positives: int
    false_positives: int
    false_negatives: int
    true_negatives: int

    @property
    def population(self) -> int:
        return self.true_positives + self.false_positives + self.false_negatives + self.true_negatives

    @property
    def precision(self) -> float:
        """Of the customers flagged, the share who did lapse."""
        return self.true_positives / self.flagged if self.flagged else 0.0

    @property
    def recall(self) -> float:
        """Of the customers who lapsed, the share the rule flagged in advance."""
        lapsed_total = self.true_positives + self.false_negatives
        return self.true_positives / lapsed_total if lapsed_total else 0.0

    @property
    def base_rate(self) -> float:
        return (self.true_positives + self.false_negatives) / self.population if self.population else 0.0

    @property
    def lift(self) -> float:
        """How many times more likely a flagged customer is to lapse than an average one."""
        return self.precision / self.base_rate if self.base_rate else 0.0


def evaluate(rule: str, flags: pd.Series, outcome: pd.Series) -> Evaluation:
    flags, outcome = flags.astype(bool), outcome.astype(bool)
    return Evaluation(
        rule=rule,
        flagged=int(flags.sum()),
        true_positives=int((flags & outcome).sum()),
        false_positives=int((flags & ~outcome).sum()),
        false_negatives=int((~flags & outcome).sum()),
        true_negatives=int((~flags & ~outcome).sum()),
    )


def evaluate_all(features: pd.DataFrame) -> pd.DataFrame:
    outcome = lapsed(features)
    rows = []
    for name, rule in RULES.items():
        e = evaluate(name, rule(features), outcome)
        rows.append({"rule": name, "flagged": e.flagged, "lapsed_and_flagged": e.true_positives,
                     "precision": e.precision, "recall": e.recall, "lift": e.lift})
    return pd.DataFrame(rows)
