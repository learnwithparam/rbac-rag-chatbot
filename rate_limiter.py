"""
Rate limiter
============

Sliding-window rate limiter, per-username. In-memory only; on process
restart, everyone resets. For a real system you'd persist timestamps to
Redis or a DB column. See Challenge 3 in the README for per-role limits.
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from typing import Dict, List

from config import RATE_LIMIT_MAX_REQUESTS, RATE_LIMIT_WINDOW_SECONDS

logger = logging.getLogger(__name__)


class RateLimiter:
    def __init__(
        self,
        window_seconds: int = RATE_LIMIT_WINDOW_SECONDS,
        max_requests: int = RATE_LIMIT_MAX_REQUESTS,
    ) -> None:
        self.window = window_seconds
        self.max_requests = max_requests
        self.user_requests: Dict[str, List[float]] = defaultdict(list)

    def check_rate_limit(self, username: str) -> bool:
        """Return True if the request is allowed; False if it should be refused."""
        now = time.time()
        window_start = now - self.window

        self.user_requests[username] = [
            ts for ts in self.user_requests[username] if ts > window_start
        ]

        if len(self.user_requests[username]) >= self.max_requests:
            logger.warning("Rate limit exceeded for %s", username)
            return False

        self.user_requests[username].append(now)
        return True

    def remaining(self, username: str) -> int:
        return max(0, self.max_requests - len(self.user_requests.get(username, [])))
