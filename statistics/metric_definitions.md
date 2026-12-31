# Metric Definitions

All metrics come from stored, VALIDATED GRID data (`player_stats`, `games`,
`matches`). No metric is invented. If the provider field is missing (for
example legacy Series State has no damage), the value is shown as `—` or 0
where a raw count is appropriate, and the panel notes the limit.

## Match / map counting

- **Match appearances (player):** distinct finished `matches.id` where the
  player has at least one `player_stats` row. A map is never counted as a
  match.
- **Maps played (player):** distinct `(match_id, game_number)` rows.
- **Series record (team):** wins/losses from the final series result
  (`winner_team_id`, with score fallback). Map wins are never series wins.
- **Map win/loss:** from each game's `winner_team_id` or score comparison.

## Formulas

| Metric | Formula | Notes |
|---|---|---|
| K/D | kills / deaths | deaths = 0 → null (`—`) |
| Win rate | wins / (wins + losses) × 100 | one decimal |
| ADR | damage dealt / rounds played | only when damage > 0 and rounds > 0; legacy rows may be `—` |
| KPR | kills / rounds | |
| APR | assists / rounds | |
| FK / map | first_kill maps / maps | `first_kill` is 1/0 per player-map; legacy rows may be null → not counted |
| Agent usage % | maps on agent / total maps in the selected filter × 100 | per-map count |
| Agent win rate | maps won on agent / maps on agent × 100 | |
| Map win rate | maps won / maps played on that map × 100 | |
| HS count | raw GRID `headshots` sum | **raw count, not a %**; zero/absent in legacy data |
| Power ranking | start 1000; expected = 1/(1+10^((opp−rating)/400)); change = 32×(result−expected) | ArrowWee's Power Ranking, not official |

## Not provided by GRID Open Access

ACS, KAST, Rating 2.0, headshot-kill %, clutches, first deaths, round-by-round
economy, official brackets and official rankings. They are not calculated or
estimated. Headshot percentage is not derived from headshots/kills because
GRID's field semantics for legacy data are not documented; it is shown only
as a raw count.

## Sample / coverage

Every profile shows the number of matches/maps used and a coverage block
built from the database: period, matches, maps, player appearances and
Series State coverage %. A profile with incomplete coverage says
"Historical data currently incomplete".
