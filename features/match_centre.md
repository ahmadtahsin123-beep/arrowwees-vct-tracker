# Match Centre

## Commands

- `/vct home` — dashboard overview.
- `/vct live` — live approved major VCT matches with a match select menu.
- `/vct upcoming` — next stored upcoming matches.
- `/vct results` — recent completed matches.
- `/vct schedule` — upcoming fixtures by match select.
- `/vct match <match_id>` — interactive scorecard (autocomplete lists stored matches).

## Match card

The existing persistent message per approved match is kept and edited in place
(UPCOMING → LIVE → FINAL). New buttons: Full Scorecard, Players, Performance,
Economy, official stream (when verified) and VLR page (only if an admin saved a
verified URL).

## Scorecard pages

1. Map page — structured fields: one team-total field and one field per player
   with K/D/A, ADR, KPR, damage, damage taken, raw GRID headshot count and
   first-kill star. No Markdown pipe tables.
2. Series Summary — series score, winner, duration, map results, series totals.
3. Performance — team totals and top performers per map.
4. Economy — end-of-map money, loadout value and net worth per team/player.
   Round-by-round economy is unavailable on GRID Open Access and is labelled so.
5. Overview — schedule, score, map results, data source.

Controls: map select, Previous Map, Next Map, Series Summary, Performance,
Economy, Map Scorecard, Back to Match, VLR link (verified only).

## Data notes

- Source: GRID Series State, about 5 minutes delayed.
- ACS, KAST, Rating, headshot-kill %, first deaths, clutches and round logs are
  not provided by GRID Open Access. They are not calculated or shown.
- HS is the raw GRID headshot count because GRID `headshots` can exceed kills.
- Stale live data keeps the last verified score and shows a delayed warning.

## State

COMPLETED AND TESTED (unit tests and prior Discord verification of scorecard
navigation; new pages are unit-tested and need a Discord click-through after
deploy).
