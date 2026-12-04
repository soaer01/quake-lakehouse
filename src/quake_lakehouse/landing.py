"""Write raw extracts to the landing zone, unchanged.

Layout (the same under a local folder, an S3 bucket and a Databricks volume):

    raw/usgs/ingest_date=YYYY-MM-DD/usgs_<run_id>.ndjson     one event per line
    manifests/usgs/ingest_date=YYYY-MM-DD/usgs_<run_id>.json  what the run produced

Raw files are never edited after they are written. The manifest records how many
events the extractor wrote, so a later step can check that Bronze loaded them all.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)


def make_run_id(now: datetime) -> str:
    """Sortable, filename-safe id for one extraction run."""
    return now.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def relative_key(kind: str, run_id: str, ingest_date: str) -> str:
    """Path of a file inside the landing zone, relative to its root.

    kind is 'raw' (the .ndjson data file) or 'manifests' (its .json summary).
    """
    if kind not in ("raw", "manifests"):
        raise ValueError("kind must be 'raw' or 'manifests'")
    extension = "ndjson" if kind == "raw" else "json"
    return f"{kind}/usgs/ingest_date={ingest_date}/usgs_{run_id}.{extension}"


def to_ndjson(events: list[dict]) -> str:
    """One compact JSON object per line. Key order and values are left as
    received: Bronze must be able to show exactly what the source sent."""
    return "".join(json.dumps(e, separators=(",", ":"), ensure_ascii=False) + "\n" for e in events)


def build_manifest(*, run_id: str, events: list[dict], query: dict, max_updated_ms: int | None) -> dict:
    return {
        "run_id": run_id,
        "source": "usgs_fdsn_event",
        "event_count": len(events),
        "distinct_event_ids": len({e.get("id") for e in events}),
        "max_updated_ms": max_updated_ms,
        "query": query,
    }


def write_local(root: Path, key: str, text: str) -> Path:
    path = root / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def upload_to_s3(local_path: Path, bucket: str, key: str) -> None:
    """Copy one file to S3. Credentials come from the standard AWS chain
    (environment variables, ~/.aws/credentials, or an assumed role)."""
    import boto3  # optional dependency: only needed when an S3 bucket is configured

    boto3.client("s3").upload_file(str(local_path), bucket, key)
    log.info("uploaded s3://%s/%s", bucket, key)


def upload_to_databricks_volume(local_path: Path, volume_root: str, key: str) -> None:
    """Copy one file into a Unity Catalog volume, e.g. /Volumes/workspace/quake/landing.

    Needs DATABRICKS_HOST and DATABRICKS_TOKEN in the environment.
    """
    from databricks.sdk import WorkspaceClient  # optional dependency

    target = f"{volume_root.rstrip('/')}/{key}"
    with local_path.open("rb") as handle:
        WorkspaceClient().files.upload(target, handle, overwrite=True)
    log.info("uploaded %s", target)
