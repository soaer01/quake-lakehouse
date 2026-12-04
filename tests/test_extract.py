"""Tests for the extract and landing code. No network, no cloud accounts.

Run:  python -m unittest discover -s tests -v      (or: python -m pytest)
"""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quake_lakehouse import landing, usgs, watermark  # noqa: E402
from quake_lakehouse.extract import Config, run  # noqa: E402

NOW = datetime(2026, 11, 16, 12, 0, 0, tzinfo=timezone.utc)


def event(event_id: str, updated_ms: int, mag: float = 4.0) -> dict:
    return {
        "type": "Feature",
        "id": event_id,
        "properties": {"mag": mag, "place": "10 km N of Somewhere, CA", "time": updated_ms - 60_000, "updated": updated_ms},
        "geometry": {"type": "Point", "coordinates": [-120.5, 36.1, 8.2]},
    }


class FakeApi:
    """Stands in for the HTTP fetcher: serves `events` page by page and records the calls."""

    def __init__(self, events):
        self.events = events
        self.calls = []

    def __call__(self, params):
        self.calls.append(params)
        start = params["offset"] - 1
        return {"features": self.events[start : start + params["limit"]]}


class BuildParamsTest(unittest.TestCase):
    def test_always_sends_start_time_and_watermark(self):
        p = usgs.build_params(start_time=NOW - timedelta(days=30), updated_after=NOW - timedelta(hours=1), page_size=100)
        self.assertEqual(p["starttime"], "2026-10-17T12:00:00")
        self.assertEqual(p["updatedafter"], "2026-11-16T11:00:00")
        self.assertEqual((p["format"], p["orderby"], p["limit"], p["offset"]), ("geojson", "time-asc", 100, 1))
        self.assertNotIn("minmagnitude", p)

    def test_converts_other_time_zones_to_utc(self):
        pkt = timezone(timedelta(hours=5))
        self.assertEqual(usgs.to_iso(datetime(2026, 11, 16, 17, 0, tzinfo=pkt)), "2026-11-16T12:00:00")

    def test_rejects_naive_datetime_and_bad_page_size(self):
        with self.assertRaises(ValueError):
            usgs.to_iso(datetime(2026, 11, 16))
        with self.assertRaises(ValueError):
            usgs.build_params(start_time=NOW, updated_after=NOW, page_size=20001)


class PagingTest(unittest.TestCase):
    def test_reads_all_pages_and_stops_on_short_page(self):
        api = FakeApi([event(f"e{i}", 1000 + i) for i in range(7)])
        got = list(usgs.iter_events(api, start_time=NOW, updated_after=NOW, page_size=3))
        self.assertEqual([e["id"] for e in got], [f"e{i}" for i in range(7)])
        self.assertEqual([c["offset"] for c in api.calls], [1, 4, 7])

    def test_exact_multiple_needs_one_empty_page_to_stop(self):
        api = FakeApi([event(f"e{i}", 1000 + i) for i in range(6)])
        self.assertEqual(len(list(usgs.iter_events(api, start_time=NOW, updated_after=NOW, page_size=3))), 6)
        self.assertEqual(len(api.calls), 3)

    def test_malformed_response_raises(self):
        with self.assertRaises(usgs.UsgsError):
            list(usgs.iter_events(lambda p: {"error": "x"}, start_time=NOW, updated_after=NOW))


class RetryTest(unittest.TestCase):
    class Response:
        def __init__(self, status, body=None):
            self.status_code, self._body, self.text = status, body or {}, "body"

        def json(self):
            return self._body

    class Session:
        def __init__(self, responses):
            self.responses, self.calls = list(responses), 0

        def get(self, url, params, timeout):
            self.calls += 1
            return self.responses.pop(0)

    def test_retries_503_then_succeeds_with_growing_waits(self):
        session = self.Session([self.Response(503), self.Response(429), self.Response(200, {"features": []})])
        waits = []
        fetch = usgs.http_fetcher(session, sleep=waits.append)
        self.assertEqual(fetch({}), {"features": []})
        self.assertEqual(waits, [2.0, 4.0])

    def test_does_not_retry_a_400(self):
        session = self.Session([self.Response(400)])
        with self.assertRaises(usgs.UsgsError):
            usgs.http_fetcher(session, sleep=lambda s: None)({})
        self.assertEqual(session.calls, 1)

    def test_gives_up_after_max_attempts(self):
        session = self.Session([self.Response(500)] * 3)
        with self.assertRaises(usgs.UsgsError):
            usgs.http_fetcher(session, max_attempts=3, sleep=lambda s: None)({})
        self.assertEqual(session.calls, 3)


