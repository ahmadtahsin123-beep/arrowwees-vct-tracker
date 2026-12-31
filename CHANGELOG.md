# Changelog — ArrowWee's VCT Tracker

## 2027-01-01 — Continuous historical backfill pump

- **Discovery and fetch no longer wait for the 15-minute sync tick.** Two background loops keep walking Central Data pages and fetching Series State rows while the backfill is incomplete. Discovery uses the Central rate limit (about 19 pages/min) and fetch runs continuously until the queue is empty.
- **Non-transient errors retry in 10 minutes** (was 1h/6h/24h/72h) and become UNSUPPORTED after 4 attempts, so series GRID has no state for stop blocking completion.
- `sync_schedule()` skips its own backfill step while the pump is active.
- **Tests:** 53 passed, 18 subtests passed.

## 2027-01-01 — Historical backfill finishes and reports progress honestly

- **Coverage was stuck below 100%:** `Series State coverage` divided stored series by all discovered series, including series GRID has no state for. New `processed_percent` counts stored + GRID-unavailable series. `complete` now means discovery is done and no series is queued or waiting for retry.
- **Profile coverage note:** shows `Series State coverage %`, `All series processed %`, queued/retry counts while work remains, and a clear note when the only gap is GRID-unavailable series.
- **Rate limits no longer block series:** HTTP 429, GraphQL rate limit, timeouts, connection and 5xx errors put the series back as DISCOVERED with a 10-minute delay and do not use retry attempts. `list_ingest_candidates()` now respects `next_retry_at` for every state.
- **Permanent failures:** after 4 failed attempts (1h/6h/24h/72h) a series becomes UNSUPPORTED, so the queue can finish. No busy loop.
- **Faster catch-up:** fetch budget 450 series / 480 s per cycle (was 300 / 140 s) and 36 discovery pages (was 4), within GRID Open Access limits.
- **Fixed `/backfill status` and `/backfill coverage` "application did not respond":** both handlers now defer the reply before running DB queries.
- **Tests:** added `tests/test_backfill_completion.py`.

## 2027-01-01 — Phase 7: text-first UI redesign

- **Native embeds are the default again:** `views.card_kwargs()` now always returns `{"embed": ...}` with the original text embed. It no longer renders PNG/GIF attachments. All panels, match cards, scorecards, reports, reminders, alerts, Pick'em, MVP and admin panels return to native Discord text automatically. Buttons, selects, modals and custom IDs are unchanged.
- **Dashboard:** `/vct home` is a text-only Components V2 layout with header (source, timezone Asia/Kolkata, freshness, delay), LIVE NOW, UPCOMING MATCHES (5 blocks), UPCOMING EVENTS (3), RECENT RESULTS (5), MY FOLLOWING, footer note and the same navigation buttons. The full-dashboard PNG and MediaGallery are removed. The persistent channel dashboard embed is rebuilt in the same order with a footer that shows the last successful update.
- **Freshness:** `Platform.dashboard_data()` adds `last_update` from the last successful `discovery` ingest run, else the newest stored match update. The UI never claims a refresh when the last run failed.
- **Selective images:** team panels already used the GRID team logo thumbnail; match cards now use the first verified team logo as a thumbnail. No player photos or event posters are invented (GRID Open Access does not provide them).
- **`vct_bot/graphics.py`** is now an optional export helper only. No runtime module calls it. Pillow stays in `requirements.txt` for this helper.
- **Docs:** added `ui_redesign.md`, `discord_embed_design.md`, `graphics_module_audit.md`, `image_asset_policy.md`, `player_profile_layout.md`, `team_profile_layout.md`, `match_card_layout.md`, `dashboard_layout.md`, `mobile_ui_testing.md`, `production_ui_test_report.md`; updated README.
- **Tests:** added `tests/test_ui_text_first.py` (text-first source and dashboard layout checks).

## 2027-01-01 — Image cards, animated live cards and command limit fix

