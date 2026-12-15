import csv
import random
from datetime import date, timedelta
from pathlib import Path
import logging
import json
import time
from collections import deque
from pydantic import BaseModel
from ingest import analyse
from questions import answer
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response

app = FastAPI(title="IntelliOps")
requests = deque()


class Analysis(BaseModel):
    daily: list[tuple[str, int]]
    breakdown: list[tuple[str, str, int]]
    products: list[tuple[str, int]]
    windows: list[tuple[str, int, float, int | None]]
    allocations: dict[str, list[int]]
    folds: list[dict]
    total: int
    regression: float
    seasonal: float
    selected: str
    forecast: list[tuple[str, int]]


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.middleware("http")
async def monitor(request: Request, call_next):
    start = time.monotonic()
    response = await call_next(request)
    logging.getLogger("uvicorn.error").info(
        json.dumps(
            {
                "status": response.status_code,
                "method": request.method,
                "ms": round(1000 * (time.monotonic() - start)),
            }
        )
    )
    return response


def sample() -> str:
    rng = random.Random(42)
    rows = ["date,product,revenue"]
    for i in range(120):
        day = date(2026, 1, 1) + timedelta(days=i)
        for product, base in zip(
            ["Audio", "Displays", "Keyboards"], [3200, 6100, 1800]
        ):
            sales = base + i * 12 + 1100 * (day.weekday() >= 5) + rng.randint(-650, 650)
            rows.append(f"{day},{product},{sales}")
    return "\n".join(rows)


@app.get("/")
def home():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/sample.csv")
def download():
    return Response(
        sample(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=sales.csv"},
    )


@app.get("/demo", response_model=Analysis)
def demo():
    return analyse(sample())


@app.post("/analyse", response_model=Analysis)
async def upload(request: Request):
    return await process(request)


@app.post("/ask")
async def ask(request: Request, question: str) -> dict:
    return await process(request, question)


async def process(request: Request, question: str | None = None) -> dict:
    from starlette.concurrency import run_in_threadpool

    now = time.monotonic()
    while requests and now - requests[0] >= 60:
        requests.popleft()
    if len(requests) >= 30:
        raise HTTPException(429, "Upload limit reached. Retry in one minute.")
    requests.append(now)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 1_000_000:
            raise HTTPException(413, "CSV exceeds 1 MB.")
        data.extend(chunk)
    try:
        if question is not None:
            return await run_in_threadpool(answer, question, data.decode("utf-8-sig"))
        return await run_in_threadpool(analyse, data.decode("utf-8-sig"))
    except (ValueError, csv.Error) as exc:
        raise HTTPException(422, str(exc)) from exc
