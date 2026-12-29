"""Optional exact-match LangChain Redis prompt/response cache.

No SQL database is connected. Failure to connect or read/write cache falls back
to live model inference; guardrails and SQL validation remain mandatory.
"""
import logging
import os
from functools import lru_cache
from threading import Lock
from langchain_core.caches import BaseCache
from .config import env_flag

logger = logging.getLogger(__name__)
PREFIX = "querymind-v4"
_lock = Lock()
_counts = dict(hits=0, misses=0, writes=0, errors=0)

def _count(name):
    with _lock:
        _counts[name] += 1

class ResilientRedisCache(BaseCache):
    def __init__(self, backend):
        self.backend = backend

    def lookup(self, prompt, llm_string):
        try:
            result = self.backend.lookup(prompt, llm_string)
            _count("hits" if result is not None else "misses")
            return result
        except Exception:
            _count("errors")
            logger.warning("Redis cache lookup failed; using live inference.")
            return None

    def update(self, prompt, llm_string, return_val):
        try:
            self.backend.update(prompt, llm_string, return_val)
            _count("writes")
        except Exception:
            _count("errors")
            logger.warning("Redis cache update failed; result remains available.")

    def clear(self, **kwargs):
        self.backend.clear(**kwargs)

@lru_cache(maxsize=1)
def get_prompt_cache():
    if not env_flag("REDIS_CACHE_ENABLED", False):
        return None
    try:
        import redis
        from langchain_redis import RedisCache
        url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
        ttl = int(os.getenv("REDIS_CACHE_TTL_SECONDS", "86400"))
        if ttl <= 0:
            raise ValueError("Cache TTL must be positive")
        client = redis.Redis.from_url(url, socket_connect_timeout=2, socket_timeout=2)
        client.ping()
        # RedisCache requires Redis JSON support (Redis 8).
        client.execute_command("JSON.GET", PREFIX + ":probe")
        return ResilientRedisCache(RedisCache(redis_client=client, ttl=ttl, prefix=PREFIX))
    except Exception:
        _count("errors")
        logger.warning("Redis cache unavailable; continuing without it. Restart after fixing Redis.")
        return None

def cache_status():
    enabled = env_flag("REDIS_CACHE_ENABLED", False)
    cache = get_prompt_cache() if enabled else None
    # Status checks are read-only and counters are specific to the current process.
    status = "disabled" if not enabled else "unavailable"
    if cache is not None:
        status = "ready"
        try:
            cache.backend.redis.ping()
        except Exception:
            status = "unavailable"
    with _lock:
        return {"configured": enabled, "status": status, **_counts}
