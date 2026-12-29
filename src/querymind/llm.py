"""Gemini initialization; the guard model always bypasses caching."""
import os
from functools import lru_cache
from langchain.chat_models import init_chat_model
from langchain_core.rate_limiters import InMemoryRateLimiter
from .config import DEFAULT_MODEL
from .cache import get_prompt_cache

@lru_cache(maxsize=1)
def shared_rate_limiter():
    rpm = float(os.getenv("GEMINI_REQUESTS_PER_MINUTE", "0") or "0")
    if rpm > 0:
        return InMemoryRateLimiter(requests_per_second=rpm/60, max_bucket_size=1, check_every_n_seconds=0.1)
    return None

def get_llm(*, enable_cache=True):
    key = os.getenv("GEMINI_API_KEY")
    if not key or key == "your_key_here":
        raise RuntimeError("Set GEMINI_API_KEY in .env or the environment.")
    cache = get_prompt_cache() if enable_cache else None
    options = dict(api_key=key, temperature=0, max_retries=5, timeout=45,
                   cache=cache if cache is not None else False)
    limiter = shared_rate_limiter()
    if limiter is not None:
        options["rate_limiter"] = limiter
    return init_chat_model(os.getenv("GEMINI_MODEL", DEFAULT_MODEL), **options)
