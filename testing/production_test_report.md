# Production test report — all VALORANT coverage (2026-12-29)

Deployed commit: `23503d3` on FadeHost (Starter free trial, bot Running,
window `6424106`). The Discord bot is hosted on FadeHost; nothing was run
locally as a bot.

## Deploy history

- `54e2f73` was running until 2026-12-29 22:17 UTC. The earlier Redeploy did
  not run; FadeHost still showed `54e2f73`.
- `23503d3` was deployed with **Redeploy (pull latest)** at 2026-12-29
  22:17 UTC on Starter (unlimited deploys). The trial was used only for the
  deploy limit; no paid resource was added.
- Startup console (22:17 UTC):
  - `deployed 23503d33a1f36dc0b2f99b7945dd1744126b819e Protect persistent
    dashboard from click edits and fix stale panels`
  - `Synced /vct commands to guild 1582701893808029729`
  - `VCT Tracker online as A.W VCT Tracker#9736`
  - `Discovery: {'ok': True, 'approved': 230, 'new': 0, 'updated': 230,
    'cancelled': 0, 'backfilled': 0, 'backfill_errors': 1, 'warnings': [],
    'error': None}`
  - 1 backfill error: GRID `seriesState missing` for one series (non-fatal).

## Local checks (before deploy)

- `python -m pytest -q tests` → 17 passed, 18 subtests passed.
- `py_compile vct_bot/*.py main.py` → OK.
- Live GRID check (temp DB, 60d forward / 45d back): 190 series =
  65 VCT Kickoff (31 Americas, 34 EMEA, teams `TBD-1`/`TBD-2`) +
  125 qualifier/LCQ series (Europe, Türkiye, MENA, Korea, Japan, All SEA,
  LATAM, Americas LCQ, Pacific LCQ). 119 backfilled in one cycle.

## Discord click test on `23503d3` (right-side preview browser, 22:17–22:31 UTC)

Dashboard message `1587541077936578637` stayed the dashboard during every
click below. Each click opened a new ephemeral panel. Ephemeral panels
edited in place. The dashboard was re-edited by the 5-minute refresh
(22:17:17 then 22:27:11 UTC) and stayed correct.

| Click | Result |
|---|---|
| 📊 Statistics on dashboard | PASS — new ephemeral STATISTICS EXPLORER panel; master dashboard unchanged |
| 🏆 Events on dashboard | PASS — new ephemeral UPCOMING EVENTS panel with "Open an event" select |
| Event select → VCT Americas - Kickoff | PASS — event page edited in place in the ephemeral panel (Overview, Schedule, Bracket, Standings, Teams, Results, Statistics, Broadcasts) |
| Event → Schedule | PASS — schedule list edited in place; TBD rows grouped |
| 📈 Rankings on dashboard | PASS — new ephemeral POWER RANKING — WORLD panel |
| Rankings region select → EMEA | PASS — panel edited in place to POWER RANKING — EMEA |
| 🛡 Teams on dashboard | PASS — "Open a team" modal opened; submitting `FUT` opened FUT Esports team profile in a new ephemeral panel |
| Team → Map Stats | PASS — map stats edited in place in the same ephemeral panel |
| 🟡 Upcoming on dashboard | PASS — grouped UPCOMING MATCHES panel with "Open a match scorecard" select |
| Upcoming match select → first match | PASS — scorecard edited in place (upcoming match: "No map data is available yet") |
| ⚪ Results on dashboard | PASS — RECENT RESULTS panel |
| 🔎 Search on dashboard | PASS — search modal opened; `kickoff` returned player and event selects |
| 🔔 VCT Match Alerts on alerts panel | PASS — "Subscribed to VCT Match Alerts.", then clicked again → "Unsubscribed from VCT Match Alerts." (original state restored) |
| 🏠 HOME button in ephemeral events panel | PASS — ephemeral panel edited in place to the dashboard content; master dashboard unchanged |

Dashboard content after deploy (fresh):
- UPCOMING MATCHES: `VCT EMEA - Kickoff · 34 scheduled match(es)` and
  `VCT Americas - Kickoff · 31 scheduled match(es)` (was 20 + 20 before).
- UPCOMING EVENTS: 6 events with type and region (Kickoffs + Open Qualifiers).
- RECENT RESULTS: qualifier/LCQ results with type tags.
- Statistics panel: sample 437 players from 170 stored finished matches;
  ACS, KAST, Rating, headshot-kill % and clutch stats labelled as not provided
  by GRID Open Access.

## Additional click-through on `23503d3` (same session)

- Live on dashboard: PASS — new ephemeral LIVE MATCHES panel; dashboard unchanged.
- Players on dashboard: PASS — "Open a player" modal; `Jamppi` opened a new
  ephemeral player profile panel; dashboard unchanged.
- Team FUT Esports: Roster (9 GRID-linked players), Performance (record, form,
  ranking, map performance) and Player Stats panels: PASS, edited in place.
- Team Compare and player panel sub-buttons (Recent, Performance, Agent Pool,
  Maps, Teams, Events, Compare): not clicked in production (unit tests only).
- Reminder delivery after the change: not tested (no past-due matches in window).

## Deploy `3db22c8` — lifetime history backfill (2026-12-29 23:07 UTC)

