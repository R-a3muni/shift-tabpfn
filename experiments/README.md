# Repeat the four-market comparison

Each market uses the same training rows and the same 13 forecast weeks across Standard, micro, mini and medium. You can verify every input locally before paying for a fit.

## Check the data offline

Use the [pinned benchmark files](https://github.com/jgitr/electricity_price_forecasting/tree/302c9018ee2c0acf2a96afa9e183f0a288c7385e/examples/datasets) under their applicable terms. See also the [original electricity price benchmark](https://zenodo.org/records/4624805). The CSV needs a header, a timestamp in column one and a price in column two. To replay the recorded forecasts against these files, follow the [hourly check](../shift/README.md#rebuild-from-hourly-prices).

| File | First input day | Forecast days, inclusive | Unit | Fit order |
|---|---|---|---|---|
| FR.csv | 2015-08-24 | 2016-09-26 to 2016-12-25 | EUR/MWh | Standard, micro, mini, medium |
| NP.csv | 2017-08-21 | 2018-09-24 to 2018-12-23 | EUR/MWh | medium, mini, micro, Standard |
| BE.csv | 2013-08-26 | 2014-09-29 to 2014-12-28 | EUR/MWh | medium, Standard, micro, mini |
| PJM.csv | 2014-08-25 | 2015-09-28 to 2015-12-27 | USD/MWh | medium, Standard, micro, mini |

From this directory, use Python 3.13 with only its standard library.

```sh
python -B test_paired.py -v
python -B paired.py FR FR.csv
python -B paired.py NP NP.csv
python -B paired.py BE BE.csv
python -B paired.py PJM PJM.csv
```

The checker verifies SHA-256 fingerprints of the 11,760 selected prices, the training table with targets and all 13 feature tables per market. Each day has 24 benchmark positions. Keep the original hour labels without timezone conversion.

Four weeks supply lagged inputs, 52 weeks train the model (8,736 rows), one week separates training and evaluation. Every Monday-to-Sunday forecast uses prices available strictly before the preceding Saturday at 00:00. Later weeks can use prices realized since the fit. The model stays fixed.

## Check the two reference markets

These two commands use the included [reference observations](../shift/reference.csv).
They run offline and check the training and prediction inputs against
fingerprints from the paired Standard and micro runs.

```sh
python -B paired.py DE-LU ../shift/reference.csv
python -B paired.py DK2 ../shift/reference.csv
```

Training starts January 1, 2024 and ends March 28, 2025 at 23:00 UTC
(10,872 hourly rows). Each fit is reused for twelve spring weeks from
March 31 and thirteen summer weeks from June 30. June 23–29 sits between
the scoring windows. The same lag and Saturday cutoff rules apply.
The transfer study uses these predictions and local price histories.
No new fit on the eight local markets was made.

## Collect a new run with an authorized client

This optional step uploads features and training labels and may incur charges. Use an existing approved environment with pandas and [the Prior Labs client](https://github.com/PriorLabs/tabpfn-client/blob/b6dc3c0b4f89bf535feb14afbe96deb20d1ae437/src/tabpfn_client/estimator.py) configured for [TabPFN-4 Thinking](https://docs.priorlabs.ai/capabilities/thinking-mode). Check permissions and quota for four fits and 52 predictions per market. Save this example as a separate script next to `paired.py` and review it before running.

```python
import json
import pandas as pd
from tabpfn_client import TabPFNRegressor, get_access_token
from tabpfn_client.client import ServiceClient
from paired import counters, run

def read_usage():
    return counters(ServiceClient.get_api_usage(get_access_token()))

market = "FR"
source = "../shift/reference.csv" if market in ("DE-LU", "DK2") else f"{market}.csv"
with open(f"{market}-new.jsonl", "x", encoding="utf-8") as out:
    for event in run(market, source, TabPFNRegressor, pd.DataFrame, pd.Series, meter=read_usage):
        out.write(json.dumps(event, allow_nan=False) + "\n")
        out.flush()
```

Change `market` for each file. Record client version and run date. The example uses the SDK against the same input tables as the historical study. Serialization, model revisions, server load and predictions can change. The offline tests exercise a stand-in estimator. They cannot verify current provider behavior.

## Run the two time arms

[clock.py](clock.py) repeats each market with one extra column that counts the hours. Standard receives it as an ordinary column. Thinking micro receives it as `time_col`. With `--third`, Thinking micro also receives it as an ordinary column. Read [the plan](CLOCK.md) first. One market spends about 400,000 tokens and five minutes, or about 640,000 and nine with the third arm. The runner stops before an arm that the daily limit cannot cover and skips finished arms on restart.

```sh
python -B clock.py KEYFILE PRICES_DIR run.jsonl --third
python -B ../shift/time_arms.py --collect run.jsonl
python -B ../shift/time_arms.py PRICES_DIR --write --chart ../docs/time.svg
```

`KEYFILE` is a text file holding your token. The last two commands replace the recorded forecasts, meter and chart, so work in a copy. [Results and limits](../shift/README.md#the-time-arms).

## Read the results

Each mode starts with a fit (week 0), followed by 13 direct or 25 reference predictions. Each reference market uses two fits and 50 predictions. Each prediction contains 168 triples of hour, actual price and forecast, plus weekly MAE and RMSE. Pool squared hourly errors before taking the square root for a full-period RMSE. Elapsed seconds cover each SDK call, excluding table construction and metering. Server fit seconds appear when available.

Use an isolated account. The example uses the pinned client's [usage response](https://github.com/PriorLabs/tabpfn-client/blob/b6dc3c0b4f89bf535feb14afbe96deb20d1ae437/src/tabpfn_client/client.py#L2971-L2984). Its internal interface may change. The [public convenience function](https://github.com/PriorLabs/tabpfn-client/blob/b6dc3c0b4f89bf535feb14afbe96deb20d1ae437/src/tabpfn_client/config.py#L151-L159) returns formatted text. The example rejects missing counters and mismatched daily and monthly deltas. Without a meter, tokens and fees remain unknown. Check usage before restarting after a failed call.

For a one-MWh load, operate when the forecast is strictly below the contract value `v`. Sum `v - actual` over operating hours and subtract one fit fee plus all 13 prediction fees. The scenario values one million tokens and one hour at 10 local currency units each. These are assumptions. Evaluate each of 0, 20, 40, 60, 80, 100, 120 and 150 separately and keep EUR and USD apart.
