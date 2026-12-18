# Retail Banking Transaction Analytics

Customer activity, channel migration and early warning of customers drifting away, from a year of current-account transactions. Built with SQL (DuckDB), Python (pandas) and matplotlib, and tested with pytest.

> All data is synthetic, produced by a seeded generator in this repository. No real customer or employer data is used. Every result below comes from [`docs/report.md`](docs/report.md), which `python -m retailbank.report` generates and a test keeps in step with the code.

## Business problem

A retail bank's current-account base looks stable on a balance sheet long before it stops being stable in behaviour. Customers rarely close an account when they leave. They move their salary, then their bills, then stop using the card, and the account goes quiet. By the time it is formally dormant, the relationship is already lost.

This project answers five questions a retail banking or customer analytics team would ask of a year of transactions:

1. **How active is the customer base each month?**
2. **How is channel usage shifting** between branch, mobile and internet banking?
3. **Who is moving to digital, and who is not?** (by age band)
4. **Which customers matter most, and which are slipping?** (RFM segmentation)
5. **Can we spot customers drifting away before they go**, using only data available at the time, and how good is that warning when tested on the months that follow?

## Dataset

[`generator/generate_data.py`](generator/generate_data.py) simulates calendar year 2025 for a fictional bank (seed 2025, about 7 seconds to run):

| File | Rows | Contents |
|---|---:|---|
| `data/customers.csv` | 4,440 | customer id, birth year, age band, segment (mass / affluent), home branch, join date |
| `data/transactions.parquet` | 578,306 | timestamp, type, direction (DR/CR), channel, amount |
| `data/planted_scenarios.json` | – | the behaviours deliberately built into the data (below) |
| `data/answer_key.csv` | 4,440 | each customer's hidden behaviour. **Read by the tests only** |

Transaction types are card payments, ATM and branch withdrawals, deposits, transfers in and out, bill payments, salary credits and monthly account fees. Transfers and bill payments can be made in branch, on mobile or on internet banking, so they are the transactions in which a customer's choice of channel can be seen.

### Planted scenarios

Synthetic data only tests an analysis if you know what is in it. The generator plants these behaviours and writes them to [`data/planted_scenarios.json`](data/planted_scenarios.json):

| Scenario | What the generator does |
|---|---|
| `channel_migration` | Transfers and bill payments shift from branch to mobile and internet every month. Younger customers start more digital and move faster. |
| `gradual_lapse` | About 10% of customers start drifting away in a month between June and November. Activity falls by 60% a month and stops after four months, salary credits stop, and the first month brings one large transfer out. |
| `irregular_users` | About 6% of customers transact rarely and unevenly without leaving. |
| `new_customers` | 40 customers join each month from February. |
| `december_uplift` | Customers transact about 12% more in December. |

The analysis code (`retailbank/` and `sql/`) never reads the answer key, and a test fails if it ever does. The tests then use the answer key to check that the analysis finds what was planted.

## Methodology

```mermaid
flowchart LR
    G[generator] --> D[(customers.csv<br/>transactions.parquet)]
    G --> K[(answer_key.csv)]
    D --> V[sql/00_views.sql<br/>DuckDB views]
    V --> Q[sql/01-05<br/>queries]
    Q --> P[retailbank<br/>rfm.py · early_warning.py]
    P --> R[docs/report.md<br/>docs/charts]
    K -. tests only .-> T[tests]
    R --> T
```

**Customer activity.** Salary credits and account fees happen whether or not a customer is engaged, so they are excluded from every activity measure (the `customer_activity` view). A customer is *active* in a month if they made at least one transaction themselves.

**Channel shift (Q2, Q3).** Share of transfers and bill payments made in each channel per month. Card, ATM and fee transactions are left out because they offer no choice of channel.

**RFM segmentation (Q4)**, as at 31 December 2025, over the previous 12 months:

