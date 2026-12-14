"""Submit dataset identifiers to the F-UJI assessment API."""

import logging
import re
import time
from concurrent.futures import CancelledError
from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import TIMEOUT_MAX, Condition
from urllib.error import HTTPError
from urllib.parse import urlsplit

from src.clients.http_client import fetch_json, retry_after_seconds
from src.server import ADAPTERS


DEFAULT_URL = "http://127.0.0.1:1071/fuji/api/v1/evaluate"
DEFAULT_TIMEOUT = 180
DEFAULT_REQUESTS_PER_MINUTE = 10
METRIC_VERSION = "0.8"
MAX_RATE_LIMIT_ATTEMPTS = 5
INITIAL_RATE_LIMIT_DELAY = 30

_LOGGER = logging.getLogger(__name__)
_HTTP_429 = re.compile(r"\b(?:status(?: code)?|http(?: error)?)(?:\s*[-:=]+\s*|\s+)429\b", re.IGNORECASE)

class _RequestPacer:
    """Space request starts and share the cooldown across batch workers."""

    def __init__(self, requests_per_minute: int):
        self._interval = 60 / requests_per_minute
        self._next_start = time.monotonic()
        self._condition = Condition()
        self._cancelled = False

    def wait_for_turn(self) -> None:
        with self._condition:
            while not self._cancelled:
                now = time.monotonic()
                delay = self._next_start - now
                if delay <= 0:
                    self._next_start = now + self._interval
                    return
                self._condition.wait(timeout=min(delay, TIMEOUT_MAX))
        raise CancelledError()

    def defer(self, seconds: float) -> None:
        with self._condition:
            self._next_start = max(self._next_start, time.monotonic() + seconds)

    def cancel(self) -> None:
        with self._condition:
            self._cancelled = True
            self._condition.notify_all()


def _upstream_rate_limited(payload: dict) -> bool:
    # The evaluate endpoint can return HTTP 200 after a metadata source returned 429.
    metrics = payload.get("results")
    if not isinstance(metrics, list):
        return False
    for metric in metrics:
        debug = metric.get("test_debug") if isinstance(metric, dict) else None
        if isinstance(debug, list) and any(isinstance(line, str) and _HTTP_429.search(line) for line in debug):
            return True
    return False


@dataclass(frozen=True)
class FujiClient:
    url: str = DEFAULT_URL
    timeout: int = DEFAULT_TIMEOUT
    basic_auth: tuple[str, str] | None = field(default=None, repr=False)
    use_headless: bool = False
    requests_per_minute: int = DEFAULT_REQUESTS_PER_MINUTE
    _pacer: _RequestPacer = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        if self.requests_per_minute < 1:
            raise ValueError("F-UJI requests per minute must be positive.")
        object.__setattr__(self, "_pacer", _RequestPacer(self.requests_per_minute))

    def cancel_pending(self) -> None:
        self._pacer.cancel()

    def evaluate(self, repository: str, object_identifier: str) -> dict:
        adapter = ADAPTERS[repository]
        # OpenNeuro snapshot pages expose their JSON-LD after rendering.
        use_headless = self.use_headless or (
            repository == "openneuro" and urlsplit(object_identifier).hostname in adapter.HOSTS
        )
        payload = self._request_assessment(object_identifier, use_headless=use_headless)
        if payload.get("metric_version") != METRIC_VERSION:
            raise ValueError(f"Expected F-UJI metrics {METRIC_VERSION}; got {payload.get('metric_version')!r}.")
        metrics = payload.get("results")
        if not isinstance(metrics, list) or not metrics or not isinstance(payload.get("summary"), dict):
            raise ValueError("F-UJI returned no assessment metrics or summary.")

        return {
            "tool": "fuji",
            "repository": repository,
            "repositoryName": adapter.DISPLAY_NAME,
            "sourceUrl": object_identifier,
            "evaluatedAt": datetime.now(timezone.utc).isoformat(),
            "fuji": payload,
        }

    def _request_assessment(self, object_identifier: str, *, use_headless: bool) -> dict:
        body = {
            "object_identifier": object_identifier,
            "metric_version": f"metrics_v{METRIC_VERSION}",
            "test_debug": True,
            "use_datacite": True,
            "use_github": False,
            "use_headless": use_headless,
        }
        for attempt in range(1, MAX_RATE_LIMIT_ATTEMPTS + 1):
            self._pacer.wait_for_turn()
            try:
                payload = fetch_json(
                    self.url, service="F-UJI", timeout=self.timeout, basic_auth=self.basic_auth, json_body=body,
                )
            except HTTPError as error:
                if error.code != 429:
                    raise
                retry_after = retry_after_seconds(error.headers.get("Retry-After") if error.headers else None)
                error.close()
                source = "The F-UJI API"
            else:
                if not _upstream_rate_limited(payload):
                    return payload
                retry_after = 0
                source = "An upstream service used by F-UJI"

            delay = max(retry_after, INITIAL_RATE_LIMIT_DELAY * 2 ** (attempt - 1))
            self._pacer.defer(delay)
            _LOGGER.warning("%s returned HTTP 429. Pausing new F-UJI requests for at least %.0f seconds.", source, delay)

        raise RuntimeError(f"{source} returned HTTP 429 after {MAX_RATE_LIMIT_ATTEMPTS} attempts.")
