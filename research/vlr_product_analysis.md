# VLR.gg Product Analysis (Reference Only)

Date: 2026-12-29

## Method and legal boundary

VLR.gg is the product and interface reference. Its Terms of Service prohibit
automated access and systematic data collection. This project does **not**
scrape, crawl, frame, proxy or call any VLR page or API. No VLR data is stored
or republished.

This analysis uses the product brief supplied by the owner and the public
description of VLR's visible sections (home, matches, events, rankings, stats,
team profiles, player profiles, match pages). The bot links to a VLR match page
only when an administrator saves an exact verified URL with
`/vct admin set-vlr`.

## Product sections studied

| Section | What VLR shows | What ArrowWee's keeps | Discord adaptation |
|---|---|---|---|
| Home | Live/upcoming/results, events, news, discussions | Live, upcoming, events, recent results | One persistent dashboard message with sections and quick-nav buttons |
| Matches | Schedule, live status, scores, event, stage, VOD | Approved VCT schedule, live status, FINAL history, official stream links | Persistent match cards + ephemeral match panels |
| Events | Tournament list, tiers, regions, dates, teams, brackets, standings | Upcoming major VCT events, dates, region, type, teams, schedule, stored results | `/vct events` and `/vct event` with 8 pages |
| Rankings | World/regional rankings, rating history | ArrowWee's Power Ranking per region from stored results | Clearly labelled proprietary rating, no official claim |
| Statistics | Filters for tier, region, period, agent, map, metric | Metric, region, map, agent, period; min sample size | `/vct stats` with 5 select menus |
| Team profile | Matches, roster, staff, rating, record | Matches, record, map stats, players, events, linked GRID roster | `/vct team` with 9 buttons/pages |
| Player profile | Name, country, team, agents, maps, events | Nickname, current GRID team, stats, agents, maps, teams, events | `/vct player` with 9 buttons/pages |
| Match page | Overview, performance, economy, logs, maps, streams | Overview, maps, structured player stats, performance, economy snapshot | Scorecard pages with map selector and navigation |
| News/discussions | Editorial and community posts | Not included | Out of scope; no authorized source |

## Match page tabs mapped to GRID Open Access

| VLR tab | GRID Open Access data | ArrowWee's state |
|---|---|---|
| Overview | Series State teams, score, maps, duration, schedule | COMPLETED AND TESTED |
| Performance | Kills, deaths, assists, first kill flag, damage, headshots raw count | COMPLETED WITH DATA LIMITATIONS (no ACS/KAST/Rating) |
| Economy | End-of-map money, loadout value, net worth | COMPLETED WITH DATA LIMITATIONS (no round-by-round economy) |
| Logs / round details | No round event log in Series State | NOT SUPPORTED with clear unavailable message |
| Kill matrix / clutches | Not provided on Open Access | NOT SUPPORTED |
| Streams / VOD | GRID series stream URL + verified official channel list | COMPLETED WITH DATA LIMITATIONS (no match VOD URLs unless GRID supplies one) |
| External VLR page | Admin-verified exact URL | COMPLETED WITH EXTERNAL AUTHORIZATION (admin must verify) |

## Design choices

- Discord-native embeds with structured fields replace Markdown pipe tables.
- One persistent message per match and one persistent dashboard message; edits
  in place instead of channel flooding.
- Detailed panels are ephemeral so the public channel stays readable.
- Buttons, select menus and modals replace typed IDs wherever possible.
- Unavailable fields show an explicit unavailable note instead of invented values.
