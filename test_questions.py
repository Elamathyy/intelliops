from datetime import date, timedelta
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from app import app, requests


@pytest.fixture(scope="module")
def dataset():
    requests.clear()
    return "date,product,revenue\n" + "\n".join(
        f"{date(2026, 1, 1) + timedelta(days=i)},{'A' if i % 2 == 0 else 'B'},{i + 1}"
        for i in range(35)
    )


@pytest.mark.parametrize("q,expected", json.loads(Path("questions.json").read_text()))
def test_question(dataset, q, expected):
    response = TestClient(app).post("/ask", params={"question": q}, content=dataset)
    assert response.status_code == 200
    assert response.json()["rows"] == expected


def test_unrecognized(dataset):
    assert (
        TestClient(app)
        .post("/ask", params={"question": "Predict profit"}, content=dataset)
        .status_code
        == 422
    )
