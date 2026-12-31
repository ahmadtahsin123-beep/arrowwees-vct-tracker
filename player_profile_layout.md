# Player profile layout

Native embed only (`vct_bot/panels.py: render_player_panel`). No image is
attached; GRID Open Access does not provide player portraits, so there is no
thumbnail and no invented photo.

## Overview page

- Title: `🎯 <NAME> — PLAYER PROFILE`.
- Description:
  - `🎯 **<NAME>** · **<CURRENT TEAM>**`
  - Maps, matches, rounds; K/D/A; K/D, ADR, KPR, APR; first-kill maps,
    headshot count (raw), top agent
  - Record: wins–losses and win rate; first seen and last seen
  - Active filters when set
  - Data coverage note
  - Note that GRID does not provide real name, country, age or photo
- Footer: `Data: GRID Open Access · stored VALORANT matches`.

## Pages (buttons, stable IDs `vct:playernav:<page>`)

| Page | Content |
|---|---|
| Overview | Career summary above |
| Recent | Last stored match appearances with K/D/A, ADR, K/D, maps |
| Performance | Metrics, ArrowWee's Player Form, Consistency Index, formula notes |
| Agent Pool | Per-agent maps, usage, win rate, ADR, K/D, K/D/A |
| Maps | Per-map maps, win rate, ADR, K/D, K/D/A |
| Teams | Current GRID team plus teams seen in stored matches |
| Events | Stored event appearances (no placements invented) |
| Compare | Modal to compare with another player |
| Follow / Following | Toggle favourite for this user |

## Honest limits

- ACS, KAST, Rating, headshot-kill %, first deaths and clutches are not in
  GRID Open Access and are never shown.
- "Player Form" and "Consistency Index" are marked as proprietary ArrowWee's
  metrics, not official.
- If a player has no stored matches, the profile shows identity only and says
  that stats appear as matches are stored.
