from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from vct_bot.competitions import CompetitionFilter
from vct_bot.config import Settings
from vct_bot.database import Database
from vct_bot.ingestion import HistoryBackfill
from vct_bot.platform import PlatformService


class _RateLimitedGrid:
    async def get_series_state(self, series_id, *, scheduled_at=None):
        raise RuntimeError("GRID rate limit (HTTP 429); backing off")


class _MissingStateGrid:
    async def get_series_state(self, series_id, *, scheduled_at=None):
        raise RuntimeError("ValueError: seriesState missing")


class BackfillCompletionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "backfill.sqlite3"
        self.db = Database(self.db_path)
        self.settings = Settings(guild_id=1, db_path=self.db_path, history_start="2024-06-01")
        self.now = datetime(2026, 12, 31, 20, 0, tzinfo=timezone.utc)
        self.filter = CompetitionFilter()

    async def asyncTearDown(self):
        self.db.close()
        self.tmp.cleanup()

    async def test_rate_limit_requeues_without_using_attempts(self):
        self.db.upsert_series_ingest("s1", "DISCOVERED")
        backfill = HistoryBackfill(self.db, _RateLimitedGrid(), self.settings, self.filter)
        outcome = await backfill._fetch_one(
            {"id": "s1", "scheduled_at": None, "ingest_attempts": 0}, self.now
        )
        self.assertEqual(outcome, "RETRY")
        row = self.db.get_series_ingest("s1")
        self.assertEqual(row["state"], "DISCOVERED")
        self.assertEqual(int(row["attempts"]), 0)
        self.assertIsNotNone(row["next_retry_at"])

    async def test_permanent_failure_retries_after_ten_minutes(self):
        self.db.upsert_series_ingest("s3", "DISCOVERED")
        backfill = HistoryBackfill(self.db, _MissingStateGrid(), self.settings, self.filter)
        outcome = await backfill._fetch_one(
            {"id": "s3", "scheduled_at": None, "ingest_attempts": 0}, self.now
        )
        self.assertEqual(outcome, "FAILED")
        row = self.db.get_series_ingest("s3")
        self.assertEqual(row["state"], "FAILED")
        self.assertTrue(str(row["next_retry_at"]).startswith("2026-12-31T20:10"))

    async def test_permanent_failure_becomes_unsupported_after_last_retry(self):
        self.db.upsert_series_ingest("s2", "FAILED", increment_attempts=True)
        backfill = HistoryBackfill(self.db, _MissingStateGrid(), self.settings, self.filter)
        outcome = await backfill._fetch_one(
            {"id": "s2", "scheduled_at": None, "ingest_attempts": 3}, self.now
        )
        self.assertEqual(outcome, "UNSUPPORTED")
        self.assertEqual(self.db.get_series_ingest("s2")["state"], "UNSUPPORTED")

    async def test_processed_percent_reaches_100_when_only_unsupported_remains(self):
        backfill = HistoryBackfill(self.db, None, self.settings, self.filter)
        for sid in ("a", "b", "c"):
            self.db.upsert_series_ingest(sid, "VALIDATED")
        self.db.upsert_series_ingest("d", "UNSUPPORTED")
        summary = backfill.coverage_summary()
        self.assertEqual(summary["coverage_percent"], 75.0)
        self.assertEqual(summary["processed_percent"], 100.0)
        self.assertTrue(summary["complete"])
        platform = PlatformService(self.db, None, self.settings, self.filter)
        note = platform.sample_note()
        self.assertIn("CAREER DATA COVERAGE", note)
        self.assertNotIn("currently incomplete", note.lower())
        self.assertIn("no usable series state for 1 series", note)
        self.assertIn("All series processed: 100.0%", note)

    async def test_sample_note_still_reports_real_pending_work(self):
        self.db.upsert_series_ingest("a", "VALIDATED")
        self.db.upsert_series_ingest("b", "DISCOVERED")
        platform = PlatformService(self.db, None, self.settings, self.filter)
        note = platform.sample_note()
        self.assertIn("HISTORICAL DATA COVERAGE (INCOMPLETE)", note)
        self.assertIn("Historical data currently incomplete", note)
        self.assertIn("1 queued", note)


if __name__ == "__main__":
    unittest.main()
