# What would a perfect buyer pay for Thinking?

In this replay a factory could pay **at most €44.78 per contract** for
perfect advice on whether to buy Standard or Thinking micro. A buyer
who had to choose one mode per market could gain at most **€12.56**.
Both figures assume knowledge of the outcomes. Our actual pilot **lost
€18.69** against always using locally corrected Standard.

## Reproduce the result

Run from the repository root with Python 3.13 and its standard library.
The checks are offline and need no keys.

```sh
python -B shift/verify.py
python -B shift/test_verify.py
python -B shift/before_budget.py --group zone
python -B shift/before_budget.py --selection-cost 45
```

Look for `verified_rows` equal to `[64, 32]`. A successful run returns
exit code zero. **`transfer.passed = false` means the pilot failed its
economic test.** The verifier checks the three input hashes after LF
normalization. It reconstructs every CSV field from [weekly inputs](data/weeks.json)
with an absolute tolerance of 0.000001 for numbers. The tests independently
enumerate all 256 ways to assign one mode per market.

| File | What to check |
|---|---|
| [contracts.csv](data/contracts.csv) | Eight production values in each of eight markets. Compare Poland at 80 and 100. Only the value changes. |
| [native.csv](data/native.csv) | Four markets with their own fits and four budgets. France at 60 is the only case where a Thinking mode beats Standard, a clock schedule, always on and always off. |
| [weeks.json](data/weeks.json) | Meter readings per fit and forecast, spring fold gains, weekly sums of squared errors and gross earnings, action counts and decomposition totals. |
| [verify.py](verify.py) | Timing, tokens, error, charges, decisions, rotations, week and region deletions, resampling, and checksums. |
| [aggregate.py](aggregate.py) | Calculation from the original hourly evidence to weekly inputs. The supplied offline audit starts after this reduction. |

### Try your own purchasing history

Create a UTF-8 CSV with columns `standard_net,thinking_net`. Each row must
compare the same job, inputs, outcome window and currency after each mode's
own fees. Higher is better. Add a `zone` column if all jobs in a group must
receive the same mode. Each alternative has equal weight and its own bill.

```sh
python -B shift/before_budget.py shift/data/contracts.csv --group zone --selection-cost 45
```

Let `d = thinking_net − standard_net`. The largest possible gain over the
better fixed mode is `mean(max(0, d)) − max(0, mean(d))`. The first term
credits a perfect buyer with every positive difference. The second removes
the gain available by choosing one mode for everyone. Subtract any *additional*
flat selection cost once per job. At €45 even perfect advice loses €0.22
per contract here. The grouped summary excludes that flat cost. It sums
positive **group totals** before dividing by the total number of jobs.
The output shows the gain over Standard and over the better fixed mode
separately. It also counts how many decisions a majority vote could get right.
The two best assignments can differ. These ceilings describe recorded
alternatives and cannot forecast a future contract.

## The one-cent test

Take a CSV with the header `standard,thinking,actual` and one paired price
forecast and its observed price per row. Use consistent units and a
flexible 1 MW load. The example below charges Thinking an extra 1.60
across the entire period. Replace that assumption with your own bill.

```sh
python -B shift/value.py hourly.csv --values 60 65.80 65.81 80 100 --extra-cost 1.60
python -B shift/test_value.py
```

For each price of production `v`, [value.py](value.py) reports how many
actions changed and what they earned before and after the fee. It moves
through sorted forecasts once. After sorting, checking additional ordered
values costs one pass through the values and the distinct forecasts.

For one hour let `s` and `t` be the two forecasts and `y` the real price.
The gross gain of micro over Standard is

    D(v) = (1[t < v] − 1[s < v]) × (v − y)

It vanishes outside the interval between the forecasts. Inside, it is a
straight line. It includes the higher endpoint and excludes the lower.
Integrating that line with its sign gives

    integral D(v) dv over all real v
      = integral from t to s of (v − y) dv
      = ((s − y)² − (t − y)²) / 2