- **Fixed production crash loop:** `/vct` had 28 children (24 commands + admin + backfill groups) while Discord allows at most 25 per command group, so startup failed with `ValueError: maximum number of child commands exceeded`. Removed three redundant top-level commands — `/vct schedule` (use `/vct upcoming`), `/vct favorites` (use `/vct me` or the dashboard button) and `/vct alerts` (use the alerts panel buttons or `/vct admin setup-alerts`). `/vct` now has exactly 25 children.
- **Fixed a second startup crash:** Discord command groups can nest only one level, so `/vct admin backfill ...` was invalid (`ValueError: 'backfill' is too nested`). Backfill is now its own top-level `/backfill status|start|pause|resume|retry|coverage` group (Manage Server only).
- **Every bot card is now a generated image:** new `vct_bot/graphics.py` (Pillow, no network) draws embed cards as branded 1200px PNG images with a dark gradient, accent glow, rich text, bold/code styling, field panels and footer. `card_kwargs()` in `views.py` attaches the image and keeps only a slim title/footer embed, so all responses, follow-ups, edits, the persistent dashboard, match cards, reminders, scorecards, team/player/event panels, reports, pick'em, MVP and admin panels switch to image format automatically. If Pillow or drawing fails, the card falls back to the original text embed.
- **Animated live cards:** live match cards render as an 8-frame animated GIF with a pulsing red border and LIVE pill. Other cards are PNG.
- **`/vct home` Components V2 dashboard** now embeds the generated dashboard image in a MediaGallery.
- `Pillow>=10,<14` added to `requirements.txt`. Tests: 44 passed, 18 subtests passed (5 new tests in `tests/test_graphics.py`).

## 2026-12-31 — Legacy team identity fix and data quality check

- New `vct_bot/data_quality.py`: re-aligns old GRID matches whose match-row team IDs/names were swapped against the Series State player rows (171 matches on the local full-history test DB: 170 ID swaps, 1 changed-ID mapping). Match rows take the player/game team IDs and names; shorts/logos stay on their side. Missing Series State team rows are added to `teams`.
- Runs once on startup for stored rows (`team_identity_repair_v1` setting) and on every `save_series_state` for newly ingested/updated rows, so resumed production backfill stays correct.
- Read-only quality check (`data_quality.check`) reports team identity mismatches, unknown player teams, unknown game/series winners, series score conflicts and unresolved map/agent rows. `/backfill coverage` now shows the quality result; known GRID source gaps (forfeit/tied map scores, unfinished map player rows, series without player rows) are shown separately.
- Removed dead preference lookup code in `Bot.send_followed_notifications`.
- Tests: 39 passed, 18 subtests passed (3 new data quality tests in `tests/test_data_quality.py`). Local full-history DB after repair: quality OK, 0 hard issues, 0 remaining mismatches.

## 2026-12-31 — Phase 6: premium product features

