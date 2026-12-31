# Deployment Guide — VCT Live Centre

## Topology

GitHub (`imok-01/arrowwees-vct-tracker@main`) → FadeHost free bot hosting
(`arrowwees-vct-tracker`) → Discord gateway (guild `1582701893808029729`).
No auto-deploy on push (free plan): a manual **Redeploy** in FadeHost is
part of every release.

## First-time / recreate checklist

1. Push repo to GitHub (private or public; FadeHost clones via GitHub App or URL).
2. FadeHost → Bots → Host a bot → Discord bot → from repository.
   - Name: `arrowwees-vct-tracker`
   - Discord bot token: paste into the token field (stored encrypted as `DISCORD_TOKEN`).
   - Plan: Free.
3. Environment variables (Settings → Environment variables):
   `GRID_API_KEY`, `DISCORD_GUILD_ID=1582701893808029729`,
   `VCT_CHANNEL_ID=1586000521301590141`, the five `VCT_*_ALERTS_ROLE_ID`s,
   optional `VCT_DISCOVERY_DAYS=45`, `VCT_DISCOVERY_BACK_DAYS=21` (90 used
   temporarily 2026-12-25 for historical backfill).
4. Deploy. Console must show: dependencies installed, `python main.py`,
   Gateway connected, "Synced /vct commands", "VCT Tracker online".
5. In Discord `#bot-commands`: `/vct status`, `/vct admin sync`.
6. In `#vct-live-centre`: `/vct admin setup-alerts` posts the role panel
   (already done 2026-12-25; do not re-post duplicates — check channel first).

## Release procedure (existing deployment)

1. Local: branch or direct `main` commits; compile-check
   (`python -m compileall vct_bot main.py`); run fixture tests.
2. Commit + push. Record previous production commit for rollback note.
3. FadeHost Overview → Redeploy (pull latest). Watch console to "online".
4. Post-deploy verification in Discord: `/vct status`, `/vct upcoming`,
   `/vct admin sync`; confirm counts/error fields sane.
5. Update `production_test_report.md` + changelog with the new commit.

## Commit history of record

| Commit | Production? | Note |
|---|---|---|
| `bd0e7b0` | superseded | Initial VCT Live Centre bot |
| `73fac20` | superseded | Fix GRID discovery date types (String vars) + `.env.example` |
| `c2ddedd` | superseded | 45d/21d discovery window; silent past-match backfill; status/schedule text |
| `38d7460` | **running 2026-12-25** | Accept ISO string timestamps in formatters (fixed `/vct upcoming` crash) |
| `810a39f` | pushed, not deployed | Drop OA-absent Series State fields (headshots/damageDealt/damageTaken) |
| `ba9f184` | pushed, not deployed | Backfill retries `postponed` rows too |

Redeploy `ba9f184` as soon as the free daily deploy quota resets, then
verify Series State success via backfill (see real_api_test_results.md).


## Phase 5 deployment notes (2026-12-31)

1. Push `main`; FadeHost Overview → Redeploy (free plan has no auto-deploy).
2. On startup the bot creates its SQLite schema additions automatically
   (idempotent `ALTER TABLE`/`CREATE TABLE`) and keeps existing data.
3. Check Discord: `/vct status` should include a `backfill` section;
   `/vct admin backfill status` should show partitions and pending count.
4. Backfill runs by itself (≤450 series / 240 s per 15-min cycle). Use
   `/vct admin pause|resume|retry` if needed; state survives restarts.
5. Optional env: `VCT_HISTORY_START=2022-05-01` (default in code).
6. Verify `/vct player aspas`, `/vct team FUT` grow as coverage increases;
   coverage block shows the percentage and "incomplete" label until done.
7. Backups appear in `backups/` (newest 3, gzip). No secrets are stored in
   backups beyond DB settings.

## Phase 6 deployment notes (2026-12-31)

1. Redeploy after push (free plan has no auto-deploy). Startup creates the
   new additive tables (`user_prefs`, `pickem_predictions`, `pickem_champion`,
   `match_votes`, `analytics_events`, `user_recent`, `notifications_sent`).
2. Discord checks: `/vct home` (Components V2 ephemeral dashboard), `/vct meta`,
   `/vct maps map:Ascent`, `/vct h2h FUT NAVI`, `/vct report kind:Player name:aspas`,
   `/vct digest`, `/vct follow kind:team name:FUT`, `/vct me`, `/vct pickem`,
   `/vct mvp <finished match id>`, `/vct admin analytics`.
3. Existing persistent dashboard/messages keep using embeds; only `/vct home`
   uses Components V2 (discord.py 2.7.1).
4. No new environment variables are required. All features are free; the
   entitlement layer is simulation only (`/vct admin entitlement`).
5. Historical backfill continues automatically; `/vct admin backfill status`
   shows progress and coverage.
