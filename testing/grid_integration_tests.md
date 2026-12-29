# GRID Integration Tests

These tests use the project's authorized GRID Open Access key against live
endpoints. No secret values are printed or stored in docs.

## Live checks run on 2026-12-29

Script: temporary `platform_live_check.py` (outside the repository, using a
temporary SQLite database; production data was not touched).

| Check | Result |
|---|---|
| `PlatformService.upcoming_events()` | PASS — returned `VCT Americas - Kickoff` (2027-01-14 to 2027-02-08, Americas) and `VCT EMEA - Kickoff` (2027-01-14 to 2027-02-07, EMEA) |
| `PlatformService.get_event_data("VCT Americas Kickoff")` | PASS — 31 tournament series returned, currently `TBD-1` vs `TBD-2` |
| `PlatformService.search_teams("LOUD")` | PASS — LOUD id `3412`, logo present |
| `PlatformService.get_roster(3412)` | PASS — 10 linked players (labelled linked roster, not starting five) |
| `PlatformService.search_players("Jamppi")` | PASS — Jamppi id `97`, current team Team Vitality |
| Cache after calls | PASS — 7 entries, bounded table |
| Economy fields on match `3006389` | PASS — team1 money 850, team2 loadout 13750, team2 net worth 34400, player netWorth 450 |

Earlier verification in this session:

- Match `3006389` Series State has 4 maps with full player rows.
- Permission probes: team `rating` and player `fullName`, `age`, `nationality`,
  `imageUrl` are denied; the bot never requests them.
- `headshots` can exceed kills (for example 18 headshots on 15 kills); the bot
  shows raw GRID headshot count, not HS%.

## Rate limits and delay

- Central Data limit: 20 req/min; client spaces requests by 3.1 s.
- Series State limit: 180 req/min overall, 6 req/min per series.
- Open Access delay is about 5 minutes; the bot shows the GRID `updatedAt` time
  and never tries to bypass the delay.

## Build check

Temporary `check_bot_build.py` with project `.venv` (discord.py 2.7.1):
all `/vct` commands build, dashboard view has 9 components, stats view has 5
select menus, output `BUILD_OK`.

## Production checks (after deploy)

Run `/vct admin health`, `/vct admin sync`, `/vct status` and confirm Series
State success time and stored match counts. See `production_test_report.md`.
