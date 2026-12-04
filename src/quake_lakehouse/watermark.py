"""Incremental-load watermark: "what is the latest change we have already seen?"

The watermark is the largest `properties.updated` value (epoch milliseconds) among
the events extracted so far. The next run asks only for events updated after it.

Two deliberate choices:

* The watermark comes from the data, not from the clock of the machine running
  the job, so a slow or skewed clock cannot make us skip records.
* The next run re-reads a small overlap window before the watermark. That
  produces a few duplicates on purpose; the Silver MERGE removes them. Missing a
  record is worse than reading one twice.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

OVERLAP = timedelta(minutes=10)


def ms_to_datetime(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc)


def max_updated_ms(events: Iterable[dict]) -> int | None:
    """Largest `properties.updated` among the events, or None if there is none."""
    values = [
        e["properties"]["updated"]
        for e in events
        if isinstance(e.get("properties"), dict) and isinstance(e["properties"].get("updated"), int)
    ]
    return max(values) if values else None


def next_updated_after(
    *, previous_ms: int | None, now: datetime, first_run_lookback: timedelta
) -> datetime:
    """The `updatedafter` value for this run.

    First run (no stored watermark): look back a fixed period.
    Later runs: stored watermark minus the overlap window.
    """
    if previous_ms is None:
        return now - first_run_lookback
    return ms_to_datetime(previous_ms) - OVERLAP


def advance(previous_ms: int | None, seen_ms: int | None) -> int | None:
    """New watermark after a run. It never moves backwards."""
    if seen_ms is None:
        return previous_ms
    if previous_ms is None:
        return seen_ms
    return max(previous_ms, seen_ms)


def load(path: Path) -> int | None:
    """Read the stored watermark, or None if the pipeline has never run."""
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8")).get("max_updated_ms")


def save(path: Path, max_updated_ms_value: int | None, *, run_id: str) -> None:
    """Write the watermark. Written to a temp file first so a crash mid-write
    cannot leave a half-written state file behind.

    Some mounted filesystems (e.g. Databricks Unity Catalog volumes) do not allow
    renaming over an existing file; there the file is written directly instead.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"max_updated_ms": max_updated_ms_value, "last_run_id": run_id}, indent=2)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    try:
        tmp.replace(path)
    except OSError:
        path.write_text(text, encoding="utf-8")
        tmp.unlink(missing_ok=True)
