# Did we ever tell Thinking what time it is?

## Plan fixed before the first call

Written on 29 December 2026 before any of these runs. The file hash is recorded locally in `shift/data/clock-plan.txt`. There is no independent timestamp.

**The objection.** The four direct fits gave every mode the same 15 columns. None was marked as time. The [Thinking guide](https://docs.priorlabs.ai/capabilities/thinking-mode) says `time_col` works only with Thinking and makes the fit validate on contiguous blocks of time. So SHIFT compared Standard with a Thinking mode that was never told the rows are ordered. That is two missing arms.

**Arms.** Same 8,736 training rows, same 13 forecast weeks and same 15 features as the [four-market study](README.md). One extra column, `clock`, counts hours since the first training hour. It is known in advance for every forecast hour.

| Arm | Mode | `clock` |
|---|---|---|
| S+clock | Standard | ordinary column |
| T+time | Thinking micro, RMSE | `time_col="clock"` |
| T+clock | Thinking micro, RMSE | ordinary column |

S+clock and T+time run first in every market. T+clock separates the column from the instruction. It runs only if quota and time remain, in the same market order. The recorded Standard and micro forecasts without `clock` are the reference.

**Order.** FR, NP, BE, PJM. One fit and 13 weekly predictions per arm, as before. We report every market that finishes and name every one that does not. No retry to get a better result.

**Measures.** Root mean squared error pooled over 2,184 hours. Net income for the eight order values with the unchanged run rule and the unchanged scenario fees of 10 per million tokens and 10 per hour.

**Verdict per market**, with a margin of 1% of RMSE named now:

- **TIME PAYS.** T+time is at least 1% below Standard, micro and S+clock, and its net income beats Standard in at least five of eight orders.
- **THE COLUMN EXPLAINS IT.** S+clock is at least 1% below Standard and T+time is not 1% below S+clock.
- **NO CHANGE.** T+time is within 1% of micro.
- **HURTS.** T+time is at least 1% above micro.
- **CAN'T TELL.** Anything else.

**Our guess.** No change or a small gain. The features already carry hour, weekday and season, and the lags are two to four weeks old.

**Limits.** Each fit runs once. The test weeks were studied before, so this is a missing control on known data and not a new forecast test. Timings can change on a repeat run.
