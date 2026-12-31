# ArrowWee's VCT Tracker 2.0

Interactive VALORANT esports platform inside Discord, powered by GRID Open
Access (Central Data + Series State) and SQLite, hosted on FadeHost.

It keeps the original production behaviour: VALORANT schedule discovery from
GRID (all VALORANT series that GRID returns: VCT majors, qualifiers, LCQ,
Challengers, Game Changers and others), 15-minute reminders to self-selected
alert roles, persistent match cards edited in place, historical results, and a
verified official-stream list.

## UI presentation — text first, images selective

The bot uses native Discord embeds and Components V2 text for all data. It does
not turn cards into images.

- Dashboard (`/vct home` and the persistent channel dashboard), live cards,
  upcoming cards, results, scorecards, stats, events, reports, reminders,
  alerts and admin panels are native embeds with real selectable text.
- Images are used only for identity: team logo thumbnails from GRID
  `logoUrl` on team panels and match cards. GRID Open Access has no player
  photos or event posters, so those profiles stay text.
- Live cards use a plain `🟢 LIVE NOW` indicator and red accent. No animated
  GIFs by default.
- `vct_bot/graphics.py` stays as an optional export helper (Pillow) for
  shareable report graphics. Nothing in the bot calls it.
- Docs: `ui_redesign.md`, `discord_embed_design.md`, `dashboard_layout.md`,
  `match_card_layout.md`, `player_profile_layout.md`, `team_profile_layout.md`,
  `graphics_module_audit.md`, `image_asset_policy.md`, `mobile_ui_testing.md`,
  `production_ui_test_report.md`.

## Phase 6 — product features

