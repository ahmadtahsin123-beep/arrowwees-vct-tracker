# Map Intelligence

Status: IMPLEMENTED WITH DATA LIMITATIONS.

Command: `/vct maps [map_name] [region] [event] [team] [days]`. Dashboard button **🗺 Maps** opens the overview; search results include map names that open a map detail panel.

## Overview
Per-map games, series and average total rounds; duplicates by letter case are merged (`Ascent` and `ascent` now count together; map names shown in title case).

## Detail (for one map)
- Best teams on the map: games and win rate; minimum `min_games` (default 5).
- Agent picks: maps, pick rate (maps with agent / all maps), pick win rate (player-pick rows whose team won), K/D.
- Top players by ADR (minimum 3 maps), K/D.
- Region split: series and games.
- Clearly states that attack/defence side splits and round history are not in GRID Open Access.

## Filters
Map, region, event, team, days. Team filter resolves the team name/ID and restricts to matches of that team. Tests cover overview, detail, empty region.
