from datetime import timedelta
from sklearn.linear_model import LinearRegression


def features(i: int) -> list[int]:
    return [i] + [int(i % 7 == j) for j in range(6)]


def predict(values: list[int]) -> list[int]:
    x = [features(i) for i in range(len(values))]
    future = [features(len(values) + j) for j in range(7)]
    model = LinearRegression().fit(x, values)
    return [max(0, round(float(v))) for v in model.predict(future)]


def reconcile(breakdown: list, daily: list, forecast: list) -> dict:
    # Allocate by recent same-weekday share, conserving every rupee.
    weights = {}
    for day, name, v in breakdown:
        if day >= daily[-28][0]:
            weights.setdefault(name, [0] * 7)[
                (date_index(day) - date_index(daily[-28][0])) % 7
            ] += v
    names = sorted(weights)
    result = {p: [] for p in names}
    for j, (_, amount) in enumerate(forecast):
        w = [weights[p][j] for p in names]
        if not sum(w):
            w = [sum(weights[p]) for p in names]
        if not sum(w):
            w = [1] * len(names)
        total = sum(w)
        shares = [divmod(amount * v, total) for v in w]
        left = amount - sum(a for a, b in shares)
        extra = set(sorted(range(len(names)), key=lambda i: -shares[i][1])[:left])
        for i, p in enumerate(names):
            result[p].append(shares[i][0] + int(i in extra))
    return result


def date_index(day: str) -> int:
    from datetime import date

    return date.fromisoformat(day).toordinal()


def evaluate(daily: list, end) -> dict:
    values = [v for _, v in daily]

    # Select on earlier weeks only. Keep the last week for an honest replay.
    folds = []
    for weeks in range(min(9, (len(values) - 21) // 7), 0, -1):
        cut = len(values) - weeks * 7
        train, actual = values[:cut], values[cut : cut + 7]

        def error(estimate):
            return sum(abs(a - b) for a, b in zip(actual, estimate))

        folds.append(
            dict(
                start=daily[cut][0],
                regression=error(predict(train)),
                seasonal=error(train[-7:]),
            )
        )

    def score(key):
        return round(sum(f[key] for f in folds[:-1]) / (7 * (len(folds) - 1)), 2)

    regression, seasonal = score("regression"), score("seasonal")
    use_model = regression < seasonal
    forecast = predict(values) if use_model else values[-7:]
    return dict(
        folds=folds,
        daily=daily,
        total=sum(values),
        regression=regression,
        seasonal=seasonal,
        selected="Linear regression" if use_model else "Previous week",
        forecast=[
            ((end + timedelta(days=i)).isoformat(), v)
            for i, v in enumerate(forecast, 1)
        ],
    )
