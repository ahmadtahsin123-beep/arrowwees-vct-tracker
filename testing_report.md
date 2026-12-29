# Testing Report

Date: 2026-12-25

## Summary

- **Bot core unit tests:** PASS — 9 tests run, 9 passed, 0 failed.
- **Channel and roles:** APPLIED AND READ BACK via Discord API.
- **Live GRID tests:** NOT RUN — BLOCKED BY API ACCESS (no key).
- **Live Discord bot tests:** NOT RUN — BLOCKED (no bot token, no hosting).
- **Hosting/uptime:** NOT VERIFIED — BLOCKED BY HOSTING.

All test data is synthetic fixture data in `tests/fixtures/`. No fixture
scores were posted to the real Discord channel. No paid service was bought. No
VLR page was fetched. The real Discord user token used only for channel/role
setup was kept in a temp file outside the project and deleted afterwards.

## Tests run

Command from `discord-server-project/vct_live_centre`:

```bash
python -m py_compile vct_bot/*.py tests/test_core.py
python -m unittest discover -s tests -v
python -m vct_bot --check-config
```

Result: 9 tests OK. `--check-config` reported `missing_required_secrets:
["DISCORD_TOKEN", "GRID_API_KEY"]` and `grid_configured: false`.

Additional static check: `vct_bot/bot.py` imports successfully with discord.py
2.7.1 in an isolated temporary dependency directory. No bot connection was
attempted because `DISCORD_TOKEN` is absent.

## Coverage (fixture tests)

| Test | What it proves | Result |
|---|---|---|
| `test_filter_2027_taxonomy_and_exclusions` | 2027 Kickoff/Cup/Masters/Champions names, regions, exclusions (qualifiers, Game Changers, Opens, Challengers, Esports World Cup), non-VALORANT rejection, editable allow/block | PASS |
| `test_parse_fixtures_and_render` | GRID response parsing, agent/K/D/A/ADR/HS%, upcoming IST/UTC/delay text, live map/series card, final result maps, button labels, scorecard map selector, unavailable stats text, alerts panel | PASS |
| `test_sync_discovery_filter_and_dedup` | Only four approved fixture matches stored; correct regions/taxonomy; reminder due at T-15; repeated sync creates no duplicates and no Discord messages | PASS |
| `test_reminders_15_minutes_once_no_everyone` | Reminder at T-15 only, real role mention, no `@everyone`, no duplicate, after-kickoff reminder skipped | PASS |
| `test_live_to_final_persistent_message_history_and_scorecard` | Live card publication, same-message final edit, series/map scores, no edit spam for unchanged state, DB history and scorecard after final, no rewrite of final card | PASS |
| `test_schedule_change_resets_reminder_and_dedup_per_schedule` | Reschedule moves due time, resets reminder, sends once for new time, no duplicate for old time | PASS |
| `test_postponed_cancelled_and_api_outage_stale_recovery` | Postponed status, cancelled after two missing syncs, outage keeps last verified scores, stale warning, recovery clears stale and updates same message | PASS |
| `test_vlr_verification_and_alerts_and_missing_key` | Rejects wrong host/no numeric ID; accepts verified VLR URL; only verified link shows button; retryable reminder failure; missing GRID key gives clear blocked report | PASS |
| `test_sqlite_persistence_across_reopen` | Reopen SQLite: finished match, series score, 3 maps and reminder status persist | PASS |

## Discord changes verified

- Created channel `#vct-live-centre` (`1586000521301590141`) under VALORANT HQ
  (`1583204433582358630`) with the requested description.
- Channel overwrites readback: `@everyone` allow `66624`
  (View Channel, Read History, Add Reactions), deny `309237647360`
  (Send Messages, Create Public Threads, Send Messages in Threads); Owner and
  Server Administrator allow `17716866128` with deny `0`.
- Created five alert roles: `VCT Match Alerts` (`1586000506696769667`),
  `VCT Americas Alerts` (`1586000509012021288`), `VCT EMEA Alerts`
  (`1586000511461761034`), `VCT Pacific Alerts` (`1586000513885806602`),
  `VCT China Alerts` (`1586000516989718589`). All have permissions `0`, no
  hoist, not mentionable.
- No bot role or bot message exists yet; no bot token was available.

## Not yet tested (honest status)

| Requirement | Status | Reason / next test |
|---|---|---|
| GRID Central Data live query and actual schema | BLOCKED BY API ACCESS | Owner must register and add `GRID_API_KEY`; then run `/vct admin sync` |
| GRID Series State live score/player data | BLOCKED BY API ACCESS | Same; inspect actual response fields |
| 15-minute reminder in Discord | CONFIGURED BUT NOT LIVE TESTED | Needs bot token, bot role permissions and a real scheduled match |
| Live message edits and final results in Discord | CONFIGURED BUT NOT LIVE TESTED | Needs deployed bot and real match |
| Scorecard buttons/map selector in Discord | CONFIGURED BUT NOT LIVE TESTED | Needs deployed bot and real match |
| Official stream buttons in Discord | CONFIGURED BUT NOT LIVE TESTED | URLs verified from official pages; button clicks not tested |
| VLR verified link for a live match | NOT AVAILABLE / NOT LIVE TESTED | No verified live VLR URL saved; admin must verify exact page |
| Alert role self-selection panel | CONFIGURED BUT NOT LIVE TESTED | Needs bot online and `/vct admin setup-alerts` |
| Historical final result retention in Discord | CONFIGURED BUT NOT LIVE TESTED | Needs live match; DB persistence fixture passes |
| /vct member and admin commands | CONFIGURED BUT NOT LIVE TESTED | Bot code compiles; not connected to Discord |
| Always-on hosting/uptime | BLOCKED BY HOSTING | No host credentials; use `deployment_guide.md` |

## Required next steps

1. Owner registers at <https://riot.grid.gg/register> with accurate eligibility
   information and puts the API key in `.env`.
2. Owner creates the Discord bot application, invites it with permissions
   `2416012352`, adds the channel overwrite for its role, and puts the token in
   `.env`.
3. Deploy to an authorized always-on host and run the checks in Test A-F from
   the request. Update this report with real observations only.
