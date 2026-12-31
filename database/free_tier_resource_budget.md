# FadeHost Permanent Free-Tier Resource Budget

Target: permanent Free plan (NOT the temporary 7-day trial): 256 MB RAM,
3 GB disk, 24/7, 1 GB/day traffic, 3-day logs. No paid Terminal tab, no paid
deploys, no upgrade.

## Measured/expected usage

| Resource | Limit | Design usage |
|---|---|---|
| RAM | 256 MB | Bot process small (previously ~16 MB); analytics use SQL aggregates instead of loading all rows; no raw payload cache in memory |
| Disk | 3 GB | DB tens of MB + ≤3 gzip backups (see `storage_benchmark.md`); logs small |
| Traffic | 1 GB/day | Outbound GRID requests + Discord websocket. History backfill uses ≤19 Central req/min and ≤150 Series State req/min (~0.05 KB each → <10 MB/day); Discord messages small; no images/video stored |
| CPU | shared free CPU | Batched SQLite writes; history fetch budget 140 s per 15-min cycle; yields every 25 requests |

## Workload priority per cycle

1. Bot uptime / Gateway.
2. Discord interactions.
3. Reminders (`poll` checks every 60 s).
4. Live match updates (only `live_feed=1` majors).
5. Incremental discovery/backfill of recent window (80 past-due per cycle).
6. Historical backfill (≤450 series / 240 s per 15-min cycle).

History budget is only a portion of the 15-minute cycle and awaits network
I/O between writes; commands and polling interleave during awaits.

## Trial transition

- The app never uses trial-only features (no Terminal, no extra plan
  resources, no paid database).
- Bulk backfill runs inside the normal bot task and continues on the free
  plan; if it is not finished before the trial ends, it resumes after
  restart from DB checkpoints with the same conservative rate limits.
- Backups run daily and are capped (3 × gzip DB).
- After backfill completes, the mix loop becomes light: one Central page
  set (window discovery) + incremental past-due polling per cycle.

## No trial dependency

No CPU/RAM/disk setting is raised for the trial. All limits are constants
in `vct_bot/ingestion.py` (discovery pages 4/cycle, series 300/cycle, time
budget 140 s) and `GridClient` (Central 3.1 s, Series State 0.4 s).
