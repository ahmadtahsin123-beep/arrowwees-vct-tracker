# Schema Reference (Phase 5)

Source of truth: `vct_bot/database.py` (`SCHEMA`, `_migrate`). SQLite, WAL.
Only normalized data is stored.

## Live/legacy tables

- `settings(key PK, value, updated_at)` — runtime config, cursors, flags
  (`history_cursor`, `backfill_paused`, alerts config, ...).
- `matches` — one row per GRID series:
  `id PK` (GRID series ID), `event_id`, `tournament_id`, `tournament_name`,
  `event_name`, `title_name`, `region`, `taxonomy`, `scheduled_at`,
  `season`, `stage`, format fields, `team1_*` / `team2_*`
  (`id,name,short,logo`), `status` (upcoming|live|finished|postponed|
  cancelled), `series1`, `series2`, `current_map*`, `winner_team_id`,
  `stream_url`, `vlr_url`, `vlr_verified`, `channel_id`, `message_id`,
  `reminder_sent_at`, `data_updated_at`, `last_success_at`, `last_fetch_at`,
  `stale`, `render_hash`, `missing_syncs`, `live_started_at`, `finished_at`,
  `series_duration_seconds`, `data_version`, `ingest_state`, `source`,
  `live_feed` (1 = major live feed), `created_at`, `updated_at`.
- `reminders` — PK `match_id` FK; exactly-once reminder state.
- `games` — PK `(match_id, game_number)`; `game_id`, `map_name`,
  scores, `winner_team_id`, started/finished, `duration_seconds`,
  economy columns (`team1/2_money`, `loadout`, `networth`), `updated_at`.
- `player_stats` — PK `(match_id, game_number, player_id)`; `name`,
  `team_id`, `team_name`, `agent`, `kills`, `deaths`, `assists`,
  `headshots`, `damage_dealt`, `damage_taken`, `first_kill`,
  `rounds_played`, `net_worth`, `updated_at`.
- `favorites`, `cache_entries` (TTL, max 300), `delivery_log`, `ingest_runs`.

## Historical entity tables (Phase 5)

- `tournaments(id PK, name, short_name, category, tier, region, season,
  start_date, end_date, parent_id, matches, updated_at)` — GRID tournament
  ID; tier/category from classification.
- `teams(id PK, name, short_name, region, logo_url, first_seen, last_seen,
  updated_at)` — GRID team ID is identity; name changes update the row,
  never split a team.
- `players(id PK, nickname, current_team_id, current_team_name, first_seen,
  last_seen, updated_at)` — GRID player ID; nickname updated to latest seen;
  no invented real names/ages/nationalities/photos.
- `player_team_appearances(player_id, team_id, match_id, team_name,
  scheduled_at, PK(player_id, team_id, match_id))` — observed appearance in
  a stored match (not an official roster claim).
- `series_ingest(series_id PK, state, attempts, last_error, next_retry_at,
  data_version, discovered_at, fetched_at, stored_at, validated_at,
  updated_at)` — state machine: DISCOVERED → QUEUED → FETCHED → NORMALIZED →
  VALIDATED; FAILED; UNSUPPORTED.
- `history_partitions(id PK = 'YYYY-MM', start_at, end_at, cursor, pages,
  discovered, total_count, status, last_error, updated_at)`.

## View and indexes

- View `player_team_history(player_id, team_id, team_name, matches,
  first_match_at, last_match_at)`.
- Indexes: `matches(scheduled_at)`, `matches(status, scheduled_at)`,
  `matches(team1_id)`, `matches(team2_id)`, `matches(event_name)`,
  `games(match_id)`, `games(game_id)`, `player_stats(player_id)`,
  `player_stats(name)`, `player_stats(match_id)`, `player_stats(team_id)`,
  `series_ingest(state, next_retry_at)`,
  `player_team_appearances(player_id)`, `player_team_appearances(team_id)`.
