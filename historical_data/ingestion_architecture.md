# Historical Ingestion Architecture (Phase 5)

Code: `vct_bot/ingestion.py` (`HistoryBackfill`), `vct_bot/grid_client.py`,
`vct_bot/database.py`, `vct_bot/service.py`, `vct_bot/bot.py`.

## Two separate systems

- **System A — Historical ingestion** (`HistoryBackfill`): all VALORANT
  competitions returned by GRID Central Data, lower tiers included. Rows
  inserted from history get `matches.live_feed = 0`.
- **System B — Live Discord feed** (`VCTService.sync_schedule`,
  `poll_active`, reminders, dashboard): only major events
  (`CompetitionFilter.is_major`: Kickoff, Stage 1/2, Cup 1/2, Masters,
  Champions, VCT). Rows with `live_feed = 0` never post cards, never create
  reminders, and do not appear in the dashboard's upcoming/recent lists.
  Finished non-major rows are still synced silently so search/profile/event
  pages work.

## Monthly partitions and resumable discovery

1. `history_partitions` holds one row per month from `VCT_HISTORY_START`
   (default 2022-05-01) to the current month.
2. Partitions are processed oldest first, so `history_cursor` always means
   "loaded back to this date".
3. Each `run_cycle()` runs a discovery budget (default 4 Central pages,
   ~50 series per page) and a fetch budget (default 450 series / 240 s).
   Transient GRID errors (429, rate limit, timeout, 5xx) requeue the series
   after 10 minutes without using retry attempts; permanent errors become
   UNSUPPORTED after 4 attempts.
4. Each partition stores `cursor` (`endCursor`), `pages`, `discovered`,
   `totalCount`, `status` (`PENDING` / `DISCOVERED`).
5. If a cursor is rejected (expired/invalid), the partition restarts from
   page 1; `INSERT OR IGNORE` on stable IDs prevents duplicates.
6. Overlapping month boundaries: each partition uses
   `[start, next_month_start)` and de-duplicates by GRID series ID.

## Series processing pipeline

States in `series_ingest.state`:

`DISCOVERED → QUEUED → FETCHED → NORMALIZED → VALIDATED` (success),
`FAILED` (retryable error), `UNSUPPORTED` (cannot be processed).

For each candidate series:

1. Insert/update `matches` row from Central Data (`live_feed=0`).
2. Fetch Series State with the version-aware query.
3. Parse with `state_from_grid()` (tolerates legacy missing fields).
4. `Database.save_series_state()` in one batched transaction: match state,
   games, player_stats, tournament, teams, players, appearances, indexes.
5. Mark `VALIDATED`; record `data_version`, timestamps.

A series counts in profiles only after `VALIDATED` and successful storage.
Errors are recorded in `last_error`; retry backoff is 1 h, 6 h, 24 h, then
72 h. `seriesState missing` stays `FAILED` (counted as state unavailable).

## Idempotency

Unique keys: matches `id` (GRID series ID); games `(match_id, game_number)`;
player_stats `(match_id, game_number, player_id)`; teams/players/tournaments
GRID IDs; appearances `(player_id, team_id, match_id)`; series_ingest
`series_id`. Re-running never multiplies stats. VALIDATED series are never
fetched again.

## Admin controls (`/vct admin ...`, Manage Server only)

- `backfill status` — discovered, fetched, pending, failed, successful,
  current partition, estimated remaining time, API limits, DB size.
- `backfill start` / `pause` / `resume` — persisted in `settings.backfill_paused`.
- `backfill retry [series_id]` — clears retry time / resets state to
  DISCOVERED for one series or all FAILED (next_retry_at cleared).
- `backfill coverage` — coverage percentages by state and by year.

A single `HistoryBackfill` runs inside the bot; a pause flag is stored in DB
so a restart resumes automatically. No concurrent workers are created.

## Incremental synchronization

- Every discovery cycle (default 15 min) still runs the normal window
  discovery (back/future days from env) for the live feed.
- Past-due approved matches in the window are silently polled (80/cycle), so
  new completions (including lower-tier events) enter the DB without cards.
- History partitions are only used for the bulk backfill; after they are
  `DISCOVERED` and no candidates remain, the same code is a no-op.
- Re-running `/backfill start` after completion only fills new
  series/retries failures; it never refetches VALIDATED rows.

## Priority and resource limits

Per 15-minute cycle: history discovery ≈ 13–20 s, fetch ≤ 140 s.
All DB work is batched; SQLite operations run in the event loop but each
Series State write is one transaction. `asyncio.sleep(0)` yields every 25
requests. The poll loop (60 s), reminders and commands always run between
awaits. See `database/free_tier_resource_budget.md`.
