# Statistics Explorer

Existing `/vct stats` remains the interactive explorer (dropdowns: metric, region, map, agent, period; min maps threshold; KD/ADR/KPR/APR/FK/HS/agent usage). Phase 6 adds:
- `intelligence.agent_meta` and `intelligence.map_intelligence` for leaderboards by agent and map (pick rates, win rates, ADR, K/D).
- `/vct compare` for teams and players (existing, full stored history).
- `/vct h2h` for team history.

Sample sizes are shown on every Phase 6 panel and the default minimum maps threshold (`VCT_STATS_MIN_MAPS`, default 2; meta uses ×5 = 10 maps) prevents two-map leaders. Team/agent/map leaderboards beyond the existing explorer are accessed through `/vct meta`, `/vct maps`, `/vct h2h`, `/vct rankings`; a single combined team leaderboard screen is PARTIALLY IMPLEMENTED (Power Ranking covers team strength; map/agent tables show teams on those surfaces).

Data limits: no ACS, KAST, Rating, headshot-kill %, clutches or first deaths. HS is raw count only.