Deployed with Redeploy on Starter. Console:

```
[runtime] deployed 3db22c8e10a8dc744f7b8478406ac1a51896d150 Add lifetime history backfill and state the statistics match window
VCT Tracker online as A.W VCT Tracker#9736
Discovery: {'ok': True, 'approved': 230, 'new': 0, 'updated': 230, 'cancelled': 0,
'backfilled': 14, 'backfill_errors': 0,
'history': '2026-08-31..2026-09-30 new=14', 'warnings': [], 'error': None}
```

- Live GRID check: VALORANT series exist back to 2022 Q2 (about 6,800 series
  from 2022-04 to 2026-12; 0 in 2020-01 to 2022-03).
- History backfill scans one 30-day window per discovery cycle backwards to
  `2022-04-01` (about 56 windows). Backfill resolves up to 240 past matches
  per cycle. Full fill needs about 10-15 hours of background running.
- Discord check: Players -> `Jamppi` profile now shows: "Statistics count
  stored GRID matches only. Normal discovery window: last 90 days back and 60
  days forward. History backfill is loading older matches: loaded back to
  2026-08-31, target 2022-04-01. This is not a full career yet." Sample went
  from 6 to 7 stored matches (21 maps) after the first history window.
- Master dashboard message stayed the dashboard on the Players click.
- Production env `VCT_DISCOVERY_BACK_DAYS=90` is active, so the note correctly
  shows 90 days back.

## Per-feature state

| Feature | State |
|---|---|
| All VALORANT series from GRID | COMPLETED AND TESTED — 230 accepted in production, 119 results backfilled |
| 60d forward / 45d back discovery window | COMPLETED AND TESTED — minimums enforced in code |
| Dashboard, Upcoming grouped, Recent Results | COMPLETED AND TESTED — verified in Discord on `23503d3`; 34 + 31 counts live |
| Channel messages never edited by clicks | COMPLETED AND TESTED — verified on `23503d3` for Statistics, Events, Rankings, Teams, Upcoming, Results, Search, alerts |
| `/vct events` grouped by type and region | COMPLETED AND TESTED — verified in Discord |
| `/vct upcoming`, `/vct schedule`, `/vct results` | COMPLETED AND TESTED — past rows hidden; verified by live temp-DB render |
| Event centre pages (schedule, results, teams, stats) | COMPLETED WITH DATA LIMITS — event page and Schedule clicked in production |
| Team profile, Map Stats, Follow state | COMPLETED AND TESTED — clicked in production (FUT Esports) |
| Rankings region switch | COMPLETED AND TESTED — clicked in production (World → EMEA) |
| Statistics explorer panel | COMPLETED WITH DATA LIMITS — clicked in production; filters not all clicked |
| Search modal | COMPLETED AND TESTED — clicked in production (`kickoff`) |
| Alert role toggle | COMPLETED AND TESTED — subscribe and unsubscribe clicked in production |
| Bracket view | BLOCKED BY API — GRID Open Access has no bracket graph |
| Derived standings | COMPLETED WITH DATA LIMITS — calculated from stored matches, labelled unofficial |
| Official rankings, ACS, KAST, Rating, HS% | NOT SUPPORTED — not in GRID Open Access; not invented |
| VLR.gg parity | NOT SUPPORTED — GRID carries fewer matches than VLR.gg; VLR is not scraped |
| Matches in 2026-12-21 to 2027-01-13 gap | BLOCKED BY API — GRID has 0 series in that range |
| Kickoff team names | COMPLETED WITH DATA LIMITS — GRID sends TBD placeholders |
| Profile lookup fix (`name:` prefix, empty cache) | COMPLETED AND TESTED — unit test passes, not re-checked in Discord |
| Player profile (Players modal -> Jamppi) | COMPLETED WITH DATA LIMITS — clicked in production; shows window and history progress note |
| Lifetime history backfill | PARTIAL — deployed `3db22c8`; running in background, needs about 10-15 hours to reach 2022-04-01 |
| Team Roster / Performance / Player Stats / Live / Players modal | COMPLETED AND TESTED — clicked in production on `23503d3`/`3db22c8` |
| Team Compare and player panel sub-buttons | PARTIAL — rendered in unit tests, not clicked in production |

## Phase 5 local full-history run + Phase 6 local validation (2026-12-31)

FadeHost panel was not accessible (login window closed), so nothing was
deployed or run live in production this session.

- Backfill engine run locally against real GRID Open Access with a throwaway
  DB: 56/56 partitions, 7,225 series discovered (2022-05-09 .. 2026-12-20),
  6,879 VALIDATED, 323 FAILED (seriesState missing), 20 UNSUPPORTED, 3 stored
  pending validation; coverage 95.2%; DB 53.94 MB; gzip backup 15.28 MB;
  restore test PASSED. Reports: `historical_data/`, `database/`.
- Tests: `python -m pytest -q tests` -> 36 passed, 18 subtests passed.
  `py_compile` OK. discord.py 2.7.1 Components V2 dashboard serializes.
- Pending after owner redeploys: `/vct status`, `/vct admin backfill status`,
  `/vct home`, new Phase 6 commands, profiles (aspas/FUT) coverage block,
  mobile Components V2 check.
