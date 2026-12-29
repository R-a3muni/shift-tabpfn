# Can we skip a week of Thinking?

## Plan fixed before downloading these five settlement series

The weekly screen in [skip.py](../shift/skip.py) was developed on the
four direct markets. Test it once, without tuning, in Austria (4170),
Switzerland (259), Czechia (261), Hungary (262) and Slovenia (260).
These are SMARD series IDs. They are new targets for this test. The
German–Luxembourg reference forecasts and these calendar weeks have been
studied before. Prices in neighbouring countries can coincide. This is a
test of transfer, not independent fits or a forward trial in calendar time.

Use hourly prices in EUR/MWh from [Bundesnetzagentur | SMARD.de](https://www.smard.de/home/datennutzung)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Use the same
12 spring weeks (31 March 2025 00:00 UTC onwards), seven-day gap, 13 summer
weeks (30 June 2025 00:00 UTC onwards), 24 spring regressions and unaltered
paired DE-LU forecasts as in the [transfer study](../shift/README.md#read-the-experiment).
Require all 4,200 hours per target. Report any incomplete series and do
not replace it. No thresholds selected from the summer prices.

Consider each value of 0, 20, 40, 60, 80, 100, 120 and 150 euros per
hour separately in each market. The load, fees and strict run condition
are unchanged. Buy Standard each week. Buy micro in week one. For each
later week buy micro only if some adjusted Standard forecast lies within
the largest absolute difference between the two adjusted forecasts in
any hour of any earlier week in which micro was bought. Use micro whenever
bought. Never update this limit on a skipped week. No actual summer
price can enter this purchase decision.

**Primary check.** Can we omit at least half the micro predictions
without changing even one hourly action relative to buying micro every
week? Report the numerator and denominator for calls and every missed
action. One missed action or an incomplete market fails this test.
Compare with buying micro in week one and subsequently only when
Standard would both run and stop in the same week.

**Economic check.** Count an independent fit per used mode per order,
all Standard requests and all purchased micro requests at the recorded
times and tokens. Use €10 per hour and €10 per million tokens. A win
requires higher mean net income than *each* of adjusted Standard, adjusted
micro, the mixed-week comparison, the spring mean by hour, always running
and always off. Require the same after removing any single market. All 40
orders have equal weight. Report the full ledger even on failure. As a
separate scenario, suppose Standard is already required for another
purpose under every option. No shared calls in the main calculation.
Also count requests when all eight values share one forecast per market.

This plan does not assume that fewer micro predictions imply less total
work. The first micro fit and request cannot be skipped. The fees do not
include local computation or the cost of data. Replays assume the fitted
model remains available and timings do not change between schedules.
