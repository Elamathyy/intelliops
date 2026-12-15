"""Rebuild the offline demand study with python benchmark.py [path/to/uci.zip]."""

import csv
import hashlib
import io
import json
import math
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path
from urllib.request import urlopen

import numpy as np
from lightgbm import LGBMRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

URL = "https://archive.ics.uci.edu/static/public/275/bike+sharing+dataset.zip"
SHA = "b70182d0d0508e9abbb79306ce5c0cec34869000f8220175ac83d11dbe845401"


def read_series(raw):
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("Dataset changed. Review schema and provenance first.")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        rows = list(csv.DictReader(io.StringIO(archive.read("day.csv").decode())))
    start = date(2011, 1, 1)
    if len(rows) != 731 or any(
        date.fromisoformat(row["dteday"]) != start + timedelta(days=i)
        for i, row in enumerate(rows)
    ):
        raise ValueError("Unexpected daily calendar")
    return [int(r["cnt"]) for r in rows], [int(r["holiday"]) for r in rows]


def features(history, holidays, i):
    # The closest observation is seven days old, even on forecast day seven.
    angle = 2 * math.pi * i / 365.25
    lags = [history[i - offset] for offset in (7, 14, 21, 28)]
    return [
        i,
        holidays[i],
        math.sin(angle),
        math.cos(angle),
        *[int(i % 7 == j) for j in range(6)],
        *lags,
        sum(history[i - 13 : i - 6]) / 7,
    ]


def forecast(counts, holidays, cut, kind="ridge", param=10):
    history = counts[:cut]
    if kind == "ridge":
        model = make_pipeline(StandardScaler(), Ridge(alpha=param))
    else:
        model = LGBMRegressor(
            num_leaves=param,
            n_estimators=60,
            random_state=42,
            n_jobs=1,
            verbosity=-1,
            deterministic=True,
            force_col_wise=True,
        )
    x = np.array([features(history, holidays, i) for i in range(28, cut)])
    model.fit(x, history[28:])
    future = np.array([features(history, holidays, i) for i in range(cut, cut + 7)])
    estimates = (
        model.predict(future)
        if kind == "ridge"
        else model.booster_.predict(future, num_threads=1)
    )
    return [max(0, round(float(v))) for v in estimates]


def tune(y, calendar, kind, grid):
    def loss(p):
        return sum(
            abs(pred - y[cut + j])
            for cut in range(182, 309, 7)
            for j, pred in enumerate(forecast(y, calendar, cut, kind, p))
        )

    return min(grid, key=loss)


def evaluate(y, calendar):
    alpha = tune(y[:365], calendar[:365], "ridge", [0.1, 1, 10, 100])
    leaves = tune(y[:365], calendar[:365], "tree", [5, 12, 24])
    print("alpha, leaves", alpha, leaves)
    rows = []
    residuals = []
    # Seven calibration weeks ending on Jan 2 precede the first test origin.
    for cut in range(318, len(y), 7):
        ridge = forecast(y, calendar, cut, "ridge", alpha)
        if cut >= 367:
            tree = forecast(y, calendar, cut, "tree", leaves)
            scale = np.mean(np.abs(np.subtract(y[7:cut], y[: cut - 7])))
            q = sorted(residuals)[math.ceil(0.8 * (len(residuals) + 1)) - 1]
            for j, m in enumerate(ridge):
                i = cut + j
                lag = y[i - 7]
                mean = sum(y[i - k] for k in [7, 14, 21, 28]) / 4
                drift = max(0, lag + (lag - y[i % 7]) / (i // 7 - 1))
                rows.append(
                    [
                        (date(2011, 1, 1) + timedelta(days=i)).isoformat(),
                        y[i],
                        lag,
                        m,
                        mean,
                        drift,
                        tree[j],
                        max(0, m - q),
                        m + q,
                        float(scale),
                    ]
                )
        residuals.extend(abs(v - y[cut + j]) for j, v in enumerate(ridge))
    return rows


def report(rows):
    y = np.array([r[1:] for r in rows])
    names = ["Previous week", "Ridge", "Four-week mean", "Seasonal drift", "LightGBM"]
    errors = np.abs(y[:, 1:6] - y[:, 0, None])
    weekly = errors.reshape(52, 7, 5).mean(axis=1)
    samples = np.random.default_rng(42).integers(52, size=(10000, 52))
    with open("metrics.csv", "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["model", "day", "mae", "rmse", "wape_pct", "mase"])
        for c, name in enumerate(names):
            gaps = weekly[:, c] - weekly[:, 1]
            print(
                name,
                "MAE",
                errors[:, c].mean(),
                "Ridge wins",
                sum(gaps > 0),
                "CI",
                np.percentile(gaps[samples].mean(axis=1), [2.5, 97.5]),
            )
            for h in range(8):
                s = slice(h - 1, None, 7) if h else slice(None)
                e = errors[s, c]
                out.writerow(
                    [
                        name,
                        h or "all",
                        *[
                            round(float(v), 4)
                            for v in (
                                e.mean(),
                                np.sqrt((e**2).mean()),
                                100 * e.sum() / y[s, 0].sum(),
                                (e / y[s, -1]).mean(),
                            )
                        ],
                    ]
                )
    print("coverage", np.mean((y[:, 0] >= y[:, 6]) & (y[:, 0] <= y[:, 7])))
    print("worst", [rows[i][:4] for i in errors[:, 1].argsort()[-5:]])
    print("baseline wins", sum(errors[:, 0] < errors[:, 1]))
    with open("daily.csv", "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(
            [
                "date",
                "actual",
                *names,
                "lower80",
                "upper80",
                "seasonal_scale",
                "baseline_wins",
            ]
        )
        out.writerows([*r, abs(r[1] - r[2]) < abs(r[1] - r[3])] for r in rows)


if __name__ == "__main__":
    raw = (
        Path(sys.argv[1]).read_bytes()
        if len(sys.argv) > 1
        else urlopen(URL, timeout=60).read()
    )
    rows = evaluate(*read_series(raw))
    report(rows)
    page = Path("index.html")
    prefix, rest = page.read_text(encoding="utf8").split('id="rides">')
    _, suffix = rest.split("</script>", 1)
    page.write_text(
        prefix
        + 'id="rides">'
        + json.dumps([r[:-1] for r in rows], separators=(",", ":"))
        + "</script>"
        + suffix,
        encoding="utf8",
    )
