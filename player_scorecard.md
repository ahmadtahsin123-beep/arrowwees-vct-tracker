# Player Scorecard

Status: **COMPLETED WITH FIXTURE TESTS**; real GRID player stats and Discord
interactions are **NOT LIVE TESTED**.

## How it works

Every main match card has `📊 FULL SCORECARD` (custom ID `vct:score:<match_id>`).
Clicking it sends an ephemeral (only the clicker can see it) interactive
scorecard. It stays inside Discord. Historical finished matches use the same
stored statistics and remain available.

## Contents

- Match summary: event, region, format, teams, series score, winner, map count
  when finished, and the data source line.
- Map selector: only maps that exist in the stored series (up to five).
- Map scorecard with both teams in tables.
- Map controls: `◀ PREVIOUS MAP`, `NEXT MAP ▶`, `📈 SERIES SUMMARY`,
  `↩ BACK TO MATCH`, and optional verified `🔎 VLR MATCH PAGE`.
- Series summary page: map results and series totals, with a button to return
  to a map scorecard.

## Fields actually supported by GRID Open Access

The Series State query (`vct_bot/queries.py`) requests and the bot stores:

- Player name, player ID, team ID/name.
- Agent (`character.name`).
- Kills (`kills`), deaths (`deaths`), assists (`killAssistsGiven`).
- Headshots (`headshots`).
- Damage dealt (`damageDealt`).
- `firstKill` boolean from GRID (available per game/player).
- Round count for ADR from the verified map score (`team1_score + team2_score`).

Computed display values:
- **ADR** = damage dealt / rounds played.
- **HS%** = headshots / kills.
- **K/D ratio** is available as a helper in the model, but the compact table
  shows K/D/A, ADR and HS%.

## Fields not supplied by GRID Open Access

GRID's documented Valorant player state does **not** supply an ACS field, KAST,
or a Rating value in this data model. The scorecard explicitly states:

```text
ACS, KAST and Rating are not provided by GRID Open Access; no values are invented.
```

No ACS/KAST/rating values are fabricated. If a future GRID schema adds these
fields, extend the query and scorecard after checking a live response.

## Missing statistics

If a map has no player stats, the card says:

```text
Player statistics unavailable from GRID for this map.
```

It does not show zeros as if they were real stats. If `damageDealt` or
`headshots` are absent, the computed columns show `—`.

## Persistence and history

`player_stats` is stored per match, map and player in SQLite. Completed matches
are not deleted. After restart, `/vct match <series_id>` and the old message's
`📊 FULL SCORECARD` button load the historical scorecard from SQLite. The build
keeps the same map stats after the final result.

## Fixture checks

- Player/agent/K/D/A/ADR/HS% render from actual fixture fields.
- Map dropdown options match only maps in the series.
- Previous/Next controls disable at the first/last map.
- Series summary computes ADR from total damage and total rounds once per map.
- No ACS/KAST/Rating numbers appear; the unavailable notice is present.
- Missing map stats show the unavailable message.
