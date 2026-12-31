# Discord embed design standard

## Limits respected

- Embed title: 256 characters.
- Embed description: 4096 characters (`DISCORD_DESC_LIMIT = 4000` used).
- Field name 256, field value 1024, max 25 fields per embed.
- Footer 2048 characters.
- Select menu: max 25 options; buttons per row: max 5; rows: max 5.

## Standard structure

1. Clear title in capitals with one topic emoji (for example `🏆 VCT EMEA KICKOFF`).
2. Short description with bold team names and plain scores.
3. One block per match, event, player or map, separated by a blank line.
4. Structured embed fields for player and team sections. No Markdown pipe
   tables (`| a | b |` does not render as a table in Discord).
5. Footer: data source, delay, last update, timezone.
6. Timestamp: embed timestamp shows data build time.

## Colours

| State | Colour |
|---|---|
| Live | `0xE0464B` (red) |
| Upcoming | `0x3B82F6` (blue) |
| Final result | `0xD4A017` (gold) |
| Stale data | `0xF59E0B` (amber) |
| Player / ranking / stats | `0x8B5CF6` (purple) |

## Text rules

- Bold team names: `**Team Alpha**`.
- Scores stay real text: `Team Alpha 1 — 0 Team Bravo`.
- Discord timestamps use `<t:unix:F>` or `<t:unix:R>`; IST time also shown as
  plain text (`fmt_ist`) because Discord shows each user's local timezone.
- No raw source notes in the main body; keep them in the footer or an
  information field.
- Do not invent metrics. ACS, KAST, Rating and headshot-kill % are not provided
  by GRID Open Access and are not shown.

## Mobile readability

- Short lines; one idea per line.
- Team names stay at the start of a line.
- Long lists are split by pagination, map select or team select.
- No wide tables and no tiny text inside raster images.
