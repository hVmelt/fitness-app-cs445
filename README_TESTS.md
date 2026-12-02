# Tests for the CS445 Testing Milestone Lab

Copy `src/fitness/`, `tests/` and `pytest.ini` into the repo root.

```
pip install pytest pytest-cov
python3 -m pytest -v                                   # §3 run output
python3 -m pytest --cov=fitness --cov-branch --cov-report=term-missing   # §4 coverage
python3 -m pytest -s tests/test_food_search_nfr1.py    # §5 NFR-1 timing
```
