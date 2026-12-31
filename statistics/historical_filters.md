# Historical Filters

## Period filter (`analytics.period_bounds`)

| Value | Meaning |
|---|---|
| `all` (default) | All stored finished matches (career) |
| `current_season` | Calendar year of the request time (UTC Jan 1 → next Jan 1) |
| `previous_season` | Previous calendar year |
| `30d` | Rolling 30 days before request time |
| `90d` | Rolling 90 days before request time |
| custom date range | API accepts start/end ISO in `period_bounds` callers; Discord commands currently expose the presets above and `/vct results days=N` |

A filter never changes the stored data; it only narrows the profile result
and is shown on the panel. Team profile keeps `all_time_played` separately.

## Other filters

- **Event:** case-insensitive substring on `event_name` or
  `tournament_name`.
- **Region:** `matches.region` exact (Americas, EMEA, Pacific, China,
  International, Unknown).
- **Team (player profile):** substring on the player's `team_name` in that
  match (historical team, not current roster).
- **Agent (player profile):** exact agent name.
- **Opponent (team profile):** substring on opponent name.
- **Map (team profile):** map statistics restricted to that map name.
- **Recent limit:** player recent matches 5/10/20/50/all; team recent list
  defaults to newest 12 and all matches are available through archive
  commands (`/vct results team=...`, `/vct match`).

## Archive queries (`/vct results`)

`Database.query_results(team, event, region, days, stage, limit)` searches
all stored finished matches (all tiers, no live-feed filter), ordered newest
first. `/vct match` first resolves a GRID series ID; otherwise it searches
stored matches by team/event text with an optional `date=YYYY-MM-DD` filter
and opens the scorecard if exactly one match matches.

## Live feed vs archive

The dashboard and upcoming lists show only `live_feed=1` (major VCT) events.
Historical filters and archive commands include lower-tier events stored in
history (`live_feed=0`).
