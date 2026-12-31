# Storage Benchmark

Generated: 2026-12-31 18:18 UTC from the local full-history test database.

## Database size

- SQLite file size: **53.94 MB** (56,557,568 bytes) for 7225 discovered series / 6879 validated series.
- Gzip backup size: **15.28 MB** (16,020,207 bytes), compression 28.3% of DB file.
- FadeHost Free disk limit: 3 GB. Supabase Free DB limit: 500 MB. Both are far above this measured size.

## Row counts

| Table | Rows |
|---|---:|
| matches | 7,225 |
| games | 16,272 |
| player_stats | 163,173 |
| tournaments | 534 |
| teams | 573 |
| players | 3,277 |
| player_team_appearances | 69,188 |
| series_ingest | 7,225 |
| history_partitions | 56 |
| reminders | 0 |
| cache_entries | 0 |
| delivery_log | 0 |

`dbstat` virtual table was not available in this SQLite build; file size and row counts above are measured.

## Query latency (median of 3 local runs)

| Query | Median ms | Returned data |
|---|---:|---|
| player_profile aspas | 56.3 | yes |
| team_profile FUT | 232.9 | yes |
| compute_power_rankings World | 149.9 | yes |
| stats_explorer kd/All | 1665.0 | yes |

## Growth estimate

- Measured ~8 KB per validated series (DB + indexes).
- Incremental growth per year (about 1,500–2,500 series) is tens of MB; 3 yearly backups stay far below the 3 GB FadeHost disk.
- No raw API JSON, images or video are stored; cache capped at 300 entries.

## Backup/restore test

- `create_backup` → gzip → `restore_backup` into a separate temp DB: **PASSED** (integrity_check = ok).
- Restored row counts match live counts: {'matches': 7225, 'games': 16272, 'player_stats': 163173, 'series_ingest': 7225}.
- Automatic backup task runs on startup and every 24 h, keeps newest 3 files in `backups/`.
