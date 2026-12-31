# Cache Strategy

- Single shared SQLite cache (`cache_entries`, TTL, max 300 entries) in `Database`; `PlatformService._cached` wraps GRID profile/roster/search/event calls.
- Phase 6 adds hit/miss counters (`settings` keys `counter_cache_hits`, `counter_cache_misses`), shown in `/vct admin analytics`.
- Historical analytics (team form, H2H, meta, maps, player form, reports, Pick'em scores) are computed from the local SQLite DB, not cached in the GRID cache; they do not call GRID.
- No per-user response cache; responses are ephemeral and correct after each new match.
- Cache entries expire automatically (`cache_get` checks `expires_at`) and the table stays bounded (oldest evicted above 300 entries).
