"""Short-lived Redis cache for report results.

Reports are read often and aggregate the whole order history, while being a few seconds out
of date is fine. Redis is optional: if it is missing or down, reports come from the database.
"""

import hashlib
import json
import logging
from collections.abc import Callable
from functools import lru_cache

from redis import Redis, RedisError

from tally_common.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache
def get_redis() -> Redis | None:
    url = get_settings().redis_url
    if not url:
        return None
    return Redis.from_url(url, socket_timeout=0.25, socket_connect_timeout=0.25, decode_responses=True)


def cached(key_parts: list, load: Callable[[], list[dict]]) -> list[dict]:
    """Return the cached rows for this query, or load and store them."""
    redis = get_redis()
    if redis is None:
        return load()

    key = "report:" + hashlib.sha256(json.dumps(key_parts, default=str).encode()).hexdigest()
    try:
        if hit := redis.get(key):
            return json.loads(hit)
    except RedisError as exc:
        logger.warning("Report cache unavailable: %s", exc)
        return load()

    rows = load()
    try:
        # Decimals and dates become strings, which the response models parse back.
        redis.set(key, json.dumps(rows, default=str), ex=get_settings().report_cache_seconds)
    except RedisError as exc:
        logger.warning("Report not cached: %s", exc)
    return rows
