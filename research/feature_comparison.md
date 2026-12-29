# Feature Comparison — VLR.gg vs ArrowWee's VCT Tracker 2.0

States: COMPLETED AND TESTED · COMPLETED WITH DATA LIMITATIONS ·
PARTIALLY IMPLEMENTED · BLOCKED BY API AVAILABILITY · BLOCKED BY EXTERNAL
AUTHORIZATION · NOT SUPPORTED.

| VLR feature | Current bot before upgrade | Required upgrade | Data source | Feasibility / state |
|---|---|---|---|---|
| Home feed | None | Persistent dashboard with Live, Upcoming, Events, Results, nav | Stored GRID + GRID tournaments | COMPLETED AND TESTED (unit), Discord view pending deploy |
| Match list/schedule | Text commands | Structured list with match select and match cards | GRID Central Data | COMPLETED AND TESTED (unit) |
| Live match centre | Text + card | Live card + emergency stale marker | GRID Series State (5 min delay) | COMPLETED AND TESTED |
| Completed results | Text list | Results panel + match history | Stored SQLite | COMPLETED AND TESTED |
| Match overview | Basic card | Overview page | GRID Series State | COMPLETED AND TESTED |
| Map selector + prev/next | Yes | Preserved and extended | Stored Series State | COMPLETED AND TESTED |
| Player scorecard | Pipe table (poor) | Structured fields, one block per player | Stored Series State | COMPLETED AND TESTED |
| ACS / KAST / Rating | Explicitly absent | Must stay absent | Not in GRID Open Access | BLOCKED BY API AVAILABILITY |
| HS% | headshots/kills (can exceed 100%) | Replaced with raw GRID headshot count | GRID `headshots` is not headshot kills | COMPLETED WITH DATA LIMITATIONS |
| Economy tab | None | End-of-map money/loadout/net worth | Series State fields | COMPLETED WITH DATA LIMITATIONS (no round economy) |
| Round logs / kill feed | None | Unavailable message | Not in Series State | NOT SUPPORTED |
| Multikills / clutches | None | Not shown (GRID multikills empty for VALORANT sample) | Not reliable on Open Access | BLOCKED BY API AVAILABILITY |
| Team profile | Text match list | `/vct team` with 8 pages, follow, compare | Stored matches + GRID team/roster | COMPLETED WITH DATA LIMITATIONS |
| Current roster | None | Roster page from GRID player-team links | GRID `players(teamIdFilter)` | COMPLETED WITH DATA LIMITATIONS (starter status not provided) |
| Previous rosters | None | Match-history team list on player profile | Stored matches | PARTIALLY IMPLEMENTED (only stored window) |
| Team rating / official ranking | None | ArrowWee's Power Ranking | Derived from stored GRID results | COMPLETED WITH DATA LIMITATIONS (proprietary, not official) |
| Player profile | None | `/vct player` with 8 pages, follow, compare | Stored stats + GRID player | COMPLETED WITH DATA LIMITATIONS (no real name/country/photo) |
| Player age/nationality/photo | None | Show only if permitted | Permission denied on Open Access | BLOCKED BY API AVAILABILITY |
| Agent pool | None | Agent usage stats per player | Stored Series State | COMPLETED AND TESTED |
| Map performance | None | Team and player map stats | Stored Series State | COMPLETED AND TESTED |
| Event centre | None | `/vct events`, `/vct event` with 8 pages | GRID tournaments + stored matches | COMPLETED WITH DATA LIMITATIONS |
| Tournament bracket | None | Honest unavailable page | No bracket graph in GRID OA | BLOCKED BY API AVAILABILITY |
| Official standings | None | Derived standings labelled unofficial | Derived from stored results | PARTIALLY IMPLEMENTED (only stored finished matches) |
| Event schedule | None | Stored + GRID series by tournament name | GRID Central Data | COMPLETED AND TESTED (live API check) |
| Statistics explorer | None | `/vct stats` with metric/region/map/agent/period | Stored player rows | COMPLETED WITH DATA LIMITATIONS |
| Tier / min opponent filters | None | Not offered as separate filters | Tier = approved filter; opponent counts not stored | PARTIALLY IMPLEMENTED |
| Clutch stats | None | Not shown | Not in GRID OA | BLOCKED BY API AVAILABILITY |
| Team compare | None | `/vct compare` + Team Compare button | Stored matches | COMPLETED AND TESTED |
| Player compare | None | `/vct compare` + Player Compare button | Stored stats | COMPLETED AND TESTED |
| Favorites (teams/players) | None | Follow buttons + `/vct favorites` | SQLite per user | COMPLETED AND TESTED (unit) |
| Alerts | Role self-select panel | Preserved + `/vct alerts`, `/vct admin alerts` | Discord roles | COMPLETED AND TESTED |
| Personalized DM match alerts | None | Not implemented; role alerts remain | Discord | PARTIALLY IMPLEMENTED |
| Search / autocomplete | None | `/vct search`, modals, autocomplete | Stored + GRID cached | COMPLETED WITH DATA LIMITATIONS |
| Official streams | Verified regional channels | Kept, shown only when verified | config/streams.json + GRID streams | COMPLETED AND TESTED |
| Match VODs | None | Shown only if GRID supplies URL | GRID streams | PARTIALLY IMPLEMENTED |
| VLR match page link | Admin verified only | Preserved | External link | BLOCKED BY EXTERNAL AUTHORIZATION for automatic links |
| Betting / odds | None | Explicitly excluded | Prohibited | NOT SUPPORTED |
| News / discussions | None | Not included | No authorized source | NOT SUPPORTED |
| Pick'em | None | Not built | Not core | NOT SUPPORTED |
| Weekly summary | None | Not built | Not core | NOT SUPPORTED |
