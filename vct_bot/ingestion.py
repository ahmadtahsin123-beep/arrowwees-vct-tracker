"""Resumable historical VALORANT ingestion (Phase 5).

The engine has two independent steps, both saved in SQLite so they survive
restarts and redeploys:

1. Discovery: walk calendar-month partitions backwards from the current
   discovery window to `history_start` using GRID Central Data with cursor
   pagination. Every discovered series is stored in `matches` and queued in
   `series_ingest` with state DISCOVERED.
2. Fetch: request historical Series State for queued series, normalize it
   into `games` and `player_stats`, update `matches` and index `tournaments`,
   `teams`, `players` and `player_team_appearances`.

States: DISCOVERED -> QUEUED (optional) -> FETCHED -> NORMALIZED -> STORED ->
VALIDATED, or FAILED (retry with backoff) / UNSUPPORTED (GRID has no usable
state for this series).

The engine never posts to Discord and never creates reminders.
"""
from __future__ import annotations

import asyncio
import calendar
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from . import data_quality
from .competitions import CompetitionFilter, clean_event_name
from .config import Settings
from .database import Database
from .grid_client import GridAuthError, GridError
from .models import MatchRecord, iso, match_from_central_node, parse_dt, utc_now

logger = logging.getLogger(__name__)

# Retry delays for FAILED series (seconds): 1h, 6h, 24h, then 72h.
RETRY_DELAYS = (3600, 6 * 3600, 24 * 3600, 72 * 3600)
# Non-transient errors (for example GRID has no state for the series) are
# retried quickly and become UNSUPPORTED after 4 attempts.
PERMANENT_RETRY_SECONDS = 600
DEFAULT_FETCH_BUDGET = 450
DEFAULT_TIME_BUDGET = 480.0
DEFAULT_DISCOVER_PAGES = 36
# Transient GRID errors (rate limits, timeouts, 5xx) must not burn a series'
# retry attempts: put the series back in the queue with a short delay.
TRANSIENT_RETRY_SECONDS = 600
TRANSIENT_MARKERS = (
    "rate limit", "429", "connection error", "timeout", "timed out",
    "server error", "http 5", "temporarily", "try again",
)


def _month_start(dt: datetime) -> datetime:
    return datetime(dt.year, dt.month, 1, tzinfo=timezone.utc)


def _next_month(dt: datetime) -> datetime:
    if dt.month == 12:
        return datetime(dt.year + 1, 1, 1, tzinfo=timezone.utc)
    return datetime(dt.year, dt.month + 1, 1, tzinfo=timezone.utc)


