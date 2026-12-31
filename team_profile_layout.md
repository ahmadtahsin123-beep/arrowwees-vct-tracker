# Team profile layout

Native embed with an optional team logo thumbnail
(`vct_bot/panels.py: render_team_panel`). No attached PNG.

## Header / branding

- `embed["thumbnail"] = {"url": profile["logo"]}` when GRID `logoUrl` exists
  and starts with `http(s)://`. If it is missing, the embed shows text only.
- Title: `🛡 <NAME> — TEAM PROFILE` (or the page name).
- Colour: VCT red.

## Overview page

- `🏆 **<NAME>** (<SHORT>) · 🌍 <REGION>`
- Record: wins–losses and win rate; recent form (`W L W ...`)
- All stored matches: series and maps, map win rate
- Power ranking when available (marked proprietary, not official)
- Next match and last result when stored
- "Data coverage" field with the coverage note
- Footer: `Data: GRID Open Access · stored VALORANT matches`

## Pages (buttons, stable IDs `vct:teamnav:<page>`)

| Page | Content |
|---|---|
| Overview | Above |
| Upcoming | Next stored matches for the team with status and times |
| Previous | Recent finished matches with W/L mark, score, event, date |
| Roster | GRID player-team links (on demand); marked as linked roster, not a starting five |
| Performance | Record, form, streak, monthly form, power rank, map performance, best/weakest maps (min 3 maps), events |
| Map Stats | Per-map played, W–L, win rate, rounds won–lost |
| Player Stats | Per-player maps, K/D, ADR, K/D/A, top agent |
| Events | Events with stored match counts |
| Compare / Follow | Compare modal; follow toggle |

## Honest limits

- Statistics come from stored finished matches, not official league tables.
- No roster is invented when GRID has no player-team links.
- Upcoming fixtures with TBD teams may appear under the event, not the team.
