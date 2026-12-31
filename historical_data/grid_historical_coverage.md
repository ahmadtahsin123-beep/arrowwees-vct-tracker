# GRID Historical Coverage — Verified Facts

Audit date: 2026-12-31. Source: live probes against GRID Open Access with the
project `GRID_API_KEY` (no secrets recorded here).

## Endpoints

- Central Data: `https://api-op.grid.gg/central-data/graphql`
- Series State: `https://api-op.grid.gg/live-data-feed/series-state/graphql`
- VALORANT title ID: `6`

## Verified date range

- First VALORANT series found in GRID: **2022-05-09** (series `562389`, data
  version `1.7`). Searches before May 2022 return no Open Access series.
- Older documentation said `2022-04-01`. That date is **not** a real match
  date; it was only a safe start boundary. It is replaced by `2022-05-01`
  (the start of the first month with data) in code and `.env.example`.
- `2020–2022` series total from Central Data: 113 series; 2022 Q2 had 62.

## Series State versions and field gating

GRID gates Series State fields by `dataVersion`. Requesting a newer field on
an older series returns `GRID GraphQL error: Requested field is only
available from version X`, not data. Verified versions:

| Period | Data version | Working query |
|---|---|---|
| 2022 | 1.7 ... | legacy |
| 2023 | 2.2 ... | legacy |
| 2024 | 3.4 ... | legacy |
| 2025 | 3.43 (3.29+) | mid |
| 2026 | 3.48 | full |

`GridClient.get_series_state()` picks the query by series year
(≤2024 legacy → 2025 mid → 2026+ full) and falls back on a version error.
Legacy query: `id, version, teams{id,name,won,score}, games{id,
sequenceNumber,map{name},teams{id,name,won,score,players{id,name,
character{name},kills,deaths,killAssistsGiven}}}`. It has no timestamps,
duration, forfeit flags, headshots, damage or first kills.

## Fields that do not exist in Open Access

ACS, KAST, Rating, headshot-kill %, clutches, first deaths, round-by-round
economy, brackets, official standings and official rankings are not in Open
Access. They are never stored or invented. Headshots/damage columns exist in
the schema for future sources but stay empty for GRID legacy/mid data when
the provider does not send them.

## Historical State availability

- Historical State uses the same Series State API; completed series return
  their final state.
- Some discovered series return `seriesState: null` ("seriesState
  missing"). Verified clusters: events such as `East United 3`,
  `Valorant EU: S2 Stage 3`, `Valorant East United S2 St2`, and a few
  Challengers splits. These are tracked as `FAILED` /
  "HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE" and never counted as
  stored statistics.
- Exact per-year numbers are in `current_coverage_audit.md` and
  `missing_data_report.md`.

## Rate limits (Open Access)

Published: Central Data 20 requests/min; Series State 180 requests/min
overall; Series State 6 requests/min per series.

Operating values in code (conservative):

- Central: 3.1 s between requests (~19/min).
- Series State: 0.4 s between requests (150/min).
- Per series: 10.1 s minimum gap.
- On HTTP 429 or GraphQL `rate limit` error: exponential backoff with jitter.
- Timeouts / connection errors: retry with backoff and log only.

## Other sources

- No VLR.gg scraping or hidden endpoints. VLR is interface reference only.
- No paid GRID products (Event/WebSocket/File Download).
- No other provider currently meets "free + explicitly permits automated
  historical storage" for VALORANT; see `data_quality_report.md`.
