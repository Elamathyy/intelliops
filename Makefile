run:
	python -m uvicorn app:app
test:
	ruff check .
	python -m pytest --cov --cov-report=term-missing
	npm test
benchmark:
	python benchmark.py
	python retail.py
