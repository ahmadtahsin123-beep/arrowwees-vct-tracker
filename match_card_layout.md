# Match card layout

Native embeds only (`vct_bot/render.py: render_match_card`). No PNG, no GIF.
The persistent channel message is edited in place when data changes. A new
message is posted only when no message exists or the old one was deleted.

## Live card

- Title: `< LIVE MATCH >` on the first line, then `🏆 VCT <EVENT>`.
- Colour: live red (amber when the data is stale).
- Body:
  - `🟢 LIVE NOW · REGION · FORMAT`
  - Bold team names with the series score (`Team A 1` / `Team B 0`)
  - Current map block with the current map score
  - Map summary: one line per map (LIVE for the running map)
  - Series progress line (`Team A leads 1-0.`)
  - Data status: source, delay, updated relative time, or a delayed warning
- Footer: `ArrowWee's VCT Live Centre · 🟢 LIVE`
- Thumbnail: first verified team logo, if GRID gives one.
- Buttons: FULL SCORECARD, PLAYERS, PERFORMANCE, ECONOMY, WATCH LIVE, VLR MATCH PAGE.

## Upcoming card

- Title: `🏆 VCT <EVENT>`.
- Body: region, format, teams, match date, start time in IST and UTC, local
  Discord time, status, countdown (`<t:...:R>`), data status.
- Buttons: FULL SCORECARD, PLAYERS, PERFORMANCE, ECONOMY, OFFICIAL BROADCAST,
  VLR MATCH PAGE.

## Finished card

- Title: `< FINAL RESULT >` then `🏆 VCT <EVENT>`.
- Body: completed status, region, format, series score, winner, map results
  (for example `ASCENT — 13:9`), series result line, data status.
- Buttons: FULL SCORECARD, PLAYERS, PERFORMANCE, ECONOMY, OFFICIAL REPLAY,
  VLR MATCH PAGE. Completed messages are preserved.

## Live indicator

A plain `🟢 LIVE NOW` line and red accent. No animation, so no CPU cost for
GIF frames and no re-upload on each score change.

## Scorecard (opened by FULL SCORECARD)

- Ephemeral, interactive, page per map plus series summary, performance and
  economy views.
- Map select menu and Previous/Next Map buttons; stable `custom_id` values
  (`vct:mapnav:<match>:<map>`, `vct:view:<match>:<page>`, `vct:summary:<match>`).
- Player data uses structured embed fields per player inside a team block
  (`K/D/A`, `ADR`, `KPR`, `DMG`, `DT`, `HS`, `FK`). No pipe tables.
- Values not supplied by GRID (ACS, KAST, Rating, HS%) are not shown.
