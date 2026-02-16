from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

log = logging.getLogger(__name__)

_REQUEST_TIMEOUT = 30.0
_MIN_DELAY = 1.0
_BACKOFF_BASE = 10.0
_BACKOFF_FACTOR = 2.0
_MAX_RETRIES = 3


class WCLClientError(Exception):
    pass


class RateLimitedError(WCLClientError):
    pass


@dataclass
class WCLClient:
    api_url: str
    access_token: str
    _last_request_time: float = field(default=0.0, init=False, repr=False)

    def query(self, graphql_query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        for attempt in range(1, _MAX_RETRIES + 1):
            self._throttle()
            try:
                response = httpx.post(
                    self.api_url,
                    json={"query": graphql_query, "variables": variables or {}},
                    headers={"Authorization": f"Bearer {self.access_token}"},
                    timeout=_REQUEST_TIMEOUT,
                )
            except httpx.TimeoutException as exc:
                log.warning("Request timed out (attempt %d/%d)", attempt, _MAX_RETRIES)
                if attempt == _MAX_RETRIES:
                    raise WCLClientError(f"Request timed out after {_MAX_RETRIES} attempts") from exc
                self._backoff(attempt)
                continue
            except httpx.HTTPError as exc:
                log.warning("HTTP error (attempt %d/%d): %s", attempt, _MAX_RETRIES, exc)
                if attempt == _MAX_RETRIES:
                    raise WCLClientError(f"HTTP error after {_MAX_RETRIES} attempts: {exc}") from exc
                self._backoff(attempt)
                continue

            if response.status_code == 429:
                log.warning("Rate limited (attempt %d/%d)", attempt, _MAX_RETRIES)
                if attempt == _MAX_RETRIES:
                    raise RateLimitedError(f"Rate limited after {_MAX_RETRIES} attempts")
                self._backoff(attempt)
                continue

            response.raise_for_status()
            body: dict[str, Any] = response.json()

            if "errors" in body:
                errors = body["errors"]
                log.error("GraphQL errors: %s", errors)
                raise WCLClientError(f"GraphQL errors: {errors}")

            return body.get("data", {})

        raise WCLClientError("Exhausted retries without a response")

    def query_raw(self, graphql_query: str) -> dict[str, Any]:
        """Execute a raw GraphQL query without variables (for dynamically built queries)."""
        return self.query(graphql_query, None)

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request_time
        if elapsed < _MIN_DELAY:
            time.sleep(_MIN_DELAY - elapsed)
        self._last_request_time = time.monotonic()

    @staticmethod
    def _backoff(attempt: int) -> None:
        delay = _BACKOFF_BASE * (_BACKOFF_FACTOR ** (attempt - 1))
        log.info("Backing off for %.1fs", delay)
        time.sleep(delay)
