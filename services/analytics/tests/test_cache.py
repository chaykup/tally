from datetime import date
from decimal import Decimal

import pytest
from redis import ConnectionError

from app import cache
from app.schemas import MonthlyRevenue

ROWS = [{"month": date(2026, 1, 1), "order_count": 2, "units_sold": 8, "revenue": Decimal("79.90")}]


class FakeRedis(dict):
    def set(self, key, value, ex):
        assert ex > 0
        self[key] = value


class BrokenRedis:
    def get(self, key):
        raise ConnectionError("down")


@pytest.fixture
def load():
    def load():
        load.calls += 1
        return ROWS

    load.calls = 0
    return load


def test_second_read_comes_from_the_cache_unchanged(monkeypatch, load):
    fake = FakeRedis()
    monkeypatch.setattr(cache, "get_redis", lambda: fake)
    first, second = cache.cached(["q", {}], load), cache.cached(["q", {}], load)
    assert load.calls == 1
    assert MonthlyRevenue(**first[0]) == MonthlyRevenue(**second[0])

    cache.cached(["q", {"start": date(2026, 1, 1)}], load)  # other parameters, other entry
    assert load.calls == 2


@pytest.mark.parametrize("redis", [None, BrokenRedis()])
def test_reports_work_without_redis(monkeypatch, load, redis):
    monkeypatch.setattr(cache, "get_redis", lambda: redis)
    assert cache.cached(["q"], load) == ROWS
