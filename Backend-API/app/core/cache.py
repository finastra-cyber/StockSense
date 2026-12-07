"""In-process TTL caches using cachetools."""
from cachetools import TTLCache
import threading

_lock = threading.Lock()

# quotes: 60 s
quotes_cache: TTLCache = TTLCache(maxsize=256, ttl=60)

# intraday history: 60 s
intraday_cache: TTLCache = TTLCache(maxsize=64, ttl=60)

# daily history: 10 min
daily_cache: TTLCache = TTLCache(maxsize=128, ttl=600)

# stock info: 6 h
info_cache: TTLCache = TTLCache(maxsize=128, ttl=21600)

# news: 30 min
news_cache: TTLCache = TTLCache(maxsize=256, ttl=1800)

# recommendations: 5 min
reco_cache: TTLCache = TTLCache(maxsize=128, ttl=300)

# indices: 60 s
indices_cache: TTLCache = TTLCache(maxsize=16, ttl=60)


def cache_get(cache: TTLCache, key: str):
    with _lock:
        return cache.get(key)


def cache_set(cache: TTLCache, key: str, value):
    with _lock:
        cache[key] = value