class WatermarkTest(unittest.TestCase):
    def test_first_run_looks_back_fixed_period(self):
        got = watermark.next_updated_after(previous_ms=None, now=NOW, first_run_lookback=timedelta(days=7))
        self.assertEqual(got, NOW - timedelta(days=7))

    def test_later_runs_reread_an_overlap_window(self):
        ms = int(NOW.timestamp() * 1000)
        got = watermark.next_updated_after(previous_ms=ms, now=NOW, first_run_lookback=timedelta(days=7))
        self.assertEqual(got, NOW - watermark.OVERLAP)

    def test_watermark_never_moves_backwards(self):
        self.assertEqual(watermark.advance(500, 300), 500)
        self.assertEqual(watermark.advance(500, 900), 900)
        self.assertEqual(watermark.advance(500, None), 500)
        self.assertEqual(watermark.advance(None, 900), 900)

    def test_save_falls_back_to_direct_write_when_rename_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state" / "usgs_watermark.json"
            watermark.save(path, 100, run_id="first")
            original_replace = Path.replace

            def refuse(self, target):
                raise OSError("rename not supported")

            Path.replace = refuse
            try:
                watermark.save(path, 200, run_id="second")
            finally:
                Path.replace = original_replace
            self.assertEqual(watermark.load(path), 200)
            self.assertFalse(path.with_suffix(".tmp").exists())

    def test_max_updated_ignores_broken_records(self):
        events = [event("a", 10), {"id": "no-properties"}, {"id": "b", "properties": {"updated": None}}, event("c", 30)]
        self.assertEqual(watermark.max_updated_ms(events), 30)
        self.assertIsNone(watermark.max_updated_ms([]))


class LandingTest(unittest.TestCase):
    def test_ndjson_is_one_parseable_object_per_line(self):
        events = [event("a", 1), event("b", 2)]
        lines = landing.to_ndjson(events).splitlines()
        self.assertEqual([json.loads(line) for line in lines], events)

    def test_keys_are_partitioned_by_ingest_date(self):
        self.assertEqual(
            landing.relative_key("raw", "20261116T120000Z", "2026-11-16"),
            "raw/usgs/ingest_date=2026-11-16/usgs_20261116T120000Z.ndjson",
        )
        self.assertTrue(landing.relative_key("manifests", "r", "2026-11-16").startswith("manifests/usgs/"))

    def test_manifest_counts_rows_and_distinct_ids(self):
        m = landing.build_manifest(run_id="r", events=[event("a", 1), event("a", 2), event("b", 3)], query={}, max_updated_ms=3)
        self.assertEqual((m["event_count"], m["distinct_event_ids"]), (3, 2))


class RunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = Config(data_dir=Path(self.tmp.name), page_size=100)
        self.state = Path(self.tmp.name) / "state" / "usgs_watermark.json"

    def test_first_run_writes_files_and_watermark(self):
        manifest = run(self.config, fetch=FakeApi([event("a", 1000), event("b", 3000)]), now=NOW)
        raw = Path(self.tmp.name) / "landing" / "raw" / "usgs" / "ingest_date=2026-11-16" / "usgs_20261116T120000Z.ndjson"
        self.assertEqual(len(raw.read_text(encoding="utf-8").splitlines()), 2)
        self.assertEqual(manifest["event_count"], 2)
        self.assertEqual(watermark.load(self.state), 3000)

    def test_second_run_asks_only_for_changes_since_the_watermark(self):
        run(self.config, fetch=FakeApi([event("a", int(NOW.timestamp() * 1000))]), now=NOW)
        api = FakeApi([])
        run(self.config, fetch=api, now=NOW + timedelta(hours=1))
        self.assertEqual(api.calls[0]["updatedafter"], usgs.to_iso(NOW - watermark.OVERLAP))

    def test_empty_run_writes_nothing_and_keeps_the_watermark(self):
        run(self.config, fetch=FakeApi([event("a", 5000)]), now=NOW)
        run(self.config, fetch=FakeApi([]), now=NOW + timedelta(hours=1))
        self.assertEqual(watermark.load(self.state), 5000)
        self.assertEqual(len(list((Path(self.tmp.name) / "landing").rglob("*.ndjson"))), 1)

    def test_failed_fetch_leaves_the_watermark_untouched(self):
        run(self.config, fetch=FakeApi([event("a", 5000)]), now=NOW)

        def broken(params):
            raise usgs.UsgsError("api down")

        with self.assertRaises(usgs.UsgsError):
            run(self.config, fetch=broken, now=NOW + timedelta(hours=1))
        self.assertEqual(watermark.load(self.state), 5000)


if __name__ == "__main__":
    unittest.main()
