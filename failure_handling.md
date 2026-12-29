# Failure Handling

Status: **IMPLEMENTED AND FIXTURE TESTED**; live failure conditions have not
been observed against GRID or Discord yet.

| Situation | Handling |
|---|---|
| GRID API unavailable / timeout | Connection errors retry with exponential backoff; poll logs error, keeps last verified score and existing message; live card becomes stale after `VCT_STALE_SECONDS` (default 600). |
| GRID HTTP 429 rate limit | Waits for `Retry-After` (clamped) and retries; Central requests spaced 3.1 s; per-series Series State spaced 10.1 s; overall Series State spaced 0.35 s. |
| GRID 5xx | Retries with backoff (up to 4 attempts) and records last error for `/vct status`. |
| GRID auth failure (401/403) | Raises `GridAuthError` immediately; no infinite retry loop; `/vct status` shows the error without the key. |
| GraphQL errors | Raises `GridError` with the first error messages; discovery fails cleanly or poll records error. |
| Schedule changed | Discovery updates `scheduled_at`, resets the reminder to pending for the new time and logs `rescheduled`. |
| Match postponed | Series State not started after scheduled + 2 hours, or poll_active timeout: status `postponed`, reminder skipped, card updated. |
| Match cancelled | `/vct admin cancel` or absent from two complete discovery syncs: status `cancelled`, reminder cancelled. No message deletion. |
| Teams changed | Discovery refreshes team names/logos/IDs from Central Data; Series State names refresh on poll. |
| Live feed delayed | Open Access delay (about 5 min) is shown on every card; stale warning appears only when data is older than the threshold. |
| Match state missing | Poll error leaves existing scores and message in place; `Data unavailable` is shown when a value is genuinely absent. |
| Player stats unavailable | Scorecard shows `Player statistics unavailable from GRID for this map.` |
| Stale live data | `⚠ LIVE DATA DELAYED` and last successful update time shown; last verified score stays visible. Recovery clears stale flag. |
| Stream unavailable | Stream button omitted; no invented URL. |
| Discord rate limit | discord.py library handles rate limits; one message per match and hash-based edit deduplication reduce requests. |
| Discord send/edit failure | Delivery is logged; no crash. Reminder stays pending and retries; card edits retry on next poll. If a message was manually deleted, a replacement is posted for the record. |
| Bot disconnection | discord.py reconnects automatically; persistent views are re-registered in `setup_hook`. |
| Database failure | Startup creates/checks the SQLite schema; runtime exceptions are logged; use persistent disk and backups. |
| API key expiration | `/vct status` shows auth/error state; refresh the key in `.env` and restart. |
| No GRID key | Discovery returns `GRID_API_KEY is not configured`; scheduled loops are not started. No fabricated data. |

## Fixture verification

The API outage test removes Series State, confirms the last score `1-0` and
map score `8-6` remain, confirms `stale=1`, checks `LIVE DATA DELAYED` in the
card, then restores the fake API and confirms `stale=0` on recovery. The
Discord reminder failure test confirms the reminder is not marked sent and is
retried once.
