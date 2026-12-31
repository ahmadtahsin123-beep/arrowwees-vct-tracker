# Data Quality Report

Generated: 2026-12-31 18:18 UTC from the local test database.

## Automated checks

| Check | Count | Rule |
|---|---:|---|
| Duplicate series IDs in matches | 0 | PK prevents |
| Duplicate game rows (match_id, game_number) | 0 | PK prevents |
| Duplicate player rows (match, game, player) | 0 | PK prevents |
| Duplicate appearances | 0 | PK prevents |
| Finished matches with empty team ID | 0 | metadata check |
| Finished matches with 0 stored games | 0 | usually failed state rows |
| VALIDATED series with 0 games | 0 | must be 0 |
| VALIDATED series with 0 player rows | 0 | informational |
| Player rows with empty player_id or name | 0 | must be 0 |
| Player rows on non-finished matches | 90 | informational (live rows possible) |
| Games with negative scores | 0 | must be 0 |
| Finished games with tied score | 10 | review |
| Player rows with kills/deaths/assists < 0 | 0 | must be 0 |
| Team rows without GRID ID | 0 | must be 0 |
| Player team appearances without match | 0 | must be 0 |

## Identity rules applied

- GRID series ID is the match key; GRID game number is the map key; GRID player ID and team ID are entity keys.
- A team rename updates `teams.name`; the same name with a different GRID ID stays a separate team (no abbreviation merge).
- A player nickname with several GRID IDs stays separate (lookup prefers exact name, then the ID with most stored rows).
- `player_team_appearances` means observed in a stored match, not an official roster announcement.
- Legacy Series State lacks damage/headshots/first-kill/time fields; those values stay 0/null and metrics show `—` instead of invented values.

## Known limitations

- 323 discovered series have no Series State (`seriesState missing`) and 20 are not finished.
- No provider field for ACS, KAST, Rating, official standings or brackets.
- Windows: backfill data covers 2022-05 onward; before that is OUTSIDE GRID HISTORICAL COVERAGE.
- Coverage status: **PARTIALLY COMPLETE**.
