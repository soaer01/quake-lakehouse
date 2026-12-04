"""Client for the USGS earthquake catalogue (FDSN event web service).

Docs: https://earthquake.usgs.gov/fdsnws/event/1/

Only the pieces of the API this pipeline needs are wrapped here. Everything that
decides *what* to ask for is a pure function so it can be tested without a network.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Callable, Iterator

API_URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
MAX_PAGE_SIZE = 20000  # the API rejects larger limits with HTTP 400
RETRY_STATUSES = {429, 500, 502, 503, 504}

log = logging.getLogger(__name__)

# A "fetcher" takes query params and returns the decoded JSON body.
Fetcher = Callable[[dict], dict]


class UsgsError(RuntimeError):
    """The API answered, but not with something we can use."""


def to_iso(dt: datetime) -> str:
    """Format a datetime the way the API expects (UTC, second precision)."""
    if dt.tzinfo is None:
        raise ValueError("naive datetime: pass a timezone-aware value")
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def build_params(
    *,
    start_time: datetime,
    updated_after: datetime,
    page_size: int,
    offset: int = 1,
    min_magnitude: float | None = None,
) -> dict:
    """Query parameters for one page of results.

    start_time     lower bound on when the earthquake happened. The API defaults
                   this to "30 days ago", so it is always sent explicitly.
    updated_after  the incremental watermark: only events whose record changed
                   after this instant are returned.
    offset         1-based position of the first row of the page.
    """
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ValueError(f"page_size must be between 1 and {MAX_PAGE_SIZE}")
    if offset < 1:
        raise ValueError("offset is 1-based")
    params = {
        "format": "geojson",
        "starttime": to_iso(start_time),
        "updatedafter": to_iso(updated_after),
        "orderby": "time-asc",  # stable order makes paging predictable
        "limit": page_size,
        "offset": offset,
    }
    if min_magnitude is not None:
        params["minmagnitude"] = min_magnitude
    return params


def http_fetcher(
    session=None,
    *,
    max_attempts: int = 5,
    backoff_seconds: float = 2.0,
    timeout_seconds: float = 60.0,
    sleep: Callable[[float], None] = time.sleep,
) -> Fetcher:
    """Return a fetcher that calls the real API with retries.

    Retries on connection errors and on 429/5xx, waiting 2s, 4s, 8s, ... between
    attempts. Any other non-200 status fails immediately: a 400 will not fix
    itself by being asked again.
    """
    import requests  # imported here so the pure functions need no dependency

    session = session or requests.Session()

    def fetch(params: dict) -> dict:
        last_error: Exception | None = None
        for attempt in range(1, max_attempts + 1):
            try:
                response = session.get(API_URL, params=params, timeout=timeout_seconds)
            except requests.RequestException as exc:
                last_error = exc
                log.warning("attempt %d/%d failed: %s", attempt, max_attempts, exc)
            else:
                if response.status_code == 200:
                    return response.json()
                if response.status_code not in RETRY_STATUSES:
                    raise UsgsError(f"HTTP {response.status_code}: {response.text[:200]}")
                last_error = UsgsError(f"HTTP {response.status_code}")
                log.warning("attempt %d/%d got HTTP %d", attempt, max_attempts, response.status_code)
            if attempt < max_attempts:
                sleep(backoff_seconds * 2 ** (attempt - 1))
        raise UsgsError(f"gave up after {max_attempts} attempts") from last_error

    return fetch


def iter_events(
    fetch: Fetcher,
    *,
    start_time: datetime,
    updated_after: datetime,
    page_size: int = 5000,
    min_magnitude: float | None = None,
    max_pages: int = 200,
) -> Iterator[dict]:
    """Yield every matching event (one GeoJSON feature each), page by page.

    Stops when a page comes back shorter than page_size. max_pages is a safety
    stop so a bug cannot loop forever.
    """
    offset = 1
    for _ in range(max_pages):
        params = build_params(
            start_time=start_time,
            updated_after=updated_after,
            page_size=page_size,
            offset=offset,
            min_magnitude=min_magnitude,
        )
        body = fetch(params)
        features = body.get("features")
        if not isinstance(features, list):
            raise UsgsError("response has no 'features' list")
        yield from features
        if len(features) < page_size:
            return
        offset += page_size
    raise UsgsError(f"more than {max_pages} pages: narrow the query")
