"""Per-user rate limits for write actions.

A fixed window counter in the cache, keyed by user id (not IP: a whole campus
can share one IP behind university Wi-Fi). Only POSTs count. In production the
cache is a database table, so all workers share the counters.
"""

import time
from collections.abc import Callable
from functools import wraps
from typing import Concatenate

from django.core.cache import cache
from django.http.response import HttpResponseBase
from django.shortcuts import render

from core.auth import AuthedRequest

type View[**P] = Callable[Concatenate[AuthedRequest, P], HttpResponseBase]


def hit(scope: str, key: str, limit: int, period: int) -> bool:
    """Count one action; True if it's still within the limit."""
    window = int(time.time() // period)
    cache_key = f"rl:{scope}:{key}:{window}"
    cache.add(cache_key, 0, timeout=period + 5)
    try:
        count = cache.incr(cache_key)
    except ValueError:  # expired between add and incr
        cache.set(cache_key, 1, timeout=period + 5)
        count = 1
    return count <= limit


def ratelimit[**P](scope: str, limit: int, period: int) -> Callable[[View[P]], View[P]]:
    def decorator(view: View[P]) -> View[P]:
        @wraps(view)
        def wrapper(
            request: AuthedRequest, /, *args: P.args, **kwargs: P.kwargs
        ) -> HttpResponseBase:
            if request.method == "POST" and not hit(scope, str(request.user.pk), limit, period):
                return render(request, "core/429.html", status=429)
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


MINUTE = 60
HOUR = 60 * MINUTE
DAY = 24 * HOUR
