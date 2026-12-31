# Team Intelligence

Status: core IMPLEMENTED AND TESTED; image charts DESIGNED FOR FUTURE RELEASE.

## In profile
- Overview: name, region, record, win rate, map total, recent form, ranking, coverage block.
- Performance tab: monthly form lines (last 12 months with matches, last 6 shown), current streak, best and weakest maps (minimum 3 maps), map performance, events, Power Ranking (proprietary).
- Map Stats, Player Stats, Roster (GRID linked roster), Upcoming, Previous, Events, Compare, Follow.
- `platform.get_team_data` attaches `form_timeline = intelligence.team_form(...)`.

## New commands
- `/vct h2h team_a team_b`: series wins, map wins, map breakdown, recent meetings, player stats in meetings. Tests cover 2 meetings and unknown team.
- `/vct report kind:Team name:`: summary, form bars, map strength bars, events.

## Agent composition analysis
Implemented through `/vct meta` (top 5-agent lineups per map/side with counts and share). Team-specific composition breakdown is not a separate tab yet (PARTIALLY IMPLEMENTED).

## Data limits
- No official standings, trophies, bracket paths, transfer announcements or confirmed starting fives in GRID Open Access.
- Historical match appearances are not roster membership.
- Legacy Series State has inconsistent series-level vs map-level team naming on a few old series (found in audit, e.g. series 899137). Map/agent win rates use player-pick rows; team series records follow stored series winner IDs. Documented in `../historical_data/data_quality_report.md`.
