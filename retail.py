"""Evaluate gross sales in GBP, without publishing customer records."""

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
import hashlib
import io
from pathlib import Path
import sys
from urllib.request import urlopen
from zipfile import ZipFile

from openpyxl import load_workbook
from forecast import predict

URL = "https://archive.ics.uci.edu/static/public/352/online+retail.zip"
SHA = "f5385cbb54bbebf7196389109c6b0621faab0c304e3702548165e71c84aede8b"


def aggregate(raw: bytes) -> dict:
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("Unexpected retail archive")
    with ZipFile(io.BytesIO(raw)) as z:
        book = load_workbook(
            io.BytesIO(z.read("Online Retail.xlsx")), read_only=True, data_only=True
        )
    totals = defaultdict(Decimal)
    for invoice, sku, description, qty, stamp, price, *_ in book.active.iter_rows(
        min_row=2, values_only=True
    ):
        if qty > 0 and price > 0 and not str(invoice).upper().startswith("C"):
            totals[stamp.date()] += qty * Decimal(str(price))
    book.close()
    return totals


def evaluate(totals: dict) -> str:
    start = min(totals)
    # Exclude final incomplete trading day. No invoices means zero recorded sales.
    days = [start + timedelta(days=i) for i in range((max(totals) - start).days)]
    values = [round(totals.get(d, 0)) for d in days]
    lines = ["date,actual_gbp,previous_week,regression"]
    for cut in range(len(days) - 182, len(days), 7):
        for i, v in enumerate(predict(values[:cut]), cut):
            lines.append(f"{days[i]},{values[i]},{values[i - 7]},{v}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raw = (
        Path(sys.argv[1]).read_bytes()
        if len(sys.argv) > 1
        else urlopen(URL, timeout=120).read()
    )
    output = evaluate(aggregate(raw))
    Path("retail-results.csv").write_text(output)
    rows = [list(map(int, line.split(",")[1:])) for line in output.splitlines()[1:]]
    print([sum(abs(r[0] - r[k]) for r in rows) / len(rows) for k in [1, 2]])
