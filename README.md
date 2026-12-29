# ArrowWee's VCT Tracker 2.0

Interactive VALORANT esports platform inside Discord, powered by GRID Open
Access (Central Data + Series State) and SQLite, hosted on FadeHost.

It keeps the original production behaviour: VALORANT schedule discovery from
GRID (all VALORANT series that GRID returns: VCT majors, qualifiers, LCQ,
Challengers, Game Changers and others), 15-minute reminders to self-selected
alert roles, persistent match cards edited in place, historical results, and a
verified official-stream list.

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
- **Search and favorites:** `/vct search`, follow teams/players, `/vct favorites`.
- **Alerts:** existing role panel plus `/vct alerts`; admin `health`,
  `configure` and `cache` commands.
- **Cache:** bounded SQLite cache (max 300 entries, TTL) and cached GRID
  profiles for on-demand panels.

## Commands

Member commands (`/vct ...`):

| Command | Purpose |
|---|---|
| `home` | Main dashboard panel |
| `live` | Live VALORANT matches |
| `upcoming` | Next upcoming VALORANT matches |
| `results` | Recent completed VALORANT matches |
| `schedule` | Upcoming fixtures |
| `events` | Upcoming VALORANT events (grouped by type and region) |
| `match <id>` | Interactive scorecard (autocomplete) |
| `team <team>` | Team profile (autocomplete) |
| `player <name>` | Player profile (autocomplete) |
| `event <name>` | Event centre (autocomplete) |
| `rankings [region]` | Power rankings |
| `stats` | Statistics explorer |
| `compare` | Team or player comparison |
| `favorites` | Followed teams/players |
| `alerts` | Alert role picker |
| `search <query>` | Search stored and cached GRID entries |
| `status` | GRID connection and store status |

Admin commands (`/vct admin ...`, Manage Server): `configure`, `cache`,
`health`, `status`, `alerts`, `set-channel`, `set-alerts-role`,
`allow-event`, `block-event`, `set-vlr`, `cancel`, `setup-alerts`, `sync`,
`poll`.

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
`VCT_STATS_MIN_MAPS` (default 2).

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
