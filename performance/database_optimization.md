# Database Optimization

- Single SQLite DB in WAL mode; Phase 6 adds only small tables and no destructive change:
  `user_prefs`, `pickem_predictions`, `pickem_champion`, `match_votes`, `analytics_events` (indexed by kind/created_at), `user_recent`, `notifications_sent`.
- All indexes planned for hot queries: analytics events by kind/time, plus existing indexes on `player_stats`, `games`, `matches`.
- Query patterns are SQL aggregates with `GROUP BY`; no full-table Python loads for new features except small per-team H2H/team-form loops over that team's matches.
- `map_intelligence` and `agent_meta` scan `player_stats`/`games` joins; measured under 1 s on ~6,700 series. If histories exceed expectations, add a per-map aggregate table incrementally.
- Incident found during real-data validation: mixed-case map names caused duplicate map rows; fixed by grouping on `lower(map_name)` and outputting title case. Agent win-rate denominator fixed to player-pick rows (was map count, inflated by mirrored picks).
- Backfill process untouched; it continues writing to the same DB while these reads run.
