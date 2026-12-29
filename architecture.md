# Architecture

## Status

- **Bot application architecture:** COMPLETED WITH FIXTURE TESTS.
- **Live deployment:** BLOCKED BY API ACCESS AND HOSTING.
- **Channel and roles:** COMPLETED AND APPLIED.

## Components

1. **GRID Open Access connector** — `vct_bot/grid_client.py`, `vct_bot/queries.py`
   - Central Data Feed (`https://api-op.grid.gg/central-data/graphql`) for titles and scheduled series.
   - Series State API (`https://api-op.grid.gg/live-data-feed/series-state/graphql`) for live and final state.
   - API key in `x-api-key` header, read from `GRID_API_KEY`.
   - Rate limiting: Central requests spaced 3.1 seconds apart (under 20/min); Series State spaced 10.1 seconds per series (under 6/min); overall Series State spacing 0.35 seconds. Retry with backoff for 5xx, connection errors and HTTP 429.
2. **Competition filter** — `vct_bot/competitions.py`, `config/competitions.json`
   - Metadata-based official VCT filter for the 2027 season and earlier formats.
   - Editable allow/block lists through admin commands. No hardcoded GRID tournament IDs.
3. **Tournament scheduler / discovery** — `VCTService.sync_schedule()`
   - Fetches scheduled series for the VALORANT title over a rolling 10-day window.
   - Keeps only approved major VCT competitions.
   - Inserts new matches and updates schedule, teams, format and stream URL on later syncs.
   - Detects schedule changes and resets reminders; cancels a match after two complete syncs without it.
4. **Match-state tracker** — `VCTService.poll_match()` / `poll_active()`
   - Polls Series State for live matches and matches near their start time.
   - Updates one persistent Discord message per match.
   - Handles live, finished, postponed, stale-data and recovery states.
5. **Notification scheduler** — `VCTService.send_due_reminders()`
   - Stores one reminder row per match with `due_at = scheduled_at - 15 minutes`.
   - Sends once per schedule; skips reminders if kickoff has passed or the match is no longer upcoming.
6. **Discord message manager / bot interface** — `vct_bot/bot.py`, `vct_bot/render.py`
   - Slash command group `/vct` with member and administrator subcommands.
   - Persistent main-card buttons, ephemeral interactive scorecards, map selector, alert role panel.
   - Official stream buttons and admin-verified VLR link buttons.
7. **Persistent database** — `vct_bot/database.py`
   - SQLite in WAL mode at `data/vct_tracker.sqlite3` (path configurable).
   - Matches, games, player statistics, reminders, delivery log, ingest runs, settings.
8. **Health and logs** — `VCTBot` loops, `/vct status`, structured JSON log lines.

## Data flow

```text
GRID Central Data ──> discovery ──> competition filter ──> matches + reminder row
                                                                │
GRID Series State ──> poll active matches ──> SQLite ──> render card ──> edit one Discord message
                                                     │
                                                     └──> /vct commands + ephemeral scorecards
```

The database is the source of truth for Discord message IDs, scores, map data,
player stats, reminder status and verification flags. A completed match stays
in SQLite and keeps its Discord message and scorecard.

## Design choices

- **SQLite:** suitable for one small server and a small number of concurrent
  matches. PostgreSQL is not needed unless the bot grows to many guilds or
  high-volume polling. See `database_schema.md`.
- **Polling instead of WebSocket Loopfeed:** polling fits Open Access rate
  limits and is simple to retry. The bot does not claim zero delay. Riot/GRID
  Open Access data is about five minutes delayed.
- **No VLR scraping:** VLR is only used through an admin-verified exact link.
  There is no HTTP request to VLR in the code.
- **One message per match:** card edits are skipped when the rendered content
  hash does not change. Discord's API rate limits are respected by polling once
  per minute and by edit deduplication.
- **No admin bypass:** admin commands require Discord `Manage Server` or
  `Administrator` permission.
