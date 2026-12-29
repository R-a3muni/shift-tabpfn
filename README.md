![SHIFT. Would you pay for more thinking? One machine. Two orders. Two different winners.](docs/cover.svg)

# When does TabPFN-4 Thinking pay for itself?

**Before you pay for Thinking, add a column.** We gave Standard one extra column that counts the hours. Its forecast error fell by 25.5% in Nord Pool, 6.6% in Belgium and 6.1% in PJM. It used the same 156,000 tokens and finished in 11 to 35 seconds, against 20 to 21 without the column. Thinking micro on the original table changed the error by −4.2%, +3.1% and −4.0% and took 191 to 194 seconds. In France nothing moved the error by 1%.

| Forecast error against Standard | France | Nord Pool | Belgium | PJM | Tokens | Fit + 13 forecasts |
|---|---:|---:|---:|---:|---:|---:|
| Thinking micro | −0.1% | −4.2% | +3.1% | −4.0% | 227,412–243,142 | 191–283 s |
| **Standard + hour counter** | +0.9% | **−25.5%** | −6.6% | −6.1% | **156,000** | **11–35 s** |
| Thinking micro + hour counter | +0.6% | **−25.5%** | **−7.5%** | −8.9% | 228,585–240,706 | 207–213 s |
| Thinking micro, told which column is time | −0.3% | −25.3% | −4.8% | **−13.1%** | 228,329–246,350 | 207–248 s |

![Change in forecast error against total request time in four electricity markets. The hour counter beats Thinking micro in Nord Pool, Belgium and PJM.](docs/time.svg)

