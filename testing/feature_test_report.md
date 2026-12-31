# Feature Test Report — Phase 6

Date: 2026-12-31. Local checks only; production deploy needs FadeHost Redeploy.

## Automated
- `python -m py_compile vct_bot/*.py main.py` → OK.
- `python -m pytest -q tests` → **36 passed, 18 subtests passed** (24 existing + 12 new product tests).
- New tests in `tests/test_product.py`:
  - team form + H2H (2+ meetings, map wins, unknown team empty)
  - agent meta + 5-agent compositions + map filter
  - map intelligence overview/detail/empty region + attack-defence labelled unavailable
  - player form + consistency (min 5 matches / 10 maps, missing player)
  - weekly digest
  - follow/unfollow/me/prefs/delete user data
  - pick'em lock, invalid winner/score, scoring 3+2, global/monthly leaderboard, standings
  - champion pick storage
  - MVP vote save/replace/tally
  - analytics counters
  - entitlement simulation (free/pro/reset/invalid)
  - all new panel renderers (title/description ≤4000, buttons/selects, locked state)
- discord.py 2.7.1 import + Components V2 dashboard construction: 1 container, 15 children, serializes.

## Real-data validation (local backfill snapshot ~95%)
- `team_form("FUT")`: 69 stored series, monthly buckets, streak `2L`.
- `h2h("FUT","NAVI")`: 2 stored meetings, map/player data present.
- `agent_meta`: 5-agent compositions returned; pick/win rates now on corrected denominators.
- `map_intelligence("Ascent")`: teams/agents/players/regions populated; merged case duplicates.
- `player_form("aspas")`: 96 stored matches, Form 46.1, Consistency 0.0.
- report render for aspas: 1147 chars.

## Not tested live
- Real Discord interactions for new commands/buttons (needs deploy + user click session).
- DM result notifications and automatic weekly digest (need a finished match / scheduled week).
- Components V2 rendering on mobile Discord.
