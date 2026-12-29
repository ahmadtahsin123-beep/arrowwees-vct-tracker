# Team Profiles (`/vct team`)

## Behaviour

`/vct team team:LOUD` (autocomplete from stored teams) opens an ephemeral team
panel. If no stored match exists, the bot searches GRID Central Data for the
team and opens an identity panel with an empty-stat state. Multiple similar
teams are returned through `/vct search query:` where the user picks one.

## Pages and buttons

| Button | Content | Source |
|---|---|---|
| Overview | Name, short name, region, logo, record, form, Power Ranking, next match, last result | Stored matches + GRID team |
| Upcoming | Stored upcoming/live matches | Stored |
| Previous | Recent finished results | Stored |
| Roster | Players linked to the team in GRID | GRID `players(teamIdFilter)`, cached 6 h |
| Performance | Record, form, map stats, events, Power Ranking | Derived from stored matches |
| Map Stats | Per-map wins/losses and rounds | Stored games |
| Player Stats | Player aggregates from stored matches | Stored player rows |
| Compare | Modal to compare with another team | Derived |
| Follow Team | Add/remove team from `/vct favorites` | SQLite favorites |

## Data limitations

- GRID Open Access does not provide team rating, staff, or starter/bench status.
- The roster page lists every player GRID links to the team (for example 10
  players for LOUD). It is labelled as a linked roster, not a confirmed
  starting five. No roster is invented from old match data.
- Statistics cover stored approved VCT matches only. The sample size is shown.
- Power Ranking is proprietary and labelled as not official.
- Future fixtures with `TBD` teams do not appear under a specific team until GRID
  assigns teams.

## State

COMPLETED WITH DATA LIMITATIONS.
