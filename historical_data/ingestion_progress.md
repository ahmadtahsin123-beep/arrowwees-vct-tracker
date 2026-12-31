# Ingestion Progress

Generated: 2026-12-31 18:18 UTC (local test run).

- Elapsed local run: **4937.9 s**.
- Partitions finished: **56/56**.
- Discovered series: **7225** (GRID totalCount sum: 7228).
- VALIDATED: **6879**; FAILED: **323**; UNSUPPORTED: **20**; PENDING: **0**.
- Coverage: **95.2%**.

## Production

- After Redeploy, the bot runs the same engine automatically in its 15-minute sync loop (≤4 discovery pages, ≤300 series / 140 s per cycle).
- Progress is visible with `/vct admin backfill status` and `/vct admin backfill coverage`.
- State is saved in `history_partitions`, `series_ingest`, and `settings.history_cursor`; restarts resume without duplicates.
- Production backfill has NOT been run yet in this session (FadeHost panel access unavailable). Its numbers will be its own; this local run proves the engine and gives measured storage.

## Resume / retry rules

- `FAILED` series retry after 1 h, 6 h, 24 h, then 72 h; `seriesState missing` remains unavailable.
- `/vct admin backfill retry` clears retry times; `/vct admin backfill start` resumes paused partitions.