- Components V2 member dashboard for `/vct home` (discord.py 2.7.1); persistent channel dashboard unchanged.
- New analytics modules and commands: `/vct meta` (agent pick rates, pick win rates, 5-agent compositions), `/vct maps` (play rates + map detail), `/vct h2h`, `/vct report player|team|event`, `/vct digest`.
- Player Performance tab adds **ARROWWEE'S PLAYER FORM** (last 10 matches) and **Consistency Index** (last 50 maps) with formula text; team Performance adds monthly form timeline, streak, best/weakest maps (min 3 maps).
- Personalization: `/vct follow`, `/vct unfollow`, expanded `/vct me` (favourites, matches/results, Pick'em, prefs, recent views, delete data), followed-team DM result notifications (dedup), optional weekly digest post via `/vct admin digest_setup`.
- Community: `/vct pickem` (winner 3 pts + exact score 2 bonus, lock at start, global/monthly/tournament leaderboards, no betting), `/vct mvp` community vote.
- Admin: `/vct admin analytics` (aggregate usage + cache hit/miss), `/vct admin entitlement` (tier simulation, all features free).
- New additive tables: `user_prefs`, `pickem_predictions`, `pickem_champion`, `match_votes`, `analytics_events`, `user_recent`, `notifications_sent`.
- Fixes found in real-data validation: merge case-duplicate map names; agent win rate uses player-pick rows (previous map-count denominator inflated mirrored picks); team resolution no longer orders by a non-existent column.
- Tests: 36 passed, 18 subtests passed (12 new product tests). Docs in `product/`, `architecture/`, `features/`, `monetization/`, `performance/`, `testing/`.
- Not yet deployed; no payments or paid services added.

## 2026-12-31 — Phase 5: historical data engine and complete-history profiles

- Root causes of the small profiles: production discovery window was 90 days
  back; the old history sync was slow and failed on old GRID Series State
  data versions (fields such as `forfeited`, `duration`, `updatedAt` are
  gated by data version); analytics used only `list_match_rows(limit=500)`;
  failed/stale rows could block the backfill budget.
- New resumable engine `vct_bot/ingestion.py`: monthly partitions from
  `VCT_HISTORY_START` (default `2022-05-01`; first GRID VALORANT series is
  2022-05-09), cursor discovery with checkpoints, version-aware Series State
  queries (legacy ≤2024, mid 2025, full 2026+, fallback on version error),
  states DISCOVERED..VALIDATED / FAILED / UNSUPPORTED, retry backoff
  1h/6h/24h/72h, idempotent batched writes, pause/resume saved in DB.
- New schema: `tournaments`, `teams`, `players`,
  `player_team_appearances`, `series_ingest`, `history_partitions`,
  `player_team_history` view; new `matches` columns `tournament_id`,
  `season`, `stage`, `data_version`, `ingest_state`, `source`, `live_feed`;
  new indexes.
- Two scopes: history ingests all VALORANT tiers (`live_feed=0`); live
  cards/reminders/dashboard stay major VCT only. Past-due window backfill
  polls non-major rows silently. `/backfill status|start|pause|resume|retry|coverage`.
- Profiles rebuilt on full stored history with SQL aggregates and filters:
  player (`period`, `event`, `region`, `team`, `agent`, `recent` 5/10/20/50/all),
  team (`period`, `event`, `region`, `opponent`, `map`), stats explorer,
  rankings, event overview, compare, search. Coverage blocks show real DB
  coverage instead of sample-window notes.
- Archive: `/vct results` gets team/event/region/days/stage filters;
  `/vct match` accepts GRID ID or search text with optional date.
- Backups: `vct_bot/backup.py` online SQLite backup + gzip, newest 3,
  daily bot task; restore/verify CLI. Backups folder ignored by Git.
- Tests: 24 passed + 18 subtests (new backfill engine, legacy parsing,
  >500-row profiles, archive query, backup/restore round-trip).
- Measured local full backfill results and docs: see `historical_data/`,
  `database/`, `statistics/`, and `production_test_report.md`. Not yet
  deployed to FadeHost (needs Redeploy after push).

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

## 2026-12-31 — Phase 5 local full-history validation

- Local test run of the real GRID backfill (throwaway SQLite DB, not production):
  56/56 monthly partitions from 2022-05 to 2026-12; **7,225 series discovered**;
  **6,879 VALIDATED** (+3 stored awaiting validation), 323 FAILED (`seriesState
  missing`), 20 UNSUPPORTED (not finished); **95.2% state coverage**.
- Stored: 6,882 finished matches, 16,272 maps, 163,173 player-map rows,
  3,277 players, 573 teams, 534 tournaments; DB file **53.94 MB**, gzip backup
  **15.28 MB**, restore/integrity test PASSED.
- Coverage by year (validated/discovered): 2022 54.0%, 2023 67.2%, 2024 98.1%,
  2025 96.7%, 2026 97.9%. Reports in `historical_data/` and `database/`.
- Production backfill has not been run in this session (FadeHost panel login
  unavailable); it starts automatically after Redeploy.
