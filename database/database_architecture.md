# Database Architecture

Decision: **keep one SQLite database** (`data/vct_tracker.sqlite3`, WAL mode)
as the single authoritative store. No Supabase, no MongoDB.

## Why SQLite (and not an external free database)

| Requirement | SQLite on FadeHost Free | Supabase Free | MongoDB Atlas Free |
|---|---|---|---|
| Cost | 0 | 0 | 0 |
| Extra account / pause risk | none | pauses after 7 days inactivity; bot activity may prevent it but not guaranteed | limited throughput |
| Storage | 3 GB disk | 500 MB DB | ~512 MB |
| Network egress | none (local file) | counts against limits | counts against transfer |
| Latency | local file | network per query | network per query |
| Backup | SQLite backup API + gzip | pg_dump via tools | mongodump |
| Ops | one file, already deployed | new service, pooler, SSL, migrations | new service |

Measured sizes after full local backfill are in `storage_benchmark.md`
(local test DB). The projected full history fits in tens of MB, far below
both FadeHost's 3 GB disk and Supabase's 500 MB. A second database would add
failure modes and split the source of truth without a storage need.

SQLite is designed to be the single authoritative store; PostgreSQL
migration is not needed. If a future storage limit is reached, the schema is
plain relational SQL and can be moved later.

## Schema layers

1. **Legacy live tables** (unchanged keys): `matches`, `games`,
   `player_stats`, `reminders`, `favorites`, `cache_entries`,
   `delivery_log`, `ingest_runs`, `settings`.
2. **Historical entities (Phase 5)**: `tournaments`, `teams`, `players`,
   `player_team_appearances`, `series_ingest`, `history_partitions`.
3. **Views/indexes**: `player_team_history`, indexes on scheduled_at,
   teams, players, names, event, ingest state.

`matches` gained: `tournament_id`, `season`, `stage`, `data_version`,
`ingest_state`, `source`, `live_feed`.

## Data storage rules

- Store normalized rows only. No raw API JSON, no images, no video, no
  duplicate series.
- `cache_entries` keeps small cached GRID profiles/responses with TTL and
  a 300-entry cap.
- All ingestion writes are idempotent (`INSERT OR IGNORE` / upserts by GRID
  ID) and batched in one transaction per series.
- Profile analytics use SQL filtering and SQL aggregation instead of loading
  all rows into Python memory.

## Connections

One `sqlite3.Connection` per process with `check_same_thread=False`, a
re-entrant lock, WAL journal, 30 s busy timeout. Historical writes are short
transactions. Backup uses a second connection through the SQLite backup API.
