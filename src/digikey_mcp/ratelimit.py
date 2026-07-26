import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable

import httpx

REQUESTS_PER_MINUTE_LIMIT = 120
DAILY_QUOTA_LIMIT = 1000
DAILY_QUOTA_WARNING_THRESHOLD = 0.2  # warn once a single run uses >20% of the daily quota

_MAX_RETRIES = 5
_BASE_BACKOFF_SECONDS = 1.0


class RateLimiter:
    """Bounds outgoing requests to DigiKey's per-minute limit and tracks how many
    requests a process has made, so callers (e.g. the BOM tool) can report
    quota usage back to the agent/user.
    """

    def __init__(self, per_minute_limit: int = REQUESTS_PER_MINUTE_LIMIT):
        self._per_minute_limit = per_minute_limit
        self._recent_request_times: deque[float] = deque()
        self._lock = asyncio.Lock()
        self.total_requests = 0

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            while self._recent_request_times and now - self._recent_request_times[0] >= 60:
                self._recent_request_times.popleft()

            if len(self._recent_request_times) >= self._per_minute_limit:
                sleep_for = 60 - (now - self._recent_request_times[0])
                if sleep_for > 0:
                    await asyncio.sleep(sleep_for)
                now = time.monotonic()
                while self._recent_request_times and now - self._recent_request_times[0] >= 60:
                    self._recent_request_times.popleft()

            self._recent_request_times.append(time.monotonic())
            self.total_requests += 1

    def quota_warning(self) -> str | None:
        if self.total_requests > DAILY_QUOTA_LIMIT * DAILY_QUOTA_WARNING_THRESHOLD:
            return (
                f"This run made {self.total_requests} DigiKey API requests. "
                f"DigiKey's daily quota is {DAILY_QUOTA_LIMIT} requests — "
                "large or repeated BOM runs can exhaust it."
            )
        return None


async def request_with_backoff(
    rate_limiter: RateLimiter,
    send: Callable[[], Awaitable[httpx.Response]],
) -> httpx.Response:
    """Calls `send()` (an async no-arg callable returning an httpx.Response),
    retrying on HTTP 429 using the Retry-After header, falling back to
    exponential backoff if the header is absent.
    """
    for attempt in range(_MAX_RETRIES):
        await rate_limiter.acquire()
        response = await send()
        if response.status_code != 429:
            return response

        retry_after = response.headers.get("Retry-After")
        if retry_after is not None:
            try:
                delay = float(retry_after)
            except ValueError:
                delay = _BASE_BACKOFF_SECONDS * (2**attempt)
        else:
            delay = _BASE_BACKOFF_SECONDS * (2**attempt)
        await asyncio.sleep(delay)

    return response