**Why we ran this on the last day.** Our four-market study never told Thinking that the rows are ordered in time. `time_col` exists for exactly that and works only with Thinking. So we ran the three missing arms on the same rows and weeks, with [the rule fixed before the first call](experiments/CLOCK.md). Given the same column, Thinking stayed within 1.1% of Standard in France, Nord Pool and Belgium. In Belgium, marking the column as time made Thinking about 3% worse. **PJM is where Thinking did real work.** With the column it was 3.0% better than Standard with the column, and marking it as time added another 4.6%. Even there, the better forecast changed income in two of eight orders. In the other six every mode ran the machine at the same hours. One fit per cell. [All numbers, verdicts and limits](shift/README.md#the-time-arms)

[The Skipped Beat](https://github.com/tmacleod/tabpfn_advent_day8) found the same pattern for person IDs. This is the version for time.

## Does a better forecast change the decision?

**At €80 an hour, Thinking micro earned €83.17 more than Standard. At €100, it earned €136.12 less.** Same simulated machine in Poland, same real electricity prices, same forecasts. Only the value of an hour of production changed.

We chose Poland to show a reversal. Across all 64 transfer scenarios, **micro won 24 times and the median result was a €1.70 loss** against Standard. In 12 cases they ran the machine at exactly the same hours. Only the cost of the model changed.

## Watch the 99-second film

https://github.com/user-attachments/assets/276042be-1bbb-402d-93cb-0b68b8297ff6

[Download the extended cut in 1080p (122 s, 17 MB)](https://github.com/R-a3muni/shift-tabpfn/raw/refs/heads/main/docs/SHIFT.mp4) · [English subtitles](docs/SHIFT.en.srt) · [Deutsche Untertitel](docs/SHIFT.de.srt) · [Two-page brief](docs/SHIFT.pdf) · [Deutsch](docs/SHIFT-DE.pdf) · [Check the numbers](shift/README.md)

**The download is 23 seconds longer than the player above.** From 1:31 it shows the hour counter in Nord Pool and PJM. The subtitles follow the download. **At 0:56 the experiment changes.** First we adapted forecasts to eight markets (8 × 8 orders = 64). Then we fitted four modes directly in four markets (4 × 8 = 32). In France, three distinct Thinking errors round to 37.026. Each fit ran once. The five-market check below came later. [Film notes and sources](docs/README.md). The opening press and voice are AI-generated.

## Can skipping Thinking cost more?

**Yes. Check what it costs to decide.** We tried running Standard first each week. We asked for Thinking only in week one or when a price was close enough to change a decision, based on past differences between the models.

| One order at a time | Weekly micro forecasts skipped | Decisions that differed from always using micro |
|---|---:|---:|
| Four markets where we developed the rule | 278 of 416 | 0 of 69,888 |
| Five new markets, [plan fixed before download](experiments/TRANSFER.md) | 17 of 520 | 0 of 87,360 |

Both counts include eight possible orders per market on the same hours. In the five new markets the rule preserved all 961 occasions when micro would have changed Standard's decision. Yet we paid for both fits and almost every forecast. We lost **€74.24 per order against Standard** and **€1.59 against micro** at the assumed rates. These are historical simulations using new local prices and existing German–Luxembourg predictions.

**The surprise was on the meter.** In all 156 paired weekly comparisons in the four direct markets, Thinking used **508–523 fewer prediction tokens** than Standard and took longer. Its initial fit made the 13-week total more expensive. Even skipping 12 of 13 Thinking predictions would still spend at least 18,096 extra tokens per order if you bought Standard solely for this check.

Before building a switch, compare the cost of the Standard calls you would add with the Thinking calls you could avoid. If Standard already runs for another purpose, the arithmetic changes. [Inspect the bills, the counterexample and the code](experiments/WEEKS.md) · [All 40 new orders](shift/data/transfer.csv)

**Try it.** Download the repository with **Code → Download ZIP**, extract it and open [docs/Start.html](docs/Start.html) or [Start-DE.html](docs/Start-DE.html) in a browser. Switch from **€80** to **€100**. Select a bar to see what happened in that hour. The demo runs offline.

## What changed on July 20?

A simulated factory can run a 1 MW machine or leave it off. At 05:00 UTC, Standard forecast a power bill of **€79.19** for that hour. Thinking micro forecast **€84.64**. The actual bill was **€107.65**.

| Production earns | Standard | Thinking micro | What happened that hour |
|---|---|---|---|
| €80 | Run | Stop | Thinking avoided a €27.65 loss. |
| €100 | Run | Run | Both lost €7.65. |

Across 13 weeks, just **23 of 2,184 hours** differed for the €80 order. Those hours earned an extra €84.87 before €1.70 of additional model costs. For the €100 order a different set of 31 hours decided the result.

We picked this Polish example after scoring. Both forecasts came from the Germany–Luxembourg market and received the same adjustment using earlier Polish prices. The factory orders are simulated. The prices and TabPFN-4 measurements are historical. [All 64 orders in this transfer study](shift/data/contracts.csv) share the same 13 weeks.

## How far apart do the orders have to be?

**Sometimes just one cent.** In a separate French experiment, moving from €60 to €60.01 kept all decisions unchanged. Micro's lead slipped from €174.77 to €174.65. We then checked every cent from 0 to 150. The largest French jump came at €65.81. Micro switched on for one extra hour. Electricity that hour cost €874.01.

| Hourly production value | Standard, 13 weeks | Micro, 13 weeks | Micro minus Standard |
|---|---:|---:|---:|
| €65.80 | €16,868.53 | €17,034.59 | **+€166.06** |
| €65.81 | €16,889.74 | €16,247.48 | **−€642.26** |

Open [the one-cent test](docs/Value.html) locally to replay the switch. Select **Nord Pool · direct**. Micro reduced forecast error by 4.23%, yet paid for itself at only 3,889 of 15,001 tested values.

This follow-up extends the 96 scenarios in the film. The grid contains many versions of the same job. We selected the largest French jump after scoring.

**Check the jump yourself.** Save [FR.csv](https://raw.githubusercontent.com/jgitr/electricity_price_forecasting/302c9018ee2c0acf2a96afa9e183f0a288c7385e/examples/datasets/FR.csv) in a folder named `prices` at the repository root. Run the command below with Python 3.13. It joins the recorded forecasts to the published prices and checks all 15,001 values without a model call.

```sh
python -B shift/hourly.py prices --only FR
```

[Repeat this check for all twelve comparisons](shift/README.md#rebuild-from-hourly-prices) · [Inspect the model forecasts](shift/forecasts.csv)

## Could we pick the winner in advance?

**Our rule failed.** It used 12 weeks of past results to choose a mode for each summer order. It chose correctly 35 times out of 64. Always picking Standard got 40 right. After charging for the trial, the rule earned **€18.69 less per order** than Standard on average. The uncertainty range includes zero.

We checked two objections after scoring. Charging the full trial bill as the hurdle to buy micro changed **none** of the 64 choices. Using only earlier spring weeks to predict later ones changed 18 choices. This stricter check got 33 right and lost €29.66 per order against Standard. It also left fewer weeks to score. [See the timing and cost checks](shift/README.md#two-checks-on-the-trial).

The winning mode changed with the order in all eight markets. Even knowing the outcomes, a buyer limited to one mode per market could get at most **44 of 64** right. A buyer able to choose separately for every order could add at most **€44.78 per order** over the best fixed mode. That is a ceiling on this history, not a forecast.

## What if each market gets its own model?

We also tested Standard, micro, mini and medium on the same training rows and forecast weeks within each of four electricity markets. Each time below includes one fit and 13 weekly predictions. In France, micro reduced the error by only 0.1%. At €60 an hour, **14 different decisions earned €174.77 more** than Standard after costs.

| France | Error in €/MWh¹ | Fit | 13 forecasts | Tokens | Model cost² |
|---|---:|---:|---:|---:|---:|
| Standard | 37.062 | 3.44 s | 17.83 s | 156,000 | €1.62 |
| micro | 37.026 | 134.18 s | 148.44 s | 243,142 | €3.22 |
| mini | 37.026 | 133.87 s | 82.17 s | 240,580 | €3.01 |
| medium | 37.026 | 104.17 s | 87.01 s | 227,165 | €2.80 |

¹ Root mean squared error, lower is better. ² Scenario rates of €10 per million tokens and €10 per hour of waiting. These are illustrative costs. The PJM comparison uses dollars separately.

**The larger budget finished sooner here.** In France, medium took 91.44 seconds less than micro overall. Its reported fit worker used 96.83 of 3,600 available seconds. None of the 12 Thinking fits exhausted its allowance.

The median weekly prediction took **6.48 seconds for micro and 6.81 for medium**. How did medium finish sooner overall? Four slow micro requests took 90.10 seconds together. Those four weeks alone account for 62.45 seconds of medium's 61.43-second advantage in prediction time. The other nine weeks slightly favoured micro in total. Each fit ran once and each week had different inputs. Timing can change on a repeat run.

![Error, elapsed time, token use and cost of 16 TabPFN-4 fits across France, Nord Pool, Belgium and PJM](docs/tradeoff.svg)

A schedule based on past average prices for each hour beat all four modes after fees in **28 of 32 orders**. It earned more before fees in nine. In the other 19, it tied the best gross result and saved the model bill. In 18 cases all five chose identical hours. With the three [time arms](shift/README.md#the-time-arms) added, the schedule still beat all seven in 25.

Only the French €60 order gave a Thinking mode the edge over Standard, the schedule, running continuously and staying off. All three Thinking modes earned the same gross amount there. Medium had the lowest bill of the three and finished €175.19 ahead of Standard. [Inspect all 32 rows](shift/data/native.csv).

**The simple choices can also fail.** At €40 in France, the hourly schedule lost €38,161.97. Even the best model lost €2,299.50. Staying off earned zero. At €60 in Spain, adjusting the German–Luxembourg Standard forecast cut earnings from €21,927.75 to €2,766.90. Check the adjustment itself before paying to change models.

## Before spending money on a switch

1. Give Standard what you would tell Thinking. If your rows are ordered in time, add a counter as a plain column and run Standard again. It used no extra tokens here. Compare Thinking with `time_col` against that, and not against the bare table.
2. Replay your last jobs using a simple schedule and Standard. If the schedule wins, keep it as a benchmark.
3. If you already have paired historical forecasts, mark the hours where Thinking changes the action. Add up what those changes earned or lost. Include model fees and waiting time. Without pairs, price a small trial first. Collecting both sets of forecasts can cost more than the switch saves.
4. Check how much perfect advice could have earned. If the cost of choosing already exceeds that amount, even a perfect rule would have lost money on those jobs. Test any promising rule on later orders before relying on it.

Run the calculator and the arithmetic checks from the repository root with Python 3.13. No installation, account or network is required.

```sh
python -B shift/before_budget.py --group zone
python -B shift/verify.py
python -B shift/test_verify.py
python -B shift/test_value.py
python -B shift/skip.py
python -B shift/test_skip.py
python -B experiments/test_paired.py
python -B shift/test_time_arms.py
```

Look for `verified_rows` of `[64, 32]`. The field `transfer.passed` is deliberately reported as `false` when the purchasing rule fails its economic test.

[Use hourly forecasts](shift/README.md#the-one-cent-test) · [Use past job totals](shift/README.md#try-your-own-purchasing-history) · [Methods and sources](shift/README.md#sources-and-scope-of-reproduction) · [Repeat the four-market experiment](experiments/README.md) · [Film and subtitles](docs/README.md)

The quick check starts with weekly measurements. The full hourly check needs nine external price files and the 51,744 saved predictions included here. With the four benchmark files in `prices`, `python -B shift/time_arms.py prices` rescores the 26,208 forecasts of the time arms. Neither check authenticates the original API calls. The separate SDK example requires authorized access and can incur charges. The historical tests assume an interruptible machine, no start-up costs and no minimum output.

Hourly prices shown here and in the film are selected from [Bundesnetzagentur | SMARD.de](https://www.smard.de/home/datennutzung), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). SHIFT converted timestamps to UTC and calculated the factory bills. [Price sources and reuse](SOURCES.md).

## License

SHIFT is an independent project for [Advent of TabPFN-4, Door 8](https://platform.priorlabs.ai/advent/day/8). The project code is available under [Apache 2.0](LICENSE), including commercial use. Source data and access to the TabPFN service have separate terms. For integration or a review of your own operating costs, contact [the maintainer](https://github.com/R-a3muni).
