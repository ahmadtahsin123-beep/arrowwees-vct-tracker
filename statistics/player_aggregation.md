# Player Aggregation

Code: `analytics.player_profile`, `analytics._aggregate_player_rows`,
`analytics.player_metrics`, `database.player_stat_rows`.

## Data source

`player_stat_rows(player_id or name)` joins `player_stats` → `games` →
`matches` for **all finished stored matches**. There is no 500-row cap and
no 90-day limit. Player identity = GRID `player_id`; nickname lookup uses
exact match first, then substring, then prefers the ID with the most rows.

## Totals (filtered set)

- `matches`: distinct match IDs.
- `maps`: distinct `(match_id, game_number)`.
- `wins`/`losses`: per distinct match, compare `winner_team_id` with the
  player's `team_id` in that match.
- Sums: kills, deaths, assists, headshots, damage, damage taken, first
  kills, rounds played.
- Derived: K/D, ADR, KPR, APR, FK per map, HS per map (raw).
- `first seen` / `last seen`: min/max `scheduled_at` in the filtered set.
- Team shown: most frequent `team_name` in the filtered set (historic team
  names are also listed in the Teams tab from `player_team_appearances` /
  `player_team_history`).

## Panels

- **Overview:** career totals, record, win rate, first/last appearance,
  active filter note, single coverage block.
- **Performance:** career metrics over the selected filter with match/map
  sample count and date range.
- **Recent:** per-match totals; `recent_limit` chosen by `/vct player recent`
  (5, 10, 20, 50, all). Recent list is independent of career totals; if more
  matches exist, the panel says so.
- **Agent pool:** maps per agent, usage % of selected maps, win rate, K/D,
  ADR per agent.
- **Maps:** maps played, map win rate, ADR, K/D per map.
- **Teams / Events:** from stored appearance history and match events
  (appearance, not official roster claim).

## Filters

`period` (all/current_season/previous_season/30d/90d), `event`, `region`,
`team`, `agent`. Filters apply to every metric in the profile and are shown
in the panel. "All career history" is the default and is not mixed with a
filtered view: selecting a filter recalculates the panel and labels it.

## Caveat

Before full backfill completes, the totals cover only VALIDATED stored
matches; the profile says the data is incomplete and shows coverage.
