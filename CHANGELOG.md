# Changelog — ArrowWee's VCT Tracker

## 2026-12-29 — Lifetime history backfill and sample window notes

- Why profiles showed few matches: player and team statistics counted only
  stored matches from the discovery window (code default 45 days back,
  production env 90 days back, 60 days forward). Jamppi showed 6 stored
  matches for that reason.
- New gradual history backfill: every discovery cycle loads one 30-day window
  of older GRID VALORANT series, starting at now − 45 days and going back to
  `VCT_HISTORY_START` (default `2022-04-01`, the first GRID VALORANT data
  seen in a live check). Progress is saved in DB setting `history_cursor`.
  Past Series State backfill runs up to 240 matches per cycle; failed rows are
  retried after 6 hours.
- Cancellation check now reads only upcoming rows inside the current window,
  so old history rows cannot hide new rows from it.
- Player, team and statistics panels now state the match window clearly:
  window size, backfill progress (`loaded back to DATE, target DATE`), and
  that the sample is not a full career until backfill finishes.
- Tests: 19 passed, 18 subtests passed (2 new history/sample-note tests).
- Deployed `3db22c8` on FadeHost (Starter): first history window
  `2026-08-31..2026-09-30 new=14`, backfilled 14, 0 errors. Discord Jamppi
  profile now shows the window note (loaded back to 2026-08-31, target
  2022-04-01) and 7 stored matches (was 6).

## 2026-12-29 — Click fixes, dashboard protection, fresher data

- Persistent dashboard stays untouched on clicks. Button clicks on a channel
  message (dashboard, alerts panel, match cards) now open a new ephemeral
  panel instead of editing that message. Ephemeral panels still edit in place.
- Dashboard refresh now always edits the stored dashboard message, so a
  modified or broken dashboard is repaired within one refresh interval.
- Alerts panel buttons are now one persistent view registered at startup.
  The old `on_interaction` alert handler was removed, so one click no longer
  toggles a role twice or fails after a bot restart.
- Longer view timeouts (1 hour for panels, 15 minutes for scorecards) so
  clicks work longer after a panel was opened.
- Fresher GRID cache: upcoming events 15 minutes (was 6 hours, new cache key),
  team/player profiles and search 1 hour (was 6 hours).

## 2026-12-29 — All VALORANT coverage + profile lookup fix

- Competition filter now accepts every VALORANT series that GRID Open Access
  returns (VCT Kickoff/Masters/Champions, qualifiers, LCQ, Challengers, Game
  Changers, others). Each series gets a type (`taxonomy`) and region. Admin
  blocklist still works; `include_all_valorant=false` restores the old mode.
- Discovery window: 60 days forward / 45 days back (minimums enforced in
  `config.py`, so an older `VCT_DISCOVERY_DAYS=10` env value can no longer
  hide upcoming matches). `.env.example` updated.
- Event names: GRID stage names such as `Knockouts` or `Group A` are no longer
  used as event names; full tournament names are cleaned instead.
- Dashboard: upcoming matches grouped by event when teams are TBD; Upcoming
  Events sorted by type, then date; recent results show type tag.
- `/vct upcoming`, `/vct schedule` and dashboard ignore past matches even
  before backfill finishes; past results backfill up to 120 matches per
  discovery cycle.
- `/vct events` lists all VALORANT events (including Open Qualifiers) grouped
  by type and region; finished events are hidden from Upcoming Events.
- Fix: profile lookup strips accidental option prefixes (`name:Jamppi`) and
  empty GRID search results are no longer cached for one hour.
- Tests: 17 passed, 18 subtests passed.
- Fix: dashboard grouped upcoming count no longer stops at 40 rows
  (`upcoming[:500]`); it now matches the event panel counts.
- `/vct upcoming` and `/vct schedule` group TBD team rows by event with a
  match count and next start time. Regression test added for 45 TBD rows.
- Live GRID check (temp DB): 190 series fetched in the window = 65 VCT Kickoff
  + 125 qualifier/LCQ series; 119 past results backfilled in one cycle.
- Production (`54e2f73`): 230 accepted, 208 new, 119 backfilled. See
  `testing/production_test_report.md`.

## 2026-12-29 — VCT Tracker 2.0 platform upgrade

- New `analytics.py`: ArrowWee's Power Ranking (start 1000, K=24 Elo-like;
  proprietary, not official), team/player profiles, stats explorer, event
  overview and derived standings, compare teams/players, filter options.
- New `platform.py`: cached GRID profile layer (team, roster, player, event,
  event schedule, upcoming events, dashboard data), favicon-free bounded
  cache via SQLite `cache_entries` (max 300 entries, TTL).
- Database: added `favorites` table, `cache_entries` table, migration for
  economy columns on `games` and `net_worth` on `player_stats`.
- GRID queries/client: team search/by-id, roster, player search/by-id,
  tournament search/date/by-id/series-by-name, economy fields in Series State.
  Never requests permission-denied fields.
