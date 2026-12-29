# Statistics Explorer (`/vct stats`)

## Behaviour

`/vct stats` opens an ephemeral interactive panel with five select menus:

- **Statistic:** K/D, ADR, KPR, APR, FK maps, Total kills, Total assists, Total
  damage, HS per map (raw GRID count), Agent usage.
- **Region:** All, International, Americas, EMEA, Pacific, China.
- **Map:** All or any map present in stored data.
- **Agent:** All or any agent present in stored data.
- **Time period:** All stored, last 30 days, last 90 days.

Each change recalculates from stored GRID player rows and edits the same
ephemeral message.

## Sample size and accuracy

- Minimum sample: 2 maps per player by default (`VCT_STATS_MIN_MAPS`). Players
  below the minimum are excluded and the empty state explains the requirement.
- Every panel shows the formula and the number of matches/players in the sample.
- ACS, KAST, Rating, headshot-kill percentage and clutch statistics are not
  provided by GRID Open Access and are not calculated.
- HS counts are raw GRID headshot counts, not percentages.
- Filters for competition tier and minimum opponents are not separate select
  menus: tier is enforced by the competition filter at discovery, and opponent
  counts are not stored. This is marked as partial.

## State

COMPLETED WITH DATA LIMITATIONS (tier/opponent filters partial; unavailable
metrics blocked by API availability).
