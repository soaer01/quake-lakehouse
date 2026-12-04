"""Incremental extract: USGS earthquake API -> landing zone.

Run:  python -m quake_lakehouse.extract

Order of operations matters for safety:
  1. read the stored watermark
  2. fetch everything updated since then (minus a small overlap)
  3. write the raw file and its manifest locally
  4. copy both to S3 and/or a Databricks volume, if configured
  5. only then move the watermark forward

If any step before 5 fails, the watermark is unchanged and the next run asks for
the same data again. Re-reading is harmless because Silver de-duplicates.
"""
from __future__ import annotations

import json
import logging
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import landing, usgs, watermark

log = logging.getLogger("quake_lakehouse.extract")


@dataclass(frozen=True)
class Config:
    data_dir: Path = Path("data")
    lookback_days: int = 30          # how far back in event time to consider
    first_run_days: int = 7          # first run: changes from the last N days
    min_magnitude: float | None = 2.5
    page_size: int = 5000
    s3_bucket: str | None = None
    databricks_volume: str | None = None

    @classmethod
    def from_env(cls, env=os.environ) -> "Config":
        mag = env.get("QUAKE_MIN_MAGNITUDE", "2.5")
        return cls(
            data_dir=Path(env.get("QUAKE_DATA_DIR", "data")),
            lookback_days=int(env.get("QUAKE_LOOKBACK_DAYS", "30")),
            first_run_days=int(env.get("QUAKE_FIRST_RUN_DAYS", "7")),
            min_magnitude=None if mag.lower() in ("", "none") else float(mag),
            page_size=int(env.get("QUAKE_PAGE_SIZE", "5000")),
            s3_bucket=env.get("QUAKE_S3_BUCKET") or None,
            databricks_volume=env.get("QUAKE_DATABRICKS_VOLUME") or None,
        )


def run(config: Config, *, fetch: usgs.Fetcher, now: datetime) -> dict:
    """Do one extraction. Returns the manifest of what was written.

    `fetch` and `now` are passed in so tests can run this without a network and
    with a fixed clock.
    """
    state_path = config.data_dir / "state" / "usgs_watermark.json"
    landing_root = config.data_dir / "landing"

    previous_ms = watermark.load(state_path)
    updated_after = watermark.next_updated_after(
        previous_ms=previous_ms, now=now, first_run_lookback=timedelta(days=config.first_run_days)
    )
    start_time = now - timedelta(days=config.lookback_days)
    run_id = landing.make_run_id(now)
    ingest_date = now.astimezone(timezone.utc).strftime("%Y-%m-%d")
    log.info("run %s: events since %s, updated after %s", run_id, usgs.to_iso(start_time), usgs.to_iso(updated_after))

    events = list(
        usgs.iter_events(
            fetch,
            start_time=start_time,
            updated_after=updated_after,
            page_size=config.page_size,
            min_magnitude=config.min_magnitude,
        )
    )
    seen_ms = watermark.max_updated_ms(events)
    manifest = landing.build_manifest(
        run_id=run_id,
        events=events,
        max_updated_ms=seen_ms,
        query={
            "starttime": usgs.to_iso(start_time),
            "updatedafter": usgs.to_iso(updated_after),
            "minmagnitude": config.min_magnitude,
        },
    )

    if not events:
        log.info("no new or updated events; nothing written")
        return manifest

    files = [
        (landing.relative_key("raw", run_id, ingest_date), landing.to_ndjson(events)),
        (landing.relative_key("manifests", run_id, ingest_date), json.dumps(manifest, indent=2)),
    ]
    for key, text in files:
        path = landing.write_local(landing_root, key, text)
        if config.s3_bucket:
            landing.upload_to_s3(path, config.s3_bucket, key)
        if config.databricks_volume:
            landing.upload_to_databricks_volume(path, config.databricks_volume, key)

    watermark.save(state_path, watermark.advance(previous_ms, seen_ms), run_id=run_id)
    log.info("wrote %d events (%d distinct ids)", manifest["event_count"], manifest["distinct_event_ids"])
    return manifest


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        run(Config.from_env(), fetch=usgs.http_fetcher(), now=datetime.now(timezone.utc))
    except Exception:
        log.exception("extract failed; watermark not advanced")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
