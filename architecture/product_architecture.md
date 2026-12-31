# Product Architecture — Phase 6

## Modules added (kept flat to avoid complexity)
- `vct_bot/intelligence.py` — team form, H2H, player form/consistency, agent meta, map intelligence, weekly digest.
- `vct_bot/product_store.py` — additive tables and helpers: user prefs, pick'em predictions, champion picks, MVP votes, analytics events, recent views, notification dedup.
- `vct_bot/product_service.py` — data gathering for `/vct me`, Pick'em, MVP candidates, analytics summary, reports.
- `vct_bot/product_panels.py` — pure renderers (testable without discord.py): meta, maps, h2h, report, digest, me, pick'em, MVP, admin analytics.
- `vct_bot/product_ui.py` — Discord views: `PickemView`, `MeView`, `MvpView` (owner checks).
- `vct_bot/entitlements.py` — tier/feature checks and local override simulation.
- `vct_bot/components_v2.py` — Components V2 dashboard (`LayoutView`, `Container`, `TextDisplay`, `Separator`, `ActionRow`).

## Existing modules reused
- `database.py` — creates product tables in `Database.__init__` via `product_store.ensure_schema` (additive, idempotent, safe while backfill writes).
- `platform.py` — shared GRID cache (now counts hits/misses), attaches team form and player insights to profile data.
- `analytics.py` — existing profiles, compare, rankings, stats, search.
- `bot.py` — new commands, dashboard opener, digest loop, followed-team notifications, admin tools.

## Data flow
1. Discord interaction → bot command/view.
2. Analytics/store functions read the same SQLite DB the historical worker writes to (WAL mode).
3. GRID is never called per profile view for historical stats; only existing cached Central Data roster/search calls remain.
4. Analytics events are written as tiny aggregate rows (`kind`, `ref`) — no message content or personal data.

## Constraints protected
- One database, one GRID client, one cache.
- No destructive migration; only `CREATE TABLE IF NOT EXISTS` and indexes.
- Backfill loop unchanged; new work runs inside existing poll/digest tasks with small budgets.