class HistoryBackfill:
    def __init__(self, db: Database, grid: Any, settings: Settings, competition_filter: CompetitionFilter):
        self.db = db
        self.grid = grid
        self.settings = settings
        self.filter = competition_filter
        self.pump_active = False
        self._discover_lock = asyncio.Lock()
        self._fetch_lock = asyncio.Lock()

    # ---- settings helpers -------------------------------------------------
    @property
    def paused(self) -> bool:
        return bool(self.db.get_setting("history_paused", False))

    def _start_dt(self) -> datetime | None:
        raw = (self.settings.history_start or "").strip()
        if not raw:
            return None
        try:
            dt = datetime.fromisoformat(raw)
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt

    def ensure_partitions(self, now: datetime | None = None) -> int:
        start = self._start_dt()
        if start is None:
            return 0
        now = now or utc_now()
        created = 0
        cursor = _month_start(start)
        end = _next_month(now)
        while cursor < end:
            nxt = _next_month(cursor)
            pid = cursor.strftime("%Y-%m")
            if self.db.get_partition(pid) is None:
                self.db.insert_partition_if_missing(pid, iso(cursor) or "", iso(nxt) or "")
                created += 1
            cursor = nxt
        return created

    # ---- discovery --------------------------------------------------------
    async def _discover(self, title_id: str, *, max_pages: int, now: datetime) -> tuple[int, int]:
        pages_done = 0
        found_total = 0
        while pages_done < max_pages:
            pending = self.db.list_partitions(("PENDING", "DISCOVERING"))
            if not pending:
                break
            part = pending[0]
            start = parse_dt(part["start_at"])
            end = parse_dt(part["end_at"])
            if not start or not end:
                self.db.update_partition(part["id"], status="FAILED", last_error="bad partition dates")
                continue
            try:
                page, info, warnings = await self.grid.discover_series_page(
                    start=start, end=end, title_id=title_id, after=part.get("cursor") or None
                )
            except GridAuthError:
                raise
            except Exception as exc:
                self.db.update_partition(part["id"], status="PENDING", last_error=f"{type(exc).__name__}: {exc}"[:300])
                logger.warning("History discovery failed for %s: %s", part["id"], exc)
                break
            new_count = 0
            for candidate in page:
                cls = self.filter.classify(candidate.tournament_name, candidate.title_name)
                # Historical collection accepts every VALORANT competition;
                # only an explicit admin block removes an event.
                if not cls.approved:
                    continue
                candidate.region = cls.region
                candidate.taxonomy = cls.taxonomy
                candidate.event_name = clean_event_name(candidate.tournament_name, candidate.event_name)
                existing = self.db.get_match_row(candidate.id)
                if existing is None:
                    self.db.insert_match(candidate, region=cls.region, taxonomy=cls.taxonomy, live_feed=0)
                    new_count += 1
                if self.db.get_series_ingest(candidate.id) is None:
                    stored_done = bool(
                        existing
                        and existing.get("status") == "finished"
                        and existing.get("last_success_at")
                    )
                    if stored_done:
                        self.db.upsert_series_ingest(
                            candidate.id, "VALIDATED",
                            data_version=existing.get("data_version"),
                        )
                    else:
                        self.db.upsert_series_ingest(candidate.id, "DISCOVERED")
            has_next = bool(info.get("has_next"))
            pages_done += 1
            found_total += len(page)
            updates: dict[str, Any] = {
                "cursor": info.get("end_cursor") if has_next else None,
                "pages": int(part.get("pages") or 0) + 1,
                "discovered": int(part.get("discovered") or 0) + new_count,
                "total_count": info.get("total_count"),
                "last_error": ("; ".join(warnings))[:300] if warnings else None,
                "status": "DISCOVERING" if has_next else "DISCOVERED",
            }
            self.db.update_partition(part["id"], **updates)
            self._update_cursor()
            if has_next:
                # One page per call keeps memory small; continue with the same
                # partition in the next loop until the page budget is used.
                continue
        return pages_done, found_total

    def _update_cursor(self) -> None:
        """history_cursor = start of the oldest partition whose discovery is
        not finished. When all partitions are discovered it equals start."""
        start = self._start_dt()
        if start is None:
            return
        unfinished = self.db.list_partitions(("PENDING", "DISCOVERING"))
        cursor = parse_dt(unfinished[0]["start_at"]) if unfinished else start
        if cursor:
            self.db.set_setting("history_cursor", iso(cursor))

    # ---- state fetch ------------------------------------------------------
    async def _get_state(self, series_id: str, scheduled_at: datetime | None) -> Any:
        try:
            return await self.grid.get_series_state(series_id, scheduled_at=scheduled_at)
        except TypeError:
            # Test doubles and old clients do not accept scheduled_at.
            return await self.grid.get_series_state(series_id)

    async def _fetch_one(self, row: dict[str, Any], now: datetime) -> str:
        series_id = str(row["id"])
        scheduled = parse_dt(row.get("scheduled_at"))
        try:
            state = await self._get_state(series_id, scheduled)
        except GridAuthError:
            raise
        except Exception as exc:
            message = f"{type(exc).__name__}: {exc}"
            lowered = message.lower()
            if any(marker in lowered for marker in TRANSIENT_MARKERS):
                # Rate limit / network / server error: requeue soon without
                # using up attempts, so hundreds of series do not get stuck
                # on a long FAILED backoff.
                self.db.upsert_series_ingest(
                    series_id, "DISCOVERED", error=message,
                    next_retry_at=now + timedelta(seconds=TRANSIENT_RETRY_SECONDS),
                )
                return "RETRY"
            attempts = int(row.get("ingest_attempts") or 0) + 1
            delay = min(RETRY_DELAYS[min(attempts - 1, len(RETRY_DELAYS) - 1)], PERMANENT_RETRY_SECONDS)
            if attempts >= len(RETRY_DELAYS):
                # GRID gave no usable state after every retry. Keep it out of
                # the pending count so the queue can finish.
                self.db.upsert_series_ingest(
                    series_id, "UNSUPPORTED",
                    error=f"GRID state unavailable after {attempts} tries: {message}"[:400],
                    increment_attempts=True,
                )
                return "UNSUPPORTED"
            self.db.upsert_series_ingest(
                series_id, "FAILED", error=message,
                next_retry_at=now + timedelta(seconds=delay), increment_attempts=True,
            )
            return "FAILED"

        version = state.data_version
        if not state.games or not state.teams:
            self.db.upsert_series_ingest(
                series_id, "UNSUPPORTED", error="GRID has no map/team state for this series",
                data_version=version, increment_attempts=True,
            )
            return "UNSUPPORTED"

        finished_at = state.updated_at or scheduled or now
        winner_id = state.winner_team_id
        t1, t2 = state.team1, state.team2
        fields: dict[str, Any] = {
            "status": "finished" if state.finished else "postponed",
            "finished_at": finished_at,
            "last_success_at": now,
            "last_fetch_at": now,
            "series_duration_seconds": state.duration_seconds,
            "data_version": version,
            "stale": 0,
        }
        if t1 and t2:
            fields.update(
                series1=t1.score, series2=t2.score, winner_team_id=winner_id,
                team1_name=t1.name if t1.name and t1.name != "TBD" else row.get("team1_name"),
                team2_name=t2.name if t2.name and t2.name != "TBD" else row.get("team2_name"),
            )
        self.db.save_series_state(state)
        self.db.update_match(series_id, **fields)
        self.db.index_match_entities(series_id)
        has_players = bool(t1 and t2 and t1.score + t2.score >= 0 and any(g.players for g in state.games))
        if not state.finished:
            self.db.upsert_series_ingest(
                series_id, "UNSUPPORTED", error="GRID series state is not finished",
                data_version=version, increment_attempts=True,
            )
            return "UNSUPPORTED"
        self.db.upsert_series_ingest(
            series_id, "VALIDATED" if has_players else "STORED",
            data_version=version, increment_attempts=True,
        )
        return "VALIDATED" if has_players else "STORED"

    async def _fetch(self, now: datetime, *, budget: int, time_budget: float) -> dict[str, int]:
        started = time.monotonic()
        result = {"tried": 0, "validated": 0, "failed": 0, "unsupported": 0, "requeued": 0}
        candidates = self.db.list_ingest_candidates(now=now, limit=budget)
        for row in candidates:
            if time.monotonic() - started >= time_budget:
                break
            result["tried"] += 1
            try:
                outcome = await self._fetch_one(row, now)
            except GridAuthError:
                logger.warning("History fetch stopped: GRID authentication failed")
                break
            except Exception as exc:  # never crash the loop
                logger.warning("History fetch error for %s: %s", row.get("id"), exc)
                outcome = "FAILED"
            if outcome == "VALIDATED":
                result["validated"] += 1
            elif outcome == "STORED":
                result["validated"] += 1
            elif outcome == "UNSUPPORTED":
                result["unsupported"] += 1
            elif outcome == "RETRY":
                result["requeued"] += 1
            else:
                result["failed"] += 1
            if result["tried"] % 25 == 0:
                # Keep normal bot work responsive (single event loop).
                import asyncio
                await asyncio.sleep(0)
        return result

    # ---- continuous pump helpers -----------------------------------------
    async def pump_discover(self, title_id: str | None = None) -> dict[str, int]:
        """Fetch at most 2 Central discovery pages. Used by the bot's
        background pump so discovery runs at the GRID rate limit instead of
        waiting for the 15-minute sync tick."""
        out = {"pages": 0, "found": 0}
        if self.grid is None or self.paused or self._start_dt() is None:
            return out
        now = utc_now()
        self.ensure_partitions(now)
        async with self._discover_lock:
            if not self.db.list_partitions(("PENDING", "DISCOVERING")):
                return out
            tid = title_id or await self.grid.find_valorant_title_id()
            pages, found = await self._discover(tid, max_pages=2, now=now)
            self._update_cursor()
            out.update(pages=pages, found=found)
        return out

    async def pump_fetch(self, *, budget: int = 80, time_budget: float = 25.0) -> dict[str, int]:
        """Fetch a small batch of Series State rows. Shares the fetch lock
        with run_cycle so no series is fetched twice at the same time."""
        empty = {"tried": 0, "validated": 0, "failed": 0, "unsupported": 0, "requeued": 0}
        if self.grid is None or self.paused or self._start_dt() is None:
            return empty
        async with self._fetch_lock:
            return await self._fetch(utc_now(), budget=budget, time_budget=time_budget)

    # ---- cycle ------------------------------------------------------------
    async def run_cycle(
        self,
        now: datetime | None = None,
        *,
        title_id: str | None = None,
        series_budget: int = DEFAULT_FETCH_BUDGET,
        time_budget: float = DEFAULT_TIME_BUDGET,
        discover_pages: int = DEFAULT_DISCOVER_PAGES,
    ) -> dict[str, Any]:
        now = now or utc_now()
        summary: dict[str, Any] = {
            "ok": False, "paused": self.paused, "pages": 0, "found": 0,
            "tried": 0, "validated": 0, "failed": 0, "unsupported": 0,
            "requeued": 0, "note": None, "error": None,
        }
        if self.grid is None:
            summary["error"] = "GRID_API_KEY is not configured"
            return summary
        if self._start_dt() is None:
            summary["note"] = "history backfill is disabled"
            return summary
        self.ensure_partitions(now)
        if self.paused:
            summary["note"] = "paused"
            return summary
        try:
            title = title_id or await self.grid.find_valorant_title_id()
            async with self._discover_lock:
                pages, found = await self._discover(title, max_pages=discover_pages, now=now)
            async with self._fetch_lock:
                fetched = await self._fetch(now, budget=series_budget, time_budget=time_budget)
            summary.update(pages=pages, found=found, **fetched, ok=True)
            self.db.set_setting("history_last_run", iso(now))
            self._update_cursor()
            pending = self.db.list_partitions(("PENDING", "DISCOVERING"))
            if pending:
                p = pending[0]
                summary["note"] = (
                    f"discover {p['id']} page={int(p.get('pages') or 0) + 1} found={p.get('discovered') or 0}; "
                    f"fetch tried={fetched['tried']} validated={fetched['validated']} "
                    f"failed={fetched['failed']} unsupported={fetched['unsupported']} "
                    f"requeued={fetched['requeued']}"
                )
            else:
                summary["note"] = (
                    f"discovery done; fetch tried={fetched['tried']} validated={fetched['validated']} "
                    f"failed={fetched['failed']} unsupported={fetched['unsupported']} "
                    f"requeued={fetched['requeued']}"
                )
        except GridAuthError as exc:
            summary["error"] = str(exc)
            self.db.set_setting("history_paused", True)
            summary["note"] = "paused after GRID authentication error"
        except Exception as exc:
            summary["error"] = f"{type(exc).__name__}: {exc}"
            logger.exception("History cycle failed")
        return summary

    # ---- admin controls ---------------------------------------------------
    def start(self) -> None:
        self.db.set_setting("history_paused", False)

    def pause(self) -> None:
        self.db.set_setting("history_paused", True)

    def resume(self) -> None:
        self.db.set_setting("history_paused", False)

    def retry_failed(self, series_id: str | None = None) -> int:
        if series_id:
            self.db._execute(
                "UPDATE series_ingest SET state='DISCOVERED', next_retry_at=NULL, updated_at=? "
                "WHERE series_id=? AND state IN ('FAILED','UNSUPPORTED')",
                (iso(utc_now()), str(series_id)),
            )
            return 1
        cur = self.db._execute(
            "UPDATE series_ingest SET state='DISCOVERED', next_retry_at=NULL, updated_at=? WHERE state='FAILED'",
            (iso(utc_now()),),
        )
        return int(cur.rowcount or 0)

    # ---- reporting --------------------------------------------------------
    def coverage_summary(self) -> dict[str, Any]:
        counts = self.db.ingest_state_counts()
        done = counts.get("VALIDATED", 0) + counts.get("STORED", 0)
        failed = counts.get("FAILED", 0)
        unsupported = counts.get("UNSUPPORTED", 0)
        queued = counts.get("DISCOVERED", 0) + counts.get("QUEUED", 0)
        total = done + failed + unsupported + queued
        partitions = self.db.list_partitions()
        discovery_done = bool(partitions) and all(p["status"] == "DISCOVERED" for p in partitions)
        # complete = discovery finished and nothing is waiting for a state fetch.
        complete = (discovery_done or not partitions) and queued == 0 and failed == 0
        coverage_pct = round((done / total) * 100, 1) if total else 0.0
        # Processed = stored or tried with no usable GRID state (final).
        processed = done + unsupported
        processed_pct = round((processed / total) * 100, 1) if total else 0.0
        period = self.db._fetchone(
            "SELECT MIN(scheduled_at) AS first, MAX(scheduled_at) AS last FROM matches WHERE status='finished'"
        ) or {}
        match_count = self.db._fetchone("SELECT COUNT(*) AS n FROM matches WHERE status='finished'")["n"]
        map_count = self.db._fetchone(
            "SELECT COUNT(*) AS n FROM games g JOIN matches m ON m.id=g.match_id WHERE m.status='finished'"
        )["n"]
        appearance_count = self.db._fetchone(
            "SELECT COUNT(*) AS n FROM player_stats p JOIN matches m ON m.id=p.match_id WHERE m.status='finished'"
        )["n"]
        return {
            "states": counts,
            "total": total,
            "done": done,
            "failed": failed,
            "unsupported": unsupported,
            "queued": queued,
            "coverage_percent": coverage_pct,
            "processed": int(processed),
            "processed_percent": processed_pct,
            "complete": complete,
            "discovery_done": discovery_done,
            "partitions_total": len(partitions),
            "partitions_done": sum(1 for p in partitions if p["status"] == "DISCOVERED"),
            "period_start": str(period.get("first") or "")[:10] or None,
            "period_end": str(period.get("last") or "")[:10] or None,
            "matches": int(match_count or 0),
            "maps": int(map_count or 0),
            "player_appearances": int(appearance_count or 0),
            "last_sync": self.db.get_setting("history_last_run"),
            "paused": self.paused,
            "db_bytes": self.db.database_size_bytes(),
        }

    def quality_report(self) -> dict[str, Any]:
        """Read-only data quality check for admin reports."""
        return data_quality.check(self.db)

    def coverage_by_year(self) -> list[dict[str, Any]]:
        rows = self.db._fetchall(
            """
            SELECT substr(m.scheduled_at,1,4) AS year,
                   COUNT(*) AS discovered,
                   SUM(CASE WHEN s.state IN ('VALIDATED','STORED') THEN 1 ELSE 0 END) AS fetched,
                   SUM(CASE WHEN s.state='FAILED' THEN 1 ELSE 0 END) AS failed,
                   SUM(CASE WHEN s.state='UNSUPPORTED' THEN 1 ELSE 0 END) AS unsupported,
                   SUM(CASE WHEN s.state IN ('DISCOVERED','QUEUED') OR s.state IS NULL THEN 1 ELSE 0 END) AS queued
            FROM matches m LEFT JOIN series_ingest s ON s.series_id=m.id
            GROUP BY year ORDER BY year
            """
        )
        out = []
        for r in rows:
            year = r["year"]
            maps = self.db._fetchone(
                "SELECT COUNT(*) AS n FROM games g JOIN matches m ON m.id=g.match_id WHERE substr(m.scheduled_at,1,4)=?",
                (year,),
            )["n"]
            apps = self.db._fetchone(
                "SELECT COUNT(*) AS n FROM player_stats p JOIN matches m ON m.id=p.match_id WHERE substr(m.scheduled_at,1,4)=?",
                (year,),
            )["n"]
            teams = self.db._fetchone(
                "SELECT COUNT(DISTINCT t) AS n FROM (SELECT team1_id AS t FROM matches WHERE substr(scheduled_at,1,4)=? UNION SELECT team2_id FROM matches WHERE substr(scheduled_at,1,4)=?)",
                (year, year),
            )["n"]
            tournaments = self.db._fetchone(
                "SELECT COUNT(DISTINCT COALESCE(NULLIF(tournament_id,''), tournament_name)) AS n FROM matches WHERE substr(scheduled_at,1,4)=?",
                (year,),
            )["n"]
            regions = self.db._fetchone(
                "SELECT COUNT(DISTINCT region) AS n FROM matches WHERE substr(scheduled_at,1,4)=? AND region != 'Unknown'",
                (year,),
            )["n"]
            discovered = int(r["discovered"] or 0)
            fetched = int(r["fetched"] or 0)
            unsupported = int(r["unsupported"] or 0)
            out.append({
                "year": year, "discovered": discovered, "fetched": fetched,
                "failed": int(r["failed"] or 0), "unsupported": unsupported,
                "queued": int(r["queued"] or 0), "maps": int(maps or 0),
                "appearances": int(apps or 0), "teams": int(teams or 0),
                "tournaments": int(tournaments or 0), "regions": int(regions or 0),
                "coverage": round(fetched / discovered * 100, 1) if discovered else 0.0,
                "processed": round((fetched + unsupported) / discovered * 100, 1) if discovered else 0.0,
            })
        return out

    def status(self) -> dict[str, Any]:
        summary = self.coverage_summary()
        parts = self.db.list_partitions()
        pending = [p for p in parts if p["status"] in ("PENDING", "DISCOVERING")]
        summary["partitions"] = parts
        summary["current_partition"] = pending[0]["id"] if pending else None
        summary["rate_limits"] = {
            "central_per_minute": 19, "series_state_per_minute": 150,
            "series_state_per_series_per_minute": 6,
        }
        # Estimate remaining time from the configured cycle budget (2 cycles/hour
        # at 15-minute discovery, capped by the per-cycle series budget).
        remaining = int(summary["queued"]) + int(summary["failed"])
        cycles = (remaining + DEFAULT_FETCH_BUDGET - 1) // DEFAULT_FETCH_BUDGET if remaining else 0
        discovery_left = len(pending) * 2
        summary["estimated_cycles_remaining"] = max(cycles, discovery_left)
        return summary
