# Unit Tests

Command:

```
cd discord-server-project/vct_live_centre
python -m pytest -q tests
```

Latest local result (2026-12-29): **16 passed, 13 subtests passed**.

## Coverage

### `tests/test_core.py`

- Config parsing and defaults.
- Competition approval and regional mapping.
- GRID response parsing (`state_from_grid`), including economy fields and
  player net worth.
- Database migrations, match storage, reminders idempotency, player rows and
  game rows.
- Structured scorecard rendering: no Markdown pipe table, one field per
  player, K/D/A and ADR fields, raw HS label, unavailable notes for ACS/KAST.
- Reminder formatting and mention safety.

### `tests/test_platform.py`

- Power Ranking formula (start 1000, K=24) and region filtering.
- Team profile, player profile, stats explorer metric selection with minimum
  sample size, map/agent filters and time period.
- Compare teams and compare players.
- Event overview, derived standings, schedule merge with GRID series.
- Favorites add/list/remove and cache TTL/limit behaviour.
- Panels: dashboard sections, scorecard pages, team/player/event pages,
  rankings label, stats panel formula text, search panel, favorites panel.
- Cache expiration and max-entry eviction.

## Not covered by unit tests

- Real Discord gateway events, component clicks and modal submits (require the
  deployed bot; do not run the bot locally by project rule).
- Live GRID network calls (see `grid_integration_tests.md`).
