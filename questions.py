"""Translate a small English vocabulary to reviewed SQL templates."""

import re
import sqlite3
import time
from contextlib import closing
from ingest import analyse

RULES = [
    (r"total revenue|sum all sales", "SUM(revenue) FROM sales"),
    (
        r"how many products|count distinct products",
        "COUNT(DISTINCT product) FROM sales",
    ),
    (r"how many days|count trading days", "COUNT(DISTINCT day) FROM sales"),
    (
        r"best day|highest revenue date",
        "day,SUM(revenue) FROM sales GROUP BY day ORDER BY 2 DESC,day LIMIT 1",
    ),
    (
        r"worst day|lowest revenue date",
        "day,SUM(revenue) FROM sales GROUP BY day ORDER BY 2,day LIMIT 1",
    ),
    (
        r"top product|best selling product",
        "product,SUM(revenue) FROM sales GROUP BY product ORDER BY 2 DESC,product LIMIT 1",
    ),
    (
        r"(?:mean|average) daily (?:sales|revenue)",
        "AVG(v) FROM (SELECT SUM(revenue) v FROM sales GROUP BY day)",
    ),
    (
        r"sales last week|revenue over the last 7 days",
        "SUM(revenue) FROM sales WHERE day >= date((SELECT MAX(day) FROM sales), '-6 days')",
    ),
    (
        r"(?:revenue|sales) (?:by|per) product",
        "product,SUM(revenue) FROM sales GROUP BY product ORDER BY 2 DESC,product",
    ),
    (r"most recent date|latest day", "MAX(day) FROM sales"),
]


def allow(action, table, column, db, trigger):
    if action == sqlite3.SQLITE_READ:
        return sqlite3.SQLITE_OK if table == "sales" else sqlite3.SQLITE_DENY
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def answer(question: str, raw: str) -> dict:
    text = re.sub(
        r"^(?:what was |what were |show )(?:the )?",
        "",
        question.lower().strip().rstrip("?"),
    )
    template = next(
        (sql for pattern, sql in RULES if re.fullmatch(pattern, text)), None
    )
    if not template:
        raise ValueError(
            "Unsupported question. Try 'total revenue' or 'sales by product'."
        )
    rows = analyse(raw)["breakdown"]
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE sales(day TEXT, product TEXT, revenue INTEGER)")
        db.executemany("INSERT INTO sales VALUES (?,?,?)", rows)
        db.execute("PRAGMA query_only=ON")
        db.set_authorizer(allow)
        stop = time.monotonic() + 1
        db.set_progress_handler(lambda: int(time.monotonic() > stop), 1000)
        sql = "SELECT * FROM (SELECT " + template + ") LIMIT 100"
        try:
            return {"sql": sql, "rows": db.execute(sql).fetchall()}
        except sqlite3.Error as exc:
            raise ValueError("Query unavailable or exceeded execution budget.") from exc
