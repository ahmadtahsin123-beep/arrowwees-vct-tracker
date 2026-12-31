# Agent Meta Intelligence

Status: IMPLEMENTED WITH DATA LIMITATIONS.

Command: `/vct meta [region] [map_name] [event] [days]`. Dashboard button **🧪 Meta** opens the unfiltered view.

## Metrics
- **Pick rate** = distinct maps where the agent was picked / all stored maps in the filter × 100. An agent picked by both teams counts once per map, so the value is a map presence rate (0–100%).
- **Pick win rate** = share of player-picks where the player's team won that map (row-based). This replaces the earlier map-count denominator, which over-counted mirrored agent picks.
- **K/D**, **ADR**, kills/deaths/assists per agent.
- **Top compositions**: each side's five agents in a stored map, deduplicated per `(match, game, team)`; incomplete lineups (not 5 agents) are dropped. Counts and shares over valid 5-player sides.
- Minimum maps threshold: `stats_min_maps × 5` (default 10 maps) for `/vct meta`.

## Filters and limits
Region, map, event, days. Sample size (maps and player-pick rows) is shown on every panel. GRID Open Access has no agent ban data, attack/defence splits or round-level events, so no tactical insight is manufactured. Changes over time can be explored with `days` and event filters; a dedicated trend chart is future work.
