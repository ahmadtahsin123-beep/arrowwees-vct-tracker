# Cache Strategy

The shared cache is the SQLite table `cache_entries`. It is shared by all
Discord users of the bot (server-side), survives restarts, and never stores raw
GraphQL payloads.

## Policy

- Maximum entries: 300 (`Database.CACHE_MAX_ENTRIES`). When exceeded, the
  oldest-updated rows are deleted.
- Every entry has `expires_at`. Expired rows are deleted on read and on write.
- Values are JSON. Secrets are never cached.
- `Database.cache_get`, `cache_set`, `cache_clear`, `cache_count` implement the
  store. `/vct admin cache` can clear it or force a dashboard refresh.
- On a GRID error nothing is cached; the panel falls back to stored data.

## TTLs

| Key pattern | TTL | Reason |
|---|---|---|
| `grid:teams:search:*` | 1 hour | Team search rarely changes |
| `grid:team:<id>` | 6 hours | Team identity/logo |
| `grid:players:search:*` | 1 hour | Player search rarely changes |
| `grid:player:<id>` | 6 hours | Player identity/current team |
| `grid:roster:<team_id>` | 6 hours | Linked roster |
| `grid:events:list` | 6 hours | Upcoming events list |
| `grid:events:search:*` | 6 hours | Event metadata search |
| `grid:event:series:<event>:<start>:<end>` | 10 minutes | Event schedule |

## Request control

- Central Data requests are spaced by 3.1 s in `GridClient` (limit: 20/min).
- Series State polling keeps its existing per-series spacing (limit: 6/min per
  series).
- Dashboard refresh is bounded by `VCT_DASHBOARD_INTERVAL_SECONDS` (default
  300 s, minimum 120 s) and skips edits when the render hash is unchanged.
- Discovery is every 15 min, polling every 60 s (existing behaviour).

## Why not Redis / a new database

The workload is small (one bot, tens of matches, occasional profile clicks).
SQLite WAL with a bounded JSON cache meets the requirement with zero added
infrastructure or cost on FadeHost's free plan.
