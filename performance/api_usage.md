# API Usage

- Historical analytics and Phase 6 features do not add GRID requests.
- Existing GRID usage unchanged: Central Data discovery/paging (~19 req/min), Series State history fetch (0.4 s spacing, 150/min, per-series gap 10.1 s), on-demand cached team/player/roster/search lookups with TTLs (15 min–1 h).
- Discord: all slash replies are ephemeral; cycles/buttons edit one message. Followed-team DMs are deduplicated per match/member. Periodic weekly digest only if admin enables it.
- No Discord REST polling beyond normal command responses; gateway intents remain default.
- Rate-limit errors from GRID still retry with exponential backoff; the local backfill log showed rate-limit sleeps and still completed cycles (coverage 95% at snapshot).
