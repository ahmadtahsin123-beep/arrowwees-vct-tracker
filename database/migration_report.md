# Migration Report — Phase 5

Generated: 2026-12-31 18:18 UTC.

## Changes are additive and idempotent

- `Database.__init__` runs `CREATE TABLE IF NOT EXISTS` for new tables and `_migrate()` adds missing columns with `ALTER TABLE ... ADD COLUMN`.
- Existing tables/columns (`matches`, `games`, `player_stats`, `reminders`, ...) keep their keys; existing production rows are not deleted or rewritten during migration.
- Existing `matches` rows get `live_feed=1` default, so current live-feed rows stay visible.

## Added columns to `matches`

`tournament_id`, `season`, `stage`, `data_version`, `ingest_state`, `source`, `live_feed`.

## Added tables

`tournaments`, `teams`, `players`, `player_team_appearances`, `series_ingest`, `history_partitions` (plus view `player_team_history` and indexes).

## Migration validation on the full-history test DB

- Schema initialised from scratch and all rows inserted: matches 7,225, games 16,272, player_stats 163,173.
- Restore verification: **PASSED** with identical counts.
- No duplicate series/maps/player rows found (see `data_quality_report.md`).

## Rollback

- Old code can still read a migrated DB because additions are nullable/defaulted.
- Application rollback = FadeHost deploy rollback; data rollback = restore newest backup with `python -m vct_bot.backup restore FILE --db data/vct_tracker.sqlite3`.
