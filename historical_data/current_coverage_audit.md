# Current Coverage Audit — Phase 5

Generated: 2026-12-31 18:18 UTC (local full-history test database, not production).

## Why the old profiles were small (pipeline audit)

| # | Where data was lost | Finding | Fix in Phase 5 |
|---|---|---|---|
| 1 | Match discovery window | Production `VCT_DISCOVERY_BACK_DAYS=90` limited discovery to 90 days back | History partitions from 2022-05 with own discovery |
| 2 | Old history sync (`_sync_history`) | Slow, one 30-day window per cycle, budget blocked by failed rows | Resumable `HistoryBackfill` engine, cursor checkpoints, retry backoff |
| 3 | Series State field selection | Full query asks fields added in versions 3.48/3.29/3.10; old series return `Requested field is only available from version X` | Version-aware queries: legacy ≤2024, mid 2025, full 2026+, fallback on version error |
| 4 | Old Series State parsing | Parser assumed `startedAt`, `finished`, `forfeited`, `duration`, timestamps | `state_from_grid` infers missing fields; legacy games parsed |
| 5 | Analytics row cap | `analytics._rows_for_db` used `list_match_rows(limit=500)`; `all_stats_rows()` loaded everything in memory | SQL targeted queries over all finished matches; aggregate SQL |
| 6 | Tournament scope | Filtered discovery focused on major VCT only | Historical ingestion accepts all VALORANT series; live feed stays selective (`live_feed`) |
| 7 | Profiles showing 14 team / 23 player matches | Above causes combined: only ~90 days stored and only newest rows used | Full stored history in profiles + honest coverage block |

## Before backfill (production state reported in the task)

- `/vct team FUT`: 8W–6L from 14 stored matches.
- `/vct player aspas`: 23 matches, 55 maps, 903 kills, 782 deaths, 180 assists.
- These numbers were correct for the stored sample, not career totals. Production DB could not be inspected directly in this session (FadeHost panel login unavailable); the cause is confirmed in code and by the old env window.

## GRID VALORANT history in this database

- Earliest verified GRID VALORANT series: **2022-05-09**; this test run starts 2022-05-01.
- Monthly partitions: 56 total, 56 finished.
- GRID `totalCount` sum over partitions: **7228** series (all VALORANT returned by Central Data in range).
- Eligible discovered series stored in `series_ingest`: **7225**.
- Finished match metadata rows: **6882** (all matches rows: 7225).
- Earliest/latest finished match: **2022-05-09T17:00:00+00:00** → **2026-12-20T08:00:00+00:00**.

## State summary

| State | Series | Meaning |
|---|---:|---|
| VALIDATED | 6879 | fetched, normalized and stored (usable statistics) |
| FAILED | 323 | mostly HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE (`seriesState missing`) |
| UNSUPPORTED | 20 | Series State exists but series is not finished (cancelled/unfinished) |
| DISCOVERED (pending) | 0 | queued, not yet fetched |

## Coverage percentages

| Layer | Coverage | Value |
|---|---:|---|
| Match metadata (team IDs + date stored / discovered) | 100.0% | 7225/7225 |
| Historical Series State (VALIDATED / discovered) | 95.2% | 6879/7225 |
| Team/map statistics (VALIDATED with games / VALIDATED) | 100.0% | 6879/6879 |
| Player statistics (VALIDATED with player rows / VALIDATED) | 100.0% | 6879/6879 |

## Stored volume

- Maps stored: **16272** game rows across **25** distinct maps.
- Player-map stat rows: **163173**; distinct players: **3277**.
- Teams: **573**; tournaments: **534**; player-team appearance records: **69188**.
- Regions seen: EMEA, Pacific, Americas, International, China.

## By year

| Year | Discovered | State fetched + validated | Failed (state unavailable) | Unsupported (not finished) | Pending | Maps stored | Player appearances | Tournaments/events | Regions | Coverage |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2022 | 113 | 61 | 52 | 0 | 0 | 122 | 1220 | 4 | 2 | 54.0% |
| 2023 | 405 | 272 | 133 | 0 | 0 | 650 | 6558 | 12 | 4 | 67.2% |
| 2024 | 2592 | 2544 | 45 | 3 | 0 | 5774 | 58003 | 78 | 5 | 98.1% |
| 2025 | 2130 | 2059 | 65 | 6 | 0 | 4892 | 49002 | 73 | 6 | 96.7% |
| 2026 | 1985 | 1943 | 28 | 11 | 0 | 4834 | 48390 | 63 | 6 | 97.9% |

## Status

- Data completeness status: **PARTIALLY COMPLETE**.
- Discovered series without usable state are labelled HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE and are never counted as statistics.
- Production deployment still must run its own backfill after Redeploy; see `ingestion_progress.md`.
