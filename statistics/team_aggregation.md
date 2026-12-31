# Team Aggregation

Code: `analytics.team_profile`, `analytics.compute_power_rankings`,
`database.team_matches`, `database.team_stat_rows`, `database.event_matches`.

## Data source

Teams are identified by GRID `team_id` (name changes keep one identity).
`team_matches(team_id, name)` returns every stored match (finished plus
upcoming/live) for that team, from all tiers, with no 500-row cap.

## Series metrics

- `played` = wins + losses on finished matches.
- `wins` / `losses` from series `winner_team_id` (score fallback via
  `_result_for_side`).
- `win_rate` = wins / played × 100.
- `form` = last 5 results (oldest → newest).
- `events` counts finished matches per event name.
- `region` = most frequent match region (fallback ranking region).
- `all_time_played` = finished matches without filters, shown next to the
  filtered count so a filter is never mistaken for career totals.

## Maps and players

- Map stats loop over `games` for each filtered finished match:
  maps played, wins, losses, win rate, rounds won/lost per map.
- Player stats use `team_stat_rows` restricted to the filtered match IDs:
  maps, rounds, K/D, ADR, first kills, top agent. Sorted by ADR then K/D.
  This is performance while playing for the team, not roster membership.
- Roster/history tab uses GRID roster for the current roster and
  `player_team_appearances` / `player_team_history` for appearance history
  (clearly separate from verified roster).

## Head-to-head and rankings

- Compare uses `db.team_matches` for both teams and computes their common
  finished matches from full history.
- Power ranking (`compute_power_rankings`) iterates all finished stored
  matches oldest first and applies the documented Elo-like formula. It is
  labelled "ArrowWee's Power Ranking", not an official ranking.

## Filters

`period`, `event`, `region`, `opponent`, `map` are accepted by
`platform.get_team_data`; period/event/region/opponent filter the series
set, `map` filters the map statistics table. Filters are recorded in the
profile's `filters` field and shown in the panel.
