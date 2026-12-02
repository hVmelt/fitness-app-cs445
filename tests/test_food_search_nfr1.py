"""TC-10 / NFR-1: food search returns within 1 s on a 10,000-row table."""
import random
import time

from fitness.food_repository import FoodRepository

WORDS = ["chicken", "rice", "apple", "oat", "yogurt", "beef", "bean", "pasta", "egg", "milk"]


def test_tc10_search_10000_rows_p95_under_1_second():
    # Arrange: 10,000 food rows, 100 two-to-five-letter searches
    random.seed(445)
    rows = [(f"{random.choice(WORDS)} item {i}", random.randint(20, 900)) for i in range(10_000)]
    repo = FoodRepository(rows)
    queries = [random.choice(WORDS)[: random.randint(2, 5)] for _ in range(100)]
    # Act
    times = []
    for q in queries:
        start = time.perf_counter()
        results = repo.search(q)
        times.append(time.perf_counter() - start)
        assert 0 < len(results) <= 20
    p95 = sorted(times)[94]
    print(f"\nNFR-1: p95 = {p95 * 1000:.2f} ms, max = {max(times) * 1000:.2f} ms over 100 searches")
    # Assert
    assert p95 < 1.0
