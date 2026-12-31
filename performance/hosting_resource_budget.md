# Hosting Resource Budget — FadeHost Permanent Free Plan

Limits: 256 MB RAM, 3 GB disk, 24/7, 1 GB/day traffic, 3-day logs. Temporary trial is not used by design.

## Measured on local snapshot (~94% of history backfilled, 6,700+ series)
- Player profile: ~32 ms (Phase 5 measurement; Form adds ~250 ms on real data).
- Team profile: ~134 ms.
- Power rankings: ~85 ms.
- Statistics explorer: ~950 ms (deferred command).
- `team_form`: 10 ms; `h2h`: 7 ms; `agent_meta`: ~700 ms; `map_intelligence` overview 20 ms / detail 281 ms; `player_form`: 251 ms; report build: 53 ms.
- All are far below Discord's 3-second interaction window and use defer where needed.

## Phase 6 costs
- New tables are tiny (per-user rows: prefs, votes, predictions, recent views, analytics events).
- Analytics events grow with usage; admin analytics reads last 30 days. A cleanup can delete rows older than 90 days (planned).
- Cache hit/miss counters use two `settings` rows.
- Notifications: at most one DM per followed match per member; DB dedup row per send.
- No images stored, no new libraries, no extra processes.

## Priority
Commands/profile views > reminders/live poll > followed notifications/digest > historical backfill (unchanged 450 series / 240 s per 15-min cycle).
