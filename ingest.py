import csv
import io
import sqlite3
from contextlib import closing
from datetime import date
from decimal import Decimal, InvalidOperation
from forecast import evaluate, reconcile


def analyse(raw: str) -> dict:
    rows = csv.DictReader(io.StringIO(raw), strict=True)
    if rows.fieldnames not in (
        ["date", "product", "revenue"],
        ["date", "product", "units", "price", "revenue"],
    ):
        raise ValueError("Use the header date,product,revenue in that order.")
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE sales(day TEXT, product TEXT, revenue INTEGER)")
        for row in rows:
            try:
                day = date.fromisoformat(row["date"])
                product = row["product"].strip()
                amount = int(row["revenue"])
                if "units" in row:
                    units = int(row["units"])
                    price = Decimal(row["price"])
                    if (
                        not 0 < units <= 10**9
                        or not price.is_finite()
                        or not 0 <= price <= 10**9
                        or abs(units * price - amount) > Decimal("0.5")
                    ):
                        raise ValueError
                if (
                    None in row
                    or not 1 <= len(product) <= 80
                    or not 0 <= amount <= 10**9
                    or day.isoformat() != row["date"]
                ):
                    raise ValueError
            except (InvalidOperation, TypeError, AttributeError, ValueError):
                raise ValueError(
                    f"Check the date, product and whole rupees on line {rows.line_num}."
                )
            db.execute(
                "INSERT INTO sales VALUES (?, ?, ?)", (day.isoformat(), product, amount)
            )
        stats = db.execute(
            "SELECT day,SUM(revenue),AVG(SUM(revenue)) OVER (ORDER BY day ROWS 6 PRECEDING), SUM(revenue)-LAG(SUM(revenue),7) OVER (ORDER BY day) FROM sales GROUP BY day ORDER BY day"
        ).fetchall()
        breakdown = db.execute("""
            SELECT day, product, SUM(revenue) FROM sales
            GROUP BY day, product ORDER BY day, product
        """).fetchall()
        products = db.execute("""
            SELECT product, SUM(revenue) AS total FROM sales
            GROUP BY product ORDER BY total DESC, product LIMIT 5
        """).fetchall()

    daily = [(d, v) for d, v, *_ in stats]
    if not 35 <= len(daily) <= 3650:
        raise ValueError("Provide 35 to 3,650 days of sales.")
    end = date.fromisoformat(daily[-1][0])
    if (end - date.fromisoformat(daily[0][0])).days != len(
        daily
    ) - 1 or end.year == 9999:
        raise ValueError(
            "Use consecutive dates before year 9999. Include zero-sales days."
        )

    result = evaluate(daily, end)
    return dict(
        **result,
        breakdown=breakdown,
        products=products,
        windows=stats,
        allocations=reconcile(breakdown, daily, result["forecast"]),
    )