- UI rewrite: removed Markdown pipe tables; structured scorecard pages
  (Map, Summary, Performance, Economy, Overview), one field per player,
  raw GRID headshot count instead of invalid HS%.
- New commands: `/vct home|events|team|player|event|rankings|stats|compare|favorites|alerts|search`, plus admin `configure|health|cache`.
  Existing commands and admin commands remain compatible.
- Persistent dashboard message in `#vct-live-centre`, edited in place with
  hash check; configurable interval (`VCT_DASHBOARD_INTERVAL_SECONDS`) and
  stats sample size (`VCT_STATS_MIN_MAPS`).
- Alerts, reminders and persistent match cards preserved.
- Tests: 16 passed, 13 subtests passed (`tests/test_core.py`,
  `tests/test_platform.py`).
- Live GRID checks passed for 2027 Kickoff events, event schedule, LOUD team
  and roster, and Jamppi player profile.
- Docs: `research/`, `architecture/`, `features/`, `testing/` added; README
  updated.
- Limitations: no official rankings, ACS, KAST, Rating, headshot-kill %,
  round logs, clutches, brackets or round economy on GRID Open Access. VLR.gg
  is not scraped. Personalized DM alerts are not implemented.

## 2026-12-25 — production verification & fixes

- Verified deployed state: FadeHost running `73fac20`, bot online,
  commands synced; recovered local codebase by cloning
  `imok-01/arrowwees-vct-tracker` into `discord-server-project/vct_live_centre`.
- Tested live: `/vct status|live|upcoming|results|schedule|team|match`,
  `/vct admin sync|poll`; alert-panel Pacific toggle subscribe/unsubscribe.
- `c2ddedd` (deployed): discovery window 10d → 45d forward / 21d back;
  silent Series State backfill for past matches (no channel flooding, no
  reminders for past matches); clearer schedule/status empty-state text;
  `/vct status` now reports Series State access + last discovery.
  Result: approved matches 0 → 34 (then 62 with 90d back window env).
- `38d7460` (deployed): time formatters accept ISO strings from DB rows.
  Fixed production crash in `/vct upcoming`
  (`'str' object has no attribute 'astimezone'`), verified live with real
  Jan 2027 fixtures (IST + UTC correct).
- Root-caused Series State failures: OA schema has no
  `headshots`/`damageDealt`/`damageTaken` on `GamePlayerState`
  (GraphQL `FieldUndefined`, not a permission denial with current code).
- `810a39f` (pushed, pending redeploy): removed those fields from
  `SERIES_STATE_QUERY`; ADR/HS% render "—" when provider data is absent
  (ACS/KAST/Rating remain explicitly unavailable, never invented).
- `ba9f184` (pushed, pending redeploy): silent backfill retries
  `postponed` rows as well as `upcoming`.
- FadeHost env: added `VCT_DISCOVERY_BACK_DAYS=90` for historical backfill.
- Docs: added README, production/api/hosting/deployment/operations/recovery
  guides, DB schema, Discord app setup, real-API test results, production
  test report, final completion report, and this changelog.
- Blocked item: FadeHost free daily deploys exhausted (3 used); redeploy
  `ba9f184` on quota reset, then confirm Series State success.

## Earlier

- `73fac20`: fix GRID discovery GraphQL date variables to `String`; `.env.example`.
- `bd0e7b0`: initial VCT Live Centre bot (discovery, reminders, polling,
  scoreboards/scorecards, alert panel, admin commands).

## 2026-12-26 — key rotation, fresh-key verification, deploy still pending

- `24eaf42` (pushed): restore `... on GamePlayerStateValorant { headshots damageDealt damageTaken }` in `SERIES_STATE_QUERY`; real Series State test on `3024729` passes locally with ADR/HS% and maps.
- GRID keys: rotated after two keys were shared in chat; both shared keys regenerated/revoked. Fresh 40-char key stored only in local `.env` and FadeHost env; verified FadeHost copy matches without printing it.
- Production restarted on env save: running `38d7460`, Gateway connected, 62 approved matches updated, 0 errors.
- Alert roles set `mentionable=true` (permissions stay `0`).
- `/vct status` live: Series State success still `never`; deploy `24eaf42` blocked by free daily deploy quota (next in about 18 hours from 2026-12-26 01:20 IST).

## 2026-12-26 — extra GRID scorecard fields

- Live check on series `3024729` confirmed the Open Access key returns `damageTaken`, `firstKill`, map/series `duration`, `weaponKills` (populated), `multikills` (empty for this finished series), and team totals.
- Added to stored player/game data and scorecards: DT (damage taken), FK (first kill of map), map duration, series duration, and per-map/series team totals (K/D/A, damage, damage taken, HS%, first kills).
- Added backward-compatible SQLite columns for existing deployments; tests pass (9).