Sum across hours. **Squared error tells you the total signed area.
Your order uses a single point on the curve.** Subtract the extra bill at
that point. The identity concerns gross gains on the entire real line.
It does not describe the area of a truncated chart after fees.
This is a decision-specific application of established scoring theory.
See [Ehm, Gneiting, Jordan and Krüger (2016)](https://doi.org/10.1111/rssb.12154)
on elementary scores and Murphy diagrams.

The [interactive comparison](../docs/Value.html) holds each historical pair
fixed and reprices it at all 15,001 cent values between 0 and 150. It stores
151 whole-unit outcomes per series and the boundaries where the winner
changes at cent resolution. The 12 series comprise four direct fits and
eight local adjustments of two reference pairs. This exploratory sweep
is separate from the 96 original scenarios. The checks reconcile the
eight original points per series against the weekly data. The
[hourly check](#rebuild-from-hourly-prices) also verifies the winner
at every cent. The switch counts are not independent replications.

In the French series, 7 November 2016 at 18:00 in the benchmark had
forecasts of 66.012579 and 65.807219 against an actual 874.01 €/MWh.
At 65.81, micro alone loses €808.20 that hour. Remove that hour, keep
the full fees, and its 13-week lead at 65.81 becomes +€165.94. At €60
neither mode runs then. All twelve favourable changes at €60 occurred
in October, so the positive result has limited evidence across time.

## Read the experiment

One optional 1 MW load runs for an hour when the forecast is strictly
below the production value. It earns that value minus the actual price.
Stopping earns zero. Negative prices count. The eight values are 0, 20,
40, 60, 80, 100, 120 and 150 per MWh. Each mode pays ten local currency
units per million tokens and ten per elapsed request hour. These are
scenario rates. The model omits taxes, start costs, capacity limits,
local arithmetic and the price of historical data.

**Transfer, 64 contracts.** We reused archived TabPFN-4 reference forecasts.
DE-LU served FR, ES, IT_NORD and PL. DK2 served EE, FI, LT and LV. For
each hour of day, regress the local price on the actual reference price
in the 12 completed spring weeks. Use the local mean if reference prices
are constant. Apply the same adjustment to both forecasts. Hold out each
four-week spring block in turn and fit on the other two. Buy micro only
if it wins at least two blocks and the sum of its gross gains exceeds
the incremental pilot bill. Refit the adjustment on all spring weeks.

Each fixed service pays for one fit and 13 weekly forecasts. The pilot
pays for both fits, both sets of 12 spring forecasts and 13 later forecasts
from the selected fit. The pilot picked the better mode 35 times, compared
with 40 for always buying corrected Standard. It bought micro 19 times,
found seven wins and missed 17. The success test requires both modes to
be used, positive gains over all seven controls, positive gains after
dropping any one market or week, and positive lower resampling bounds
against both corrected modes. We sampled aligned circular three-week
blocks 10,000 times with seed 81229. The range against corrected Standard
was −€65.00 to +€21.61. The same weeks and forecasts recur across contracts.
Treat this as a sensitivity check. All seven within-market rotations of
the original purchases did better. The rotations were added after scoring.

An hourly buyer restricted to the two raw actions can earn at most the
larger of those actions' realized payoffs each hour. Local correction
changes the actions themselves. Paid corrected Standard beat that **raw**
ceiling by €2,719.99 on average. When both modes receive the correction,
the free hourly ceiling exceeds corrected Standard by €223.65.

**Direct fits, 32 cases.** Each market used its own 52 training weeks
and 13 test weeks. Each mode forecasts the same 2,184 hours. RMSE is
the square root of the total squared error divided by 2,184 inside the
root. The report lists fit and prediction charges by market, and worker
fit time as a fraction of 300, 900 or 3,600 seconds. The wall clock
determines charges. Standard won 26 cases, micro one, mini one and medium
four. A schedule based on mean training price per hour beat all four
after fees in 28 cases. The operating rule was tested retrospectively on
previously studied markets. Always on and always off were added later.
PJM uses USD. The other three use EUR. Money is never pooled across them.

## Two checks on the trial

The original rule asked whether the gain on the spring folds covered the
difference between the two spring bills (€1.72 or €1.73). This is a
selection threshold. The accounting always deducted **both** bills
(€4.72 or €4.74), plus the summer calls from the selected fit. Changing
the selection threshold to the sum of both bills left all 64 choices intact.

When checking a spring block the original rule used both remaining blocks,
including later spring weeks for the first two checks. All those weeks had
ended before the summer decision. This was not a simulation of repeated
purchases during spring.

In a second check, we used weeks 1–3 to adjust forecasts for weeks 4–6,
weeks 1–6 for weeks 7–9 and weeks 1–9 for weeks 10–12. Fees and the voting
rule stayed fixed. The rule changed 18 choices, bought micro 13 times,
got 33 of 64 right and lost €29.66 per order against adjusted Standard.
This tests nine weeks instead of twelve and changes the amount of calibration
data. Neither check was planned before scoring. The hourly replay runs both.

## The time arms

The four direct fits never marked a column as time. On the last day we ran
the three missing arms on the same 8,736 training rows and 13 forecast weeks.
All get one extra column that counts the hours since the first training
hour. [The plan](../experiments/CLOCK.md) fixed the arms, the market order,
a 1% margin and the verdicts before the first call. Its
[hash and time](data/clock-plan.txt) are local records.

| RMSE over 2,184 hours | France | Nord Pool | Belgium | PJM |
|---|---:|---:|---:|---:|
| Standard | 37.062 | 11.546 | 7.796 | 6.770 |
| Thinking micro | 37.026 | 11.058 | 8.041 | 6.502 |
| Standard + hour counter | 37.404 | 8.603 | 7.285 | 6.356 |
| Thinking micro + hour counter | 37.290 | **8.598** | **7.208** | 6.168 |
| Thinking micro with `time_col` | **36.967** | 8.629 | 7.420 | **5.885** |
| Verdict by the plan | NO CHANGE | THE COLUMN EXPLAINS IT | THE COLUMN EXPLAINS IT | CAN'T TELL |

| One fit and 13 forecasts | France | Nord Pool | Belgium | PJM |
|---|---:|---:|---:|---:|
| Standard + hour counter, tokens | 156,000 | 156,000 | 156,000 | 156,000 |
| Standard + hour counter, seconds | 34.9 | 12.0 | 10.7 | 23.4 |
| Thinking + hour counter, tokens | 240,145 | 228,618 | 228,585 | 240,706 |
| Thinking + hour counter, seconds | 211.4 | 212.6 | 213.1 | 206.7 |
| Thinking with `time_col`, tokens | 246,350 | 243,425 | 228,329 | 240,912 |
| Thinking with `time_col`, seconds | 248.1 | 236.4 | 210.5 | 206.6 |

Daily and monthly token counters agreed for all 168 calls. The counter used
no extra tokens. Standard without it took 21.3, 19.5, 19.6 and 20.0 seconds,
so the column was faster in two markets and slower in two. One run each.

**PJM is the one market where Thinking and its time instruction did real
work.** The plain counter cut Standard's error by 6.1%. Thinking with the
same counter reached 8.9%. Marking the counter as `time_col` reached 13.1%.
The plan still says CAN'T TELL. It also asked for more income than
Standard in five of eight orders and got two: +$445.38 at $20 and +$435.96
at $40. In the other six orders every arm ran the machine at the same hours
and Thinking only added $1.37 to the bill.

**Elsewhere the column did the work.** Given the same counter, Thinking was
0.3% below Standard in France, 0.1% in Nord Pool and 1.1% in Belgium. In
Belgium the instruction hurt: `time_col` was about 3% above Thinking with the
plain counter. In France every arm stayed within 1% of bare Standard.

| Income after fees against Standard, summed over eight orders | France | Nord Pool | Belgium | PJM |
|---|---:|---:|---:|---:|
| Thinking micro | +207.32 | +758.20 | −253.36 | +249.44 |
| Standard + hour counter | −603.97 | +5,645.08 | +559.33 | +670.19 |
| Thinking micro + hour counter | −410.20 | +5,512.33 | +632.81 | +749.72 |
| Thinking micro with `time_col` | +232.18 | +5,596.19 | +505.27 | +873.13 |

**The column has a bad order too.** At €60 in France it earned
€1,549.31 less than Standard with an error only 0.9% higher. At €40 in Nord
Pool it turned a loss of €5,367.12 into a gain of €135.18. After fees the
plain counter under Standard earned more than Thinking micro in 31 of 32
orders. In 19 of the 32 both ran the machine at exactly the same hours and
only the bills differed. Against Standard with the counter, Thinking earned
more in five orders with the plain counter and in six with `time_col`. The
hourly schedule still beat all seven model variants in 25 of 32 orders.

**What the markets looked like.** Against the training year, the mean price
of the test quarter was 85% higher in France, 18% higher in Nord Pool, 13%
higher in Belgium and 17% lower in PJM. The counter helped in the three
markets with the smaller shifts. France had single hours up to €874.01 and
nothing helped there. Four markets cannot establish a rule.

**The third arm ran later.** Thinking with the counter as an ordinary column
ran about half an hour after the other two, the same evening. Their results
were known by then. The plan and its margin were not changed.

**Limits.** One fit per arm. The test weeks had been studied before, so this
is a missing control on known data. The counter runs past its training range
in every forecast week. It can extend a trend that does not continue.

```sh
python -B shift/time_arms.py prices
python -B shift/test_time_arms.py
```

The first command needs FR.csv, NP.csv, BE.csv and PJM.csv in `prices`, as
below. It joins the [26,208 forecasts](data/time_forecasts.csv) and the
[168 metered calls](data/time_meter.csv) to the published prices, recomputes
every figure above and compares it with [time.csv](data/time.csv). It also
confirms that the recorded Standard and micro income equals gross income
minus the recorded bills.

## Rebuild from hourly prices

The [forecast file](forecasts.csv) contains 34,944 predictions for four
direct markets and 16,800 predictions for the two reference markets.
Reference runs used only Standard and micro, so their mini and medium
columns are empty. The [reference prices](reference.csv) let you rebuild
the training inputs and refit the local adjustment. No account, external
package or model call is needed.

Save these files locally in a folder named `prices` in the repository root.
Use **Raw** to save CSVs from GitHub. Keep their original names.

* **One French example** needs only [FR.csv](https://raw.githubusercontent.com/jgitr/electricity_price_forecasting/302c9018ee2c0acf2a96afa9e183f0a288c7385e/examples/datasets/FR.csv).
* **All four direct markets** also need [NP.csv, BE.csv and PJM.csv](https://github.com/jgitr/electricity_price_forecasting/tree/302c9018ee2c0acf2a96afa9e183f0a288c7385e/examples/datasets).
* **The transfer study** needs [q3_forecast_2025_hourly.csv](https://github.com/karimow0/European-Electricity-Prices-Renewables/blob/978b9f39791b3d2d817f155a61db7dee6383cddb/data/results/q3_forecast_2025_hourly.csv)
  and the four [elering_prices_*_hourly.csv files](https://github.com/Bjarne2407/ut-ml-project-ee-electricity-prices/tree/9715b178ba0df82d55204b47c64281061280cc70/data/processed)
  for ee, fi, lt and lv. Only observed prices are read from these files.

From the repository root, choose the command matching your input files.

```sh
python -B shift/hourly.py prices --only FR
python -B shift/hourly.py prices --only transfer
python -B shift/hourly.py prices
```

The last command needs all nine files. It checks the source fingerprints,
joins the hours, rebuilds the clock schedule and the three spring folds,
and matches the weekly errors and earnings for all 96 scenarios. Weekly
statistics must match exactly, including floating-point values. The
separate tolerance of 0.000001 applies to the rounded CSV reports. The script
recalculates the winner at 180,012 points and checks every change of winner
against the interactive chart. Run `python -B shift/verify.py` for the
downstream calculation including the cost of the pilot.

## Sources and scope of reproduction

The included inputs let a reader audit all calculations downstream of
weekly totals. The original measurements covered 100 reference batches
and 208 direct batches. The archive reduction also checked paired feature
hashes, fit identity and meter changes. The archive includes hourly model
outputs, individual price examples and the two licensed reference series.
It excludes full target and direct market price tables and private service receipts.
The hashes detect local file changes. They cannot date or authenticate
the original calls. Durations and token counts are recorded inputs.

* **Direct markets.** EPEX-FR via the ENTSO-E Transparency Platform,
  Belgium via ENTSO-E and Elia, Nord Pool and PJM ComEd. See
  [Lago et al., sections 3.2–3.5](https://arxiv.org/pdf/2008.08004#page=7).
  The public [EPF benchmark](https://zenodo.org/records/4624805)
  has a [pinned CSV mirror](https://github.com/jgitr/electricity_price_forecasting/tree/302c9018ee2c0acf2a96afa9e183f0a288c7385e/examples/datasets).
  Take 70 consecutive benchmark weeks starting at midnight on 2015-08-24
  for FR, 2017-08-21 for NP, 2013-08-26 for BE and 2014-08-25 for PJM.
  Weeks 1–4 provide history, 5–56 train the model, week 57 separates the
  samples, and 58–70 test it. [The optional experiment](../experiments/README.md)
  runs a fresh comparison on these markets. Its measurements can vary.
  It does not regenerate the frozen receipts or the separate transfer study.
* **Reference markets.** Historical prices came from Energy-Charts,
  [DE-LU](https://api.energy-charts.info/price?bzn=DE-LU&start=2023-12-01&end=2025-09-29)
  and [DK2](https://api.energy-charts.info/price?bzn=DK2&start=2023-12-01&end=2025-09-29).
  The 32,064 hourly observations in `reference.csv` are from
  Bundesnetzagentur | SMARD.de via Energy-Charts under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  SHIFT selected December 1, 2023 through September 28, 2025, converted
  timestamps to UTC and reshaped both series into one table. The spring
  adjustment uses March 31 through June 22, 2025. The [input checks](../experiments/README.md)
  rebuild both original reference feature tables and all forecast weeks.
* **Target markets.** ENTSO-E Transparency Platform for France, Spain,
  Northern Italy and Poland, Elering for Estonia, Finland, Lithuania
  and Latvia. Take only `zone,hour_utc,price` from the
  [European series](https://github.com/karimow0/European-Electricity-Prices-Renewables/blob/978b9f39791b3d2d817f155a61db7dee6383cddb/data/results/q3_forecast_2025_hourly.csv)
  and `time_utc,price` from the four `elering_prices_*_hourly.csv` files
  for EE, FI, LT, LV in the [Baltic archive](https://github.com/Bjarne2407/ut-ml-project-ee-electricity-prices/tree/9715b178ba0df82d55204b47c64281061280cc70/data/processed).
  Use every UTC hour from 31 March through 22 June 2025 and 30 June
  through 28 September 2025. Reject missing or duplicate hours. These
  settlements were new in the second study. The reference forecasts
  and dates had already been studied. The source repositories retain
  their own terms. Check reuse rights before redistributing any data.

For archive holders only, the reducer accepts four positional paths.

```sh
python -B shift/aggregate.py input/panels input/receipts input/four rebuilt.json
```

The first directory contains `spring8.csv` and `summer8.csv` with columns
`utc,FR,ES,IT_NORD,PL,EE,FI,LT,LV`, UTC labels like `2025-03-31T00Z`,
shortest decimal prices, integral values without decimals and LF endings.
The second contains weekly reference JSON records and their `season/`
subdirectory. The third contains normalized `data/{market}.csv` tables
with `stamp,price` and weekly JSON records in `results/` for FR and NP
or `transfer/` for BE and PJM. See `batches()` for required fields.
The output must be a new file. Compare its SHA-256 with the `weeks.json`
entry in [verify.py](verify.py). The regular audit needs only this repository.
