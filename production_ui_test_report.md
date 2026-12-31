# Phase 7 production UI test report

Date: 2026-12-31 (local checks) · Target: FadeHost production bot.

## Scope

Text-first UI after removing image cards from default message delivery. All
changes are presentation only: `views.py`, `bot.py` (`open_home`),
`components_v2.py`, `panels.py` (`render_dashboard`), `platform.py`
(`dashboard_data` adds `last_update`), `render.py` (team logo thumbnail).

## Automated checks (local)

| Check | Result |
|---|---|
| `python -m py_compile vct_bot/*.py main.py` | PASS |
| `python -m pytest -q tests` | PASS (existing suites + `tests/test_ui_text_first.py`) |
| `card_kwargs` returns only `{"embed": ...}` | PASS (source test) |
| `/vct home` has no `MediaGallery` / image file | PASS (source test) |
| Dashboard sections order and footer text | PASS (unit test) |
| Live match card has no `image` key, keeps `thumbnail` only from GRID logo | PASS (existing `test_core` + code path) |
| Persisted channel dashboard edit path with native embed | PASS (no attachment passed; Discord clears old attachment on edit) |

## Not yet checked

- Real Discord rendering (desktop and mobile): not done by the agent because
  it has no Discord client session. The owner must open `/vct home`, the
  channel dashboard, a live card, a finished card and a scorecard in Discord
  and check them.
- Screenshots from Discord: to be added by the owner after the checklist in
  `mobile_ui_testing.md`.
- Production boot after deploy: to confirm in FadeHost logs (`Synced /vct
  commands`, no startup error, dashboard refresh log lines).

## Known limits

- GRID Open Access has no player photos or event posters, so player profiles
  and event panels have no images. Team panels and match cards show team logos
  from GRID when present.
- `graphics.py` is no longer used by the bot; it stays as an optional export
  helper and Pillow is still installed on FadeHost.
