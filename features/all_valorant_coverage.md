# All VALORANT coverage from GRID Open Access

## What changed

- The competition filter accepts every VALORANT series that GRID returns.
  Old behaviour (major VCT only) was the cause of the empty match list.
- Discovery window: 60 days forward, 45 days back. The minimums are enforced in
  code, so an old `VCT_DISCOVERY_DAYS=10` environment value cannot hide
  upcoming matches.
- Every match stores a type (`taxonomy`) and a region. Types are: Kickoff,
  Masters, Champions, Cup 1, Cup 2, Stage 1, Stage 2, VCT, Challengers,
  Game Changers, Qualifier, Premier, Collegiate, Other.
- Regions are: International, Americas, EMEA, Pacific, China, Unknown.
  "Türkiye" is matched to EMEA, "Korea"/"Japan"/"South East Asia" to Pacific,
  "LATAM"/"Latin America" to Americas.

## How it is organised in Discord

- **Dashboard:** Live, Upcoming (grouped by event when teams are still TBD),
  Upcoming Events (type order, then date), Recent Results with type tags.
- **`/vct events`:** all upcoming VALORANT events grouped under type headings
  (`KICKOFF`, `QUALIFIER`, ...). Open Qualifier tournaments from GRID Central
  Data are listed even before their series are published.
- **`/vct upcoming` and `/vct schedule`:** all future matches, not only major
  VCT. Rows with TBD teams are grouped by event with a count and next start
  time. Past matches are not shown as upcoming.
- **`/vct results`:** recent finished matches from every stored event.
- **`/vct event`:** schedule, results, derived standings, teams and statistics
  for any stored or GRID VALORANT event.

## Live GRID data check (2026-12-29, temp DB)

- 190 series in the 105-day window:
  - 65 VCT Kickoff series (31 VCT Americas, 34 VCT EMEA), teams
    `TBD-1`/`TBD-2`.
  - 125 qualifier/LCQ series from Europe, Türkiye, MENA, Korea, Japan,
    All SEA, LATAM South, LATAM Finals, Americas LCQ and Pacific LCQ.
- 119 past series were backfilled as finished in the first cycle; the rest
  fill in on the next cycle.
- 0 series exist in GRID for 2026-12-21 to 2027-01-13, so the list is empty
  in that gap. This is a GRID coverage limit.

## Limits

- GRID Open Access does not carry every match shown on VLR.gg. Only series
  that GRID has (mostly Riot/VCT events and their qualifiers) can appear.
- The bot does not scrape VLR.gg or use unofficial APIs.
- Kickoff series use placeholder teams until GRID replaces them with qualified
  teams.
- Admin blocklist still works. Set `"include_all_valorant": false` in
  `config/competitions.json` to return to the old major-VCT-only mode.

## State

COMPLETED AND TESTED (live GRID temp DB check + unit tests). UI panels were
rendered in tests; Discord click-through after deploy is reported in
`testing/production_test_report.md`.
