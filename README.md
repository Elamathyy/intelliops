# IntelliOps

[![CI](https://github.com/Elamathyy/intelliops/actions/workflows/ci.yml/badge.svg)](https://github.com/Elamathyy/intelliops/actions/workflows/ci.yml)

[Open the live dashboard](https://intelliops-elamathy.onrender.com) · [90-second visual walkthrough](demo.mp4) · [Daily predictions](daily.csv) · [Metrics by horizon](metrics.csv)

Compare a forecast against what a planner could have known on the day. Choose **Bike demand** to inspect the biggest miss. The retail tabs use a separate synthetic dataset or your CSV. On Render, uploads are processed in memory by FastAPI and discarded after the request. For local processing, download and open index.html.

![Bike demand forecast comparison](demand.png)

## What won?

Across 52 weekly forecasts from 3 January to 31 December 2012, Ridge beat repeating the previous week in **37 weeks**, cutting mean absolute error by **17.0%**. The comparison against a stronger four-week average was inconclusive.

| Bike rentals | MAE | RMSE | WAPE | MASE |
|---|---:|---:|---:|---:|
| Ridge | 921.80 | 1271.04 | 16.40% | 1.094 |
| Four matching weekdays | 942.74 | 1331.50 | 16.78% | 1.120 |
| LightGBM | 944.12 | 1277.19 | 16.80% | 1.122 |
| Previous week | 1110.52 | 1563.70 | 19.76% | 1.319 |
| Previous week with drift | 1116.30 | 1573.76 | 19.87% | 1.326 |

**Uncertainty.** The paired mean advantage of Ridge over last week was 189 rentals/day (95% percentile interval 71 to 309). Against the four-week mean it was 21 (−28 to 69), and against LightGBM 22 (−38 to 78). We resampled 52 paired weekly errors 10,000 times with seed 42. Correlation between successive weeks can make these intervals too narrow.

| Forecast day | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Previous week MAE | 1221 | 907 | 754 | 994 | 1433 | 1322 | 1142 |
| Ridge MAE | 863 | 913 | 798 | 801 | 1178 | 1034 | 866 |

The baseline won on 162 individual dates, including an advantage on average at horizons 2 and 3. Each horizon always falls on the same weekday. This design cannot separate weekday effects from horizon effects. [Daily results](daily.csv) flag every baseline win.

**Five largest Ridge misses.** On 29 October, the model predicted 6,231 rentals and observed only 22. The other largest absolute errors were 5,269 on 30 October, 5,034 on 22 April, 4,774 on 26 December and 4,279 on 24 December. A planner should check for service disruptions and special events. Counts alone cannot establish the cause.

### Evaluation design

- Use only 2011 for model selection. Nineteen expanding weekly origins starting at zero-based index 182 compare Ridge penalties 0.1, 1, 10 and 100 and LightGBM leaf counts 5, 12 and 24 by absolute error. Winners were 100 and 5. This supersedes the exploratory fixed-alpha 10 comparison. The 2012 results had already been examined, so an independent future period is still desirable.
- Each weekly refit uses all earlier observations with complete lag histories. Features include calendar, holiday, annual seasonality, trend, four weekly lags and a trailing mean ending seven days before the target. Future weather is unavailable. The drift baseline adds one average weekly increment since the first matching weekday.
- The 80% bands use a rolling conformal-style absolute residual quantile with rank ceil(0.8 × (n + 1)), seeded by seven earlier weeks and updated after each full week. Empirical coverage was **77.2%**. The model refits and time dependence preclude a fixed split-conformal guarantee. MASE scales each error by the in-sample seven-day naive MAE at its origin.

## UK retail check

[Reproduce](retail.py) · [182 evaluation days](retail-results.csv)

On UCI Online Retail, weekday regression averaged **£11,668.59** daily absolute error versus **£12,017.23** for the prior week over the last 26 complete seven-day windows, a **2.9%** reduction. The target is gross positive invoice value, rounded to pounds. Exclude cancellations, nonpositive quantities and prices, and the final partial day. Dates without invoices count as zero recorded sales. Missing records could bias this estimate. The data does not measure profit or unmet demand.

## Architecture

```text
UCI archives → checksum → Python studies → CSV results + embedded bike predictions
Browser → local CSV parser or FastAPI → SQLite aggregation → rolling forecast
        → product attribution, weekly replay, scenario calculator and CSV downloads
```

Render serves the dashboard and runs the Python forecast API. Double-click mode uses JavaScript locally. The browser test starts a real API process and checks all seven sample predictions within ₹1. The bike dashboard reads saved predictions in both modes.

## Run and contribute

Use Python 3.11, Node 22 and a virtual environment. From the repository root run the following.

```sh
python -m pip install -r requirements.txt
npm install
npx playwright install chromium
make test
make run
```

Without Make, run `ruff check .`, `python -m pytest --cov --cov-report=term-missing`, `npm test` and `python -m uvicorn app:app`. Open [localhost](http://127.0.0.1:8000) or [API docs](http://127.0.0.1:8000/docs). Use `BROWSER_CHANNEL=chrome` for installed Chrome. Rebuild results with `make benchmark` or run each study script with its ZIP path. Re-lock with `uv pip compile requirements.in --universal --python-version 3.11 -o requirements.txt`. Verify metrics before submitting a change.

For Docker run `docker build -t intelliops .` then `docker run --rm -p 8000:8000 intelliops`. Render configuration is included. [API documentation](https://intelliops-elamathy.onrender.com/docs) · [Health check](https://intelliops-elamathy.onrender.com/health)

## CSV and limitations

Use UTF-8, one record per line, with header `date,product,revenue` or `date,product,units,price,revenue`. Provide 35–3,650 consecutive ISO dates. Revenue is nonnegative whole INR up to 1 billion per row. Positive integer units times price must match within ₹0.50. Duplicate rows count. Missing product days count as zero. The 1 MB API discards records after processing and limits uploads to 30 per minute per worker across callers. It has no accounts or persistent storage.

The retail model uses up to eight selection weeks, a separate final test week and then a full refit. Product estimates distribute daily totals by recent weekday shares with largest-remainder rounding. These are allocations. Break-even inputs are independent user assumptions. A 10% discount requires 11.11% more units to maintain revenue. Promotions confound observed prices, so the calculator does not estimate elasticity.

Next steps include validating on a new time period, monitoring coverage by weekday and testing the effect of known service closures.

## Ask the local API

Post the same raw CSV body to `/ask?question=total%20revenue`. The response includes the executed SQL and rows. Ten supported intents use fixed SELECT templates, a read-only connection, a sales-only table policy, a 100-row cap and a one-second SQLite execution budget. The endpoint shares the upload limit. No model credentials or outside data transfer are required.

All 20 [curated examples](questions.json) matched their expected results on a 35-day fixture after correcting the parser for “the best day”. These examples are regression tests, not a blind evaluation. Arbitrary English and profit questions are unsupported and return 422. This feature is available on the Python API only.

## Data credits

- Hadi Fanaee-T, [Bike Sharing](https://doi.org/10.24432/C5W894), UCI. Daily counts and holiday flags adapted into forecasts and intervals.
- Daqing Chen, [Online Retail](https://doi.org/10.24432/C5BW33), UCI. Positive invoice lines aggregated by date. No customer identifiers are published.

Both datasets are used under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