- **Components V2 dashboard:** `/vct home` opens an ephemeral text dashboard built with discord.py 2.7.1 `LayoutView`/`Container`/`TextDisplay`/`Separator`/`ActionRow` (Live Now, Upcoming Matches, Upcoming Events, Recent Results, My Following + action buttons). Persistent channel dashboard still uses embeds so old messages stay editable.
- **Team intelligence:** monthly form timeline, streak, best/weakest maps, `/vct h2h`, team report.
- **Player intelligence:** **ARROWWEE'S PLAYER FORM** (last 10 matches) and **Consistency Index** (last 50 maps) on the Performance tab, plus player report.
- **`/vct meta`** agent pick rates, pick win rates, K/D, ADR and top 5-agent team compositions with sample thresholds.
- **`/vct maps`** map play rates with detail view: best teams, agents, players, regions.
- **`/vct report`** player/team/event performance reports (text bar charts, no image files).
- **`/vct digest`** weekly digest + optional weekly channel post (`/vct admin digest_setup`).
- **Personalization:** `/vct follow`, `/vct unfollow`, `/vct me` (favourites, upcoming/recent, Pick'em standing, notification toggles, delete my data), followed-team result DMs.
- **Community:** `/vct pickem` (winner 3 pts, exact score +2; lock at start; global/monthly/tournament leaderboards; free, no betting), `/vct mvp match_id` community MVP vote.
- **Admin:** `/vct admin analytics` (aggregate usage, cache hits/misses), `/vct admin entitlement` (tier simulation; all features free).
- **Architecture:** `intelligence.py`, `product_store.py`, `product_service.py`, `product_panels.py`, `product_ui.py`, `entitlements.py`, `components_v2.py`. Docs in `product/`, `architecture/`, `features/`, `monetization/`, `performance/`, `testing/`.
- Tests: 36 passed, 18 subtests passed.

## Phase 5 — complete historical database

The bot now keeps a resumable historical archive of VALORANT esports from
GRID Open Access (earliest verified GRID series: 2022-05-09):

- **Resumable backfill engine (`vct_bot/ingestion.py`)**: monthly partitions
  from `VCT_HISTORY_START` (default `2022-05-01`), cursor pagination with
  checkpoints, version-aware Series State queries (legacy 2022–2024, mid
  2025, full 2026+), state machine per series
  (`DISCOVERED → ... → VALIDATED`, `FAILED`, `UNSUPPORTED`), idempotent
  writes, conservative GRID rate limits, low-priority background task.
- **Historical entities**: `tournaments`, `teams`, `players`,
  `player_team_appearances`, `series_ingest`, `history_partitions`, plus new
  `matches` columns (`tournament_id`, `season`, `stage`, `data_version`,
  `ingest_state`, `source`, `live_feed`).
- **Full-history profiles**: team/player/event/rankings/stats use all stored
  finished matches through SQL queries (no 500-row cap), with filters
  (period, event, region, team, opponent, agent, map) and honest coverage
  blocks (coverage %, last sync, incomplete warning).
- **Two independent scopes**: history stores all VALORANT tiers; the live
  Discord feed and reminders stay limited to major VCT events
  (`live_feed=1`). Lower-tier matches are searchable in history/archive.
- **Archive commands**: `/vct results` filters (team, event, region, days,
  stage); `/vct match` accepts a GRID ID or search text + optional date.
- **Admin backfill commands**: `/backfill status|start|pause|resume|retry|coverage`
  (Manage Server only; single worker; state saved in DB; resumes after restart).
- **Backups**: daily consistent SQLite backup (online backup API + gzip,
  newest 3 kept in `backups/`), with restore/verify CLI in `vct_bot/backup.py`.
- **Storage**: stays on SQLite — measured full-history size fits far inside
  FadeHost Free limits; no Supabase/MongoDB needed. See `database/` docs.
- **Tests**: `python -m pytest -q tests` (24 tests + 18 subtests).

See `historical_data/`, `database/` and `statistics/` for architecture,
schema, benchmarks, coverage audit and metric definitions.

## What is new in 2.0

- **Dashboard:** one persistent message in `#vct-live-centre` with Live,
  Upcoming, Upcoming Events, Recent Results and quick-nav buttons.
- **All VALORANT coverage:** discovery uses a 45-day back / 60-day forward
  window and accepts every VALORANT series from GRID, not only major VCT.
  Events and matches are grouped by type (Kickoff, Masters, Qualifier,
  Challengers, Game Changers, Other) and region (Americas, EMEA, Pacific,
  China, International). See `features/all_valorant_coverage.md`.
- **Match centre:** structured scorecard pages (Map, Summary, Performance,
  Economy, Overview), map select, Prev/Next map. No Markdown pipe tables.
- **Team profiles:** `/vct team` with Overview, Upcoming, Previous, Roster
  (GRID linked roster), Performance, Map Stats, Player Stats, Compare, Follow.
- **Player profiles:** `/vct player` with Overview, Recent, Performance, Agent
  Pool, Maps, Teams, Events, Compare, Follow.
- **Event centre:** `/vct events`, `/vct event` with Overview, Schedule,
  Bracket (limited), Standings (derived), Teams, Results, Statistics,
  Broadcasts.
- **Rankings:** `/vct rankings` with World and regional filters using
  **ARROWWEE'S POWER RANKING** (proprietary, not official).
- **Statistics explorer:** `/vct stats` with metric, region, map, agent and
  period filters and a minimum sample size.
- **Compare:** `/vct compare` for teams or players.
- **Search and favorites:** `/vct search`, follow teams/players, favourites in
  `/vct me` and the dashboard button.
- **Alerts:** alerts role panel (`/vct admin setup-alerts`, `alerts` button on
  the dashboard); admin `health`, `configure` and `cache` commands.
- **Cache:** bounded SQLite cache (max 300 entries, TTL) and cached GRID
  profiles for on-demand panels.

## Commands

Member commands (`/vct ...`):

| Command | Purpose |
|---|---|
| `home` | Main dashboard panel |
| `live` | Live VALORANT matches |
| `upcoming` | Next upcoming VALORANT matches |
| `results [team] [event] [region] [days] [stage]` | Completed results archive (all tiers, filterable) |
| `events` | Upcoming VALORANT events (grouped by type and region) |
| `match <id-or-text> [date]` | Interactive scorecard by GRID ID, or search by team/event/date |
| `team <team> [period] [event]` | Team profile with historical filters (autocomplete) |
| `player <name> [period] [recent]` | Player career profile with historical filters (autocomplete) |
| `event <name>` | Event centre (autocomplete) |
| `rankings [region]` | Power rankings |
| `stats` | Statistics explorer |
| `compare` | Team or player comparison |
| `search <query>` | Search stored and cached GRID entries |
| `status` | GRID connection and store status |
| `meta [region] [map_name] [event] [days]` | Agent meta: pick rates, win rates, compositions |
| `maps [map_name] [region] [event] [team] [days]` | Map intelligence |
| `h2h <team_a> <team_b>` | Head-to-head history |
| `report <kind> <name>` | Player, team or event report |
| `digest` | Weekly esports digest |
| `pickem` | Pick'em predictions and leaderboards |
| `me` | Personal VCT home, notification prefs, delete data |
| `follow <kind> <name>` / `unfollow <kind> [name]` | Follow teams, players, events, regions, maps |
| `mvp <match_id>` | Community MVP vote for a finished match |

Discord limits a command group to 25 children and allows only one level of
nesting, so `/vct` has 24 member commands plus the `admin` group, and the
backfill controls are a separate top-level group: `/backfill status|start|pause|resume|retry|coverage`.
Schedule, favourites and alerts are reached through `/vct upcoming`, `/vct me`,
the dashboard buttons and `/vct admin setup-alerts`.

Admin commands (`/vct admin ...`, Manage Server): `configure`, `cache`,
`health`, `status`, `alerts`, `set-channel`, `set-alerts-role`,
`allow-event`, `block-event`, `set-vlr`, `cancel`, `setup-alerts`, `sync`,
`poll`, `backfill status|start|pause|resume|retry|coverage`, `analytics`, `entitlement`, `digest_setup`.

## Data source and limits

GRID Open Access is the only match data source; live data is delayed about
5 minutes and the panel shows the last GRID update time. VLR.gg is an interface
reference only: there is no scraping or automated VLR access. GRID Open Access
does not provide ACS, KAST, Rating, headshot-kill %, first deaths, clutches,
round-by-round economy, brackets, official standings or official team
rankings. Those fields are not invented; panels say when they are unavailable.
See `research/data_capabilities.md` for verified fields.

## Documentation

- `research/` — VLR analysis, feature comparison, GRID data capabilities.
- `architecture/` — platform architecture, data layer, cache, UI framework.
- `features/` — match, team, player, event, rankings, statistics,
  personalization, all VALORANT coverage.
- `testing/` — unit, GRID integration, Discord interaction, production report.
- `operations_runbook.md`, `recovery_procedures.md`, `deployment_guide.md`,
  `hosting_configuration.md`, `api_configuration.md`, `database_schema.md`.
- `historical_data/` — coverage audit, GRID history limits, ingestion,
  tournament/player/team coverage, data quality, missing data.
- `database/` — architecture, schema reference, migration report, storage
  benchmark, backup/recovery, free-tier resource budget.
- `statistics/` — player/team aggregation, metric definitions, filters.
- `product/`, `architecture/`, `features/`, `monetization/`, `performance/`, `testing/` — Phase 6 product docs.

## Configuration

Environment variables (see `.env.example`; never commit real values):

`DISCORD_TOKEN`, `GRID_API_KEY`, `DISCORD_GUILD_ID`, `VCT_CHANNEL_ID`,
`VCT_ALERTS_ROLE_ID`, `VCT_AMERICAS_ALERTS_ROLE_ID`,
`VCT_EMEA_ALERTS_ROLE_ID`, `VCT_PACIFIC_ALERTS_ROLE_ID`,
`VCT_CHINA_ALERTS_ROLE_ID`, `VCT_DB_PATH`, `VCT_DISCOVERY_DAYS`
(default 60, minimum 60), `VCT_DISCOVERY_BACK_DAYS` (default 45,
minimum 45), `VCT_DISCOVERY_INTERVAL_SECONDS`,
`VCT_POLL_INTERVAL_SECONDS`, `VCT_REMINDER_MINUTES`,
`VCT_DATA_DELAY_MINUTES`, `VCT_STALE_SECONDS`, `VCT_LOG_LEVEL`,
`VCT_DASHBOARD_INTERVAL_SECONDS` (default 300, min 120),
`VCT_STATS_MIN_MAPS` (default 2), `VCT_HISTORY_START` (default
`2022-05-01`, start month of the resumable historical backfill).

## Local checks

```
python -m pytest -q tests
python -m py_compile main.py vct_bot/*.py
```

## Layout

- `main.py` — entry point.
- `vct_bot/` — bot, GRID client, queries, service, database, render, panels,
  views, analytics, platform, config, competitions.
- `config/` — competition filter, official stream links, guild IDs.
- `tests/` — unit and platform tests.
- `data/vct_tracker.sqlite3` — production database on FadeHost (WAL mode).

### Measured local full-history backfill (2026-12-31, test DB)

56 monthly partitions, 7,225 series discovered from 2022-05-09 to 2026-12-20:
6,879 validated (95.2% Series State coverage), 323 state-unavailable, 20 not
finished. 6,882 finished matches, 16,272 maps, 163,173 player-map rows,
3,277 players, 573 teams, 534 tournaments. SQLite 53.94 MB; gzip backup
15.28 MB; restore test passed. Details: `historical_data/` and `database/`.
