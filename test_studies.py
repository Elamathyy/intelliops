import pytest
import csv
import io
import datetime
from decimal import Decimal
from zipfile import ZipFile
from openpyxl import Workbook
from app import sample, requests
from fastapi.testclient import TestClient
from app import app
from ingest import analyse
import benchmark
import retail
import hashlib


@pytest.fixture
def client():
    requests.clear()
    yield TestClient(app)
    requests.clear()


def test_health_and_limits(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/").status_code == 200
    for _ in range(30):
        assert client.post("/analyse", content=b"bad").status_code == 422
    assert client.post("/analyse", content=b"bad").status_code == 429


def test_reconciliation():
    d = analyse(sample())
    assert [sum(v) for v in zip(*d["allocations"].values())] == [
        v for _, v in d["forecast"]
    ]
    assert d["windows"][7][3] == d["daily"][7][1] - d["daily"][0][1]
    assert d["windows"][6][2] == sum(v for _, v in d["daily"][:7]) / 7


def test_units():
    raw = sample().replace("date,product,revenue", "date,product,units,price,revenue")
    lines = raw.splitlines()
    raw = (
        lines[0]
        + "\n"
        + "\n".join(line.rsplit(",", 1)[0] + ",2,1.5,3" for line in lines[1:])
    )
    assert analyse(raw)["total"] == 1080
    with pytest.raises(ValueError):
        analyse(raw.replace("1.5", "5"))


def test_tree_and_intervals(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    y = [100 + i % 19 for i in range(731)]
    h = [0] * 731
    assert benchmark.forecast(y, h, 100, "tree", 5) == benchmark.forecast(
        y[:100], h, 100, "tree", 5
    )
    rows = benchmark.evaluate(y, h)
    assert all(r[7] <= r[3] <= r[8] for r in rows)
    benchmark.report(rows)
    assert len(list(csv.reader(open("metrics.csv")))) == 41


def archive(name, data):
    stream = io.BytesIO()
    with ZipFile(stream, "w") as z:
        z.writestr(name, data)
    return stream.getvalue()


def test_loaders(monkeypatch):
    with pytest.raises(ValueError):
        benchmark.read_series(b"")
    with pytest.raises(ValueError):
        retail.aggregate(b"")
    start = datetime.date(2011, 1, 1)
    days = [start + datetime.timedelta(days=i) for i in range(731)]
    raw = archive(
        "day.csv", "dteday,cnt,holiday\n" + "\n".join(f"{d},7,0" for d in days)
    )
    monkeypatch.setattr(benchmark, "SHA", hashlib.sha256(raw).hexdigest())
    assert benchmark.read_series(raw)[0] == [7] * 731
    wb = Workbook()
    wb.active.append(["invoice", "sku", "name", "qty", "stamp", "price"])
    for d in days[:220]:
        wb.active.append(["1", "a", "A", 2, d, 3.5])
    blob = io.BytesIO()
    wb.save(blob)
    raw = archive("Online Retail.xlsx", blob.getvalue())
    monkeypatch.setattr(retail, "SHA", hashlib.sha256(raw).hexdigest())
    totals = retail.aggregate(raw)
    assert sum(totals.values()) == Decimal(1540)
    assert len(retail.evaluate(totals).splitlines()) == 183
