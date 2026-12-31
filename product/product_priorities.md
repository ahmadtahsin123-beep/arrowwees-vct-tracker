# Product Priorities

1. **Data correctness first.** Historical backfill is running; Phase 6 code only adds tables (`CREATE TABLE IF NOT EXISTS`) and never migrates or deletes backfill data. Agents/maps are computed from stored GRID rows; unavailable fields are labelled, not invented.
2. **Keep the free plan.** One shared SQLite DB, one GRID client/cache, bounded inputs, SQL aggregates, no image generation, no new paid service.
3. **Working features over command count.** New commands: `/vct meta`, `/vct maps`, `/vct h2h`, `/vct report`, `/vct digest`, `/vct pickem`, `/vct me`, `/vct follow`, `/vct unfollow`, `/vct mvp`, plus admin `analytics`, `entitlement`, `digest_setup`.
4. **Safe defaults.** Pick'em locks at start time; all notifications opt-in; admin analytics aggregate counters only; entitlements all free.
5. **Clear blockers.** Fantasy, bracket UI, trivia and watch parties need separate design; bracket paths, round history, side splits, ACS/KAST/Rating are blocked by GRID Open Access data.