* *Recency*: days since the customer's last own transaction, scored on fixed business thresholds: ≤7 days = 5, ≤14 = 4, ≤30 = 3, ≤60 = 2, older = 1. Quintiles were tried first and rejected. On a current account most customers transact every few days, so quintiles labelled someone last seen eight days ago as "at risk".
* *Frequency* and *monetary value* (the customer's own debits): scored 1–5 by quintile.
* Segments are assigned by ordered rules in [`retailbank/rfm.py`](retailbank/rfm.py): New (under 90 days' tenure), Inactive, Champions, At risk, Loyal, Hibernating, Potential, Low engagement, and *Needs attention* for the few that match no rule.

**Early warning (Q5).** The rules are scored at 30 September 2025 using only data up to that date. Each is then tested on what actually happened from October to December:

* *Population*: 3,855 customers who joined before April, made at least 6 transactions from April to June (the baseline), and were still active from July to September (the recent window). Customers who are already silent are a dormancy case, not an early warning.
* *Outcome*: the customer *lapsed* if their October–December activity fell below 25% of their own April–June activity.
* *Rules* ([`retailbank/early_warning.py`](retailbank/early_warning.py)):
  * **No transaction in 30 days**: the simple comparison rule.
  * **Activity fell by half**: the recent monthly average fell below half of the customer's own baseline.
  * **Salary stopped**: a salary was paid in at least two baseline months, but in neither August nor September.
  * The combination: activity fell by half **or** salary stopped.
* *Measures*:
  * **Precision**: of the customers flagged, the share who lapsed.
  * **Recall**: of the customers who lapsed, the share flagged in advance.
  * **Lift**: precision divided by the base lapse rate.

The thresholds are round business values chosen before scoring, not tuned to this data.

## Implementation

```
generator/generate_data.py     seeded synthetic data and planted scenarios
sql/00_views.sql               views: customers, transactions, customer_activity
sql/01_monthly_activity.sql    Q1
sql/02_channel_shift.sql       Q2
sql/03_digital_by_age.sql      Q3
sql/04_customer_features.sql   recency, frequency, monetary, tenure, salaried ($as_of)
sql/05_early_warning_features.sql  baseline / recent / outcome windows ($score_date)
retailbank/db.py               DuckDB connection and query runner
retailbank/rfm.py              RFM scoring and segment rules
retailbank/early_warning.py    lapse outcome, rules, precision / recall / lift
retailbank/charts.py           the five charts
retailbank/report.py           runs everything, writes docs/report.md and docs/charts/
tests/                         pytest suite (see Testing)
```

Data preparation and aggregation are done in SQL. Python does the scoring and the evaluation, which are easier to express and to unit-test as small functions.

**Why DuckDB.** DuckDB runs in-process and reads CSV and Parquet directly, so the whole project runs with `pip install` and no database server. The SQL is standard and ports to SQL Server with mechanical changes: `date_trunc` → `DATETRUNC`, `COUNT(*) FILTER (WHERE …)` → `SUM(CASE WHEN … THEN 1 ELSE 0 END)`, `INTERVAL` arithmetic → `DATEADD`. My [SQL data engineering project](https://github.com/Ukay-dot/sql-data-engineering) shows the SQL Server side.

## Results

### 1. Activity held at about 96% until June, then fell to 89% by December

![Monthly activity](docs/charts/01_activity.png)

| | Jan | Jun | Sep | Dec |
|---|---:|---:|---:|---:|
| Customers on book | 4,000 | 4,200 | 4,320 | 4,440 |
| Active in the month | 96.5% | 96.5% | 93.7% | 88.9% |
| Transactions per active customer | 10.6 | 10.4 | 10.3 | 11.6 |

The book grew by 440 customers, but in December 492 customers on the book made no transaction of their own. Customers who stayed active kept the same level of activity; the December rise to 11.6 is the planted seasonal uplift. The decline comes from customers leaving activity altogether, not from everyone transacting a little less. That is why the early-warning question matters.

### 2. Mobile overtook branch in July

![Channel shift](docs/charts/02_channel_shift.png)

Branch share of transfers and bill payments fell from **45.9%** in January to **33.0%** in December, about one percentage point a month. Mobile rose from 35.4% to **44.1%** and passed branch in July. Internet banking rose more slowly, from 18.7% to 22.9%.

### 3. Every age band moved, but the over-65s barely did

![Digital share by age band](docs/charts/03_digital_by_age.png)

| Age band | Digital share Jan | Dec | Change |
|---|---:|---:|---:|
| 18–24 | 79.2% | 91.2% | +12.0 pts |
| 25–34 | 70.4% | 85.7% | +15.3 pts |
| 35–44 | 58.2% | 73.4% | +15.2 pts |
| 45–54 | 46.3% | 58.8% | +12.4 pts |
| 55–64 | 32.4% | 42.5% | +10.1 pts |
| 65+ | 18.3% | 24.6% | +6.3 pts |

Three in four transfers and bill payments by customers aged 65 and over still go through a branch.

### 4. 30% of customers make 58% of spend, and 95 high-value customers have gone quiet

![RFM segments](docs/charts/04_rfm_segments.png)

| Segment | Customers | Share of customers | Share of spend | Median days since last transaction | Salaried |
|---|---:|---:|---:|---:|---:|
| Champions | 1,343 | 30.2% | 58.1% | 1 | 52.9% |
| Loyal | 382 | 8.6% | 6.0% | 1 | 42.7% |
| Potential | 826 | 18.6% | 14.0% | 2 | 46.7% |
| Low engagement | 1,269 | 28.6% | 12.1% | 3 | 45.2% |
| At risk | 95 | 2.1% | 3.8% | 70 | 10.5% |
| Hibernating | 391 | 8.8% | 5.1% | 99 | 21.0% |
| New | 118 | 2.7% | 0.4% | 2 | 12.7% |

*Needs attention* (15 customers) and *Inactive* (1) are in the full table in the report.

**At risk** customers transacted often during the year (median 122 transactions) and have now been silent for a median of 70 days. Only 10.5% still receive a salary into the account, against 43–53% in the active segments. Their main banking relationship has probably already moved.

### 5. A two-signal rule flags 6% of customers, and four in five of them go on to lapse

![Early-warning rules](docs/charts/05_early_warning.png)

Base lapse rate in the October–December window: **8.1%** of 3,855 customers.

| Rule (scored 30 Sep) | Flagged | Precision | Recall | Lift |
|---|---:|---:|---:|---:|
| No transaction in 30 days | 126 | 90.5% | 36.5% | 11.2× |
| Activity fell by half | 213 | 77.5% | 52.9% | 9.6× |
| Salary stopped | 98 | 100.0% | 31.4% | 12.4× |
| **Activity fell by half OR salary stopped** | **234** | **79.5%** | **59.6%** | **9.8×** |

* The simple 30-day silence rule is precise, but by the time a customer has been silent for a month it misses nearly two thirds of those who lapse.
* The combined rule finds 186 of the 312 customers who went on to lapse, and flags 48 who did not. That is a call list of 234 customers, or 6% of the population.
* Having a salary paid in does not protect a customer: the lapse rate was 8.1% for both salaried and non-salaried customers. *Losing* the salary is what signals a customer leaving.

**When does the warning come?** Checked against the planted scenarios, using the answer key in the tests:

* The combined rule flags almost all customers whose drift began in June or July.
* It flags three quarters of those who began in August.
* It flags only 5% of those whose drift began in September, the scoring month itself.

The rules see a customer leaving about two months after it starts.

## Recommendations

These recommendations are for the fictional bank in the data. They show how the results would be used, not advice drawn from real customers.

1. **Run the combined rule every month and hand its list to the retention team.** At about 6% of established customers it is a list a team can work through. Four in five flagged customers lapse if nothing is done.
2. **Treat a stopped salary as an immediate trigger**, not something to wait for at month end. It is the strongest single signal here. Its 100% precision is partly an artefact of the simulation, where only leaving customers stop their salary. In a real book, job changes and retirement also stop salaries, so expect lower precision.
3. **Look for an earlier signal.** The rules miss drift in its first month. A next step would be to test whether a single large transfer out, compared with the customer's own history, gives earlier warning.
4. **Contact the 95 At-risk customers first.** They were among the most active customers of the year, and most no longer receive a salary into the account.
5. **Plan branch capacity for roughly one point a month less transfer and bill-payment volume, and target assisted digital onboarding at customers over 55.** They are the slowest to move and still do most of these transactions in branch.

## Limitations

* The data is synthetic. Its patterns are cleaner than a real bank's, and the precision figures in particular would be lower on real customers.
* The rules are evaluated on one quarter, October to December. A real deployment would tune thresholds on one period and confirm them on another.
* Lapse is defined by activity, not account closure, because closures are rare and come long after the customer has gone.

## Testing

62 tests, about 6 seconds once the data is generated:

| File | What it checks |
|---|---|
| `test_sql_logic.py` | Every query on a tiny hand-written dataset whose answers are worked out in the comments: on-book and active counts, salary and fee exclusion, months with no activity, channel shares, January vs December by age band, RFM features at two dates, and the early-warning windows including the boundary instant 1 October 00:00 |
| `test_rfm.py` | Recency thresholds at every boundary, quintile scoring with ties, each segment rule, rule priority, inactive customers excluded from scoring, summary shares |
| `test_early_warning.py` | Lapse definition at the 25% boundary, each rule's boundary, the combined rule, precision / recall / lift on a confusion matrix counted by hand, a rule that flags nobody |
| `test_full_data.py` | SQL cross-checked against an independent pandas calculation; planted scenarios found (channel migration, drifting customers flagged, At risk / Hibernating explained by planted behaviour); `docs/report.md` matches a fresh run; analysis code never reads the answer key |
| `test_generator.py` | Same seed gives identical data, a different seed gives different data, files well formed |

To check that the tests can fail, three deliberate bugs were introduced one at a time, and each was caught:

* counting salary credits as customer activity (4 tests failed);
* moving the recency threshold from 30 to 45 days (2 failed);
* letting the first instant of the outcome window count in the recent window (1 failed).

## How to run

Python 3.13 (the version CI uses). The package versions are pinned so that the data and report reproduce exactly.

```bash
python -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
pip install -r requirements.txt
```

```bash
python generator/generate_data.py
```

```bash
python -m retailbank.report
```

```bash
python -m pytest
```

The generator writes `data/`. The report step rewrites `docs/report.md` and `docs/charts/`. CI runs the generator and the tests on every push.
