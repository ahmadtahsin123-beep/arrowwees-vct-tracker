# Match Message Design

Status: **COMPLETED WITH FIXTURE TESTS**; Discord rendering and edits are
**NOT LIVE TESTED** because the bot is not deployed.

## One message per match

Each approved match gets one persistent Discord embed in `#vct-live-centre`.
When the match becomes live, changes maps/scores, or finishes, the bot edits
the same message. `matches.message_id` connects the database record to that
message. A content hash skips edits when nothing visible changed.

## Embed identity

- Colour: VCT red `0xE0464B` for live/footer identity, blue `0x3B82F6` for
  upcoming, gold `0xD4A017` for final, amber `0xF59E0B` for stale live data.
- Footer: `ArrowWee's VCT Live Centre · <STATUS>`.
- Event name is cleaned from GRID's tournament name and shown in uppercase,
  e.g. `VCT AMERICAS KICKOFF` or `MASTERS SEOUL`.
- No location is invented. GRID's Central Data query does not supply a venue
  field in this build, so no fake city/venue is added.

## Upcoming template

- Region, format (`BO3`/`BO5` from GRID format short name), teams.
- Match date and start time: IST, UTC and a Discord localized timestamp.
- Status (`UPCOMING`, `POSTPONED`, `CANCELLED`).
- Discord relative countdown `<t:unix:R>`.
- Data source line: `Riot Games Open Access powered by GRID · delay about 5 min · updated ...`.
- Buttons: `📊 FULL SCORECARD`, optional `📺 OFFICIAL BROADCAST`, optional
  `🔎 VLR MATCH PAGE` only after admin verification.

## Live template

- Title starts with `< LIVE MATCH >`.
- Region and format.
- Series score for both teams.
- Current map number and current map score.
- Map summary: finished maps show final round scores; the current map shows
  `LIVE — score`; unstarted maps say `Not started`.
- Series progress sentence using verified series score only.
- Data status line with update timestamp.
- Buttons: `📊 FULL SCORECARD`, `📺 WATCH LIVE` (when a verified official URL
  exists), optional `🔎 VLR MATCH PAGE`.
- Round-by-round details are not shown. They are not queried and would not be
  invented.

## Final template

- Title starts with `< FINAL RESULT >`.
- Final series score and winner from verified state.
- Map results list.
- Series result sentence.
- Data status line.
- Buttons: `📊 FULL SCORECARD`, optional verified `🔎 VLR MATCH PAGE`, and
  `📺 OFFICIAL REPLAY` linking to the verified official YouTube channel (or a
  GRID series stream URL if present). No invented match VOD URL is used.

## Stale or missing data

If a live Series State fetch fails or the state is older than the stale
threshold, the bot keeps the last verified score and shows:

```text
⚠ LIVE DATA DELAYED
Last successful update: <UTC time>
```

If a score or player statistic is absent, it says unavailable or uses `—`.
No value is invented. The match record and Discord message are never deleted
on an API error.

## Delivery behaviour

- A new message is published only when no `message_id` exists.
- Edits happen once a minute at most per live match through the poll loop.
- If a message is manually deleted, the bot creates a replacement for the
  record, but normal operation never deletes completed matches.
- Discord API rate limits are handled by the discord.py library; the bot only
  edits when the rendered hash changes.

## Fixture checks

`test_parse_fixtures_and_render` and
`test_live_to_final_persistent_message_history_and_scorecard` verify:
upcoming fields, IST/UTC strings, 5-minute delay text, live map/series text,
WATCH LIVE label, final winner/map results, history retention, no repeated edit
for unchanged live state, and no VLR button without verification.
