# What does it cost to skip Thinking?

You need two prices before you write a routing rule. How much will you spend deciding whether to call Thinking? How much of its bill can you actually avoid?

For a rule that keeps the same actions, the largest possible saving over always using Thinking is the sum of avoidable Thinking fees minus the extra cost of Standard. Both options need the Thinking fit and first prediction here. Neither belongs in the avoidable sum. If the result is zero or negative, skipping alone cannot pay. A change in the decisions themselves can still help or hurt.

Run this example from the repository root with Python 3.13. Use quotes or historical charges in the same unit.

```python
from shift.skip import max_saving, should_buy, update_radius

print(round(max_saving(1.60, [0.10] * 12), 2))  # -0.40, even in the best case
radius = update_radius(None, [78, 92], [81, 90])
print(should_buy([76, 96], 80, radius))         # False
print(should_buy([79, 96], 80, radius))         # True
```

In week one, buy both. The largest difference was 3. Next week, a Standard forecast of 76 is 4 away from the order value of 80, while 79 is only 1 away. Buy Thinking if at least one forecast is within 3. Update the largest difference only when both forecasts were bought. This estimates whether an action could change. It cannot tell which action earns more.

## Four direct markets

Run `python -B shift/skip.py` offline. In each of the three comparisons with Standard, the rule skipped 278 of 416 Thinking predictions without changing a single action. It still required 416 Standard predictions, 138 Thinking predictions and 64 fits. That is 618 calls against 448 for a single model. It beat both single models on zero of 32 orders for each budget. When eight orders shared a weekly prediction, one or more always asked for Thinking. All 52 calls were needed.

The `meter` fields compare 4 markets × 13 weeks × 3 Thinking settings. The 52 Standard batches are reused. The token comparison does not require a euro tariff. At the illustrative time and token rates even the maximum possible saving with unchanged actions was nonpositive in 10 of 12 market and budget combinations.

**A counterexample outside electricity.** In [The Skipped Beat's hospital experiment, rows 34–35](https://github.com/tmacleod/tabpfn_advent_day8/blob/6f7f1d5c9d467918e27d69cadca5804808eeeee2/results/runs.jsonl#L34-L35), both models used the patient identifier. Subtracting fit tokens from measured total tokens gives 30,784 for Standard and 61,567 for Thinking. Prediction took 9.3 versus 8.5 seconds. Including the fit, it took 22.4 versus 109.4 seconds. This single published pair reverses both weekly patterns. Check the two stages separately on your workload.

**A missed decision.** With the four [benchmark price files](../shift/README.md#rebuild-from-hourly-prices), run `python -B shift/skip.py prices`. At $48.80 in PJM in week four, the nearest price was 2.834 away, beyond the previous maximum difference of 2.826. Skipping micro missed a change worth $0.39 before charges. Across four markets and 15,001 values each, 256 of 60,004 histories missed a change. The rule beat both models in 44 histories. All 44 lost money compared with leaving the machine off. These prices are a sensitivity analysis on the same observations.

## Five additional markets

The [plan](TRANSFER.md) was committed before acquiring the five new price series. The German–Luxembourg forecasts, dates and earlier analyses were already known. The five countries share market conditions. No new TabPFN fit is claimed.

Run `python -B shift/transfer.py prices --download` at the repository root. This fetches 135 weekly JSON files from [Bundesnetzagentur | SMARD.de](https://www.smard.de/home/datennutzung), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), and compares all 40 rows with the [ledger](../shift/data/transfer.csv). Repeat offline without `--download`. The inputs are selected in UTC. The final column fingerprints each ordered sequence of 4,200 timestamps and euro prices. T means a purchased micro week, S a skipped week. A shared forecast is counted once per market and week.

| Full-cost comparison | Mean advantage of the weekly rule | Worst mean after omitting one market |
|---|---:|---:|
| Standard | −€74.24 | −€81.35 |
| micro | −€1.59 | −€1.62 |
| Buy micro in week one and when Standard would both run and stop | +€5.64 | +€3.66 |
| Spring average for each hour | +€2,829.33 | +€2,649.04 |
| Always run | +€74,777.50 | +€72,006.00 |
| Always stop | +€36,775.70 | +€35,905.09 |

Both planned tests failed. We needed to skip at least 260 of 520 calls without changing an action. We skipped 17. The simple mixed-week comparison skipped 49 and missed six changes. If one forecast serves all eight orders in each market, the rule skips zero of 65. If Standard is required anyway, the rule gains €0.06 per order over always adding micro but still loses €74.24 against using Standard alone. Costs assume unchanged request timings and fit availability. The activity of the factory is simulated.
