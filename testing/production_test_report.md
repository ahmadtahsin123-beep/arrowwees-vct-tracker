# Production test report — all VALORANT coverage (2026-12-29)

Deployed commit: `54e2f73` on FadeHost (window `6424106`, bot status Running).
The Discord bot is hosted on FadeHost; nothing was run locally as a bot.

## Discovery log (production, after deploy)

```
2026-12-29T19:38:40+0000 Discovery: {'ok': True, 'approved': 230, 'new': 208,
'updated': 22, 'cancelled': 0, 'backfilled': 119, 'backfill_errors': 1,
'warnings': [], 'error': None}
```

- 230 VALORANT series accepted (208 new + 22 updated from the old major-VCT set).
- 119 past series backfilled as finished in the first cycle.
- 1 backfill error: GRID `seriesState missing` for one series (non-fatal).

## Local checks (before deploy)

- `python -m pytest -q tests` → 17 passed, 18 subtests passed.
- `py_compile vct_bot/*.py main.py` → OK.
- Live GRID check (temp DB, 60d forward / 45d back): 190 series =
  65 VCT Kickoff (31 Americas, 34 EMEA, teams `TBD-1`/`TBD-2`) +
  125 qualifier/LCQ series (Europe, Türkiye, MENA, Korea, Japan, All SEA,
  LATAM, Americas LCQ, Pacific LCQ). 119 backfilled in one cycle.

## Discord verification (production, visually checked)

- Persistent dashboard footer: "Data: GRID Open Access · all VALORANT matches".
- `/vct home` ephemeral panel:
  - LIVE NOW: empty text "No live VALORANT matches from GRID right now."
  - UPCOMING MATCHES: grouped by event (`VCT EMEA - Kickoff · 20 scheduled
    match(es)`, `VCT Americas - Kickoff · 20 scheduled match(es)`).
  - UPCOMING EVENTS: 6 events with type and region (Kickoffs + Open Qualifiers).
  - RECENT RESULTS: qualifier/LCQ results with type tags.
- Events button on `/vct home` edits the panel to UPCOMING EVENTS grouped under
  `KICKOFF` (VCT Americas - Kickoff 31 stored matches, VCT EMEA - Kickoff
  34 stored matches) and `QUALIFIER` (Europe Open Qualifier 1, Türkiye Open
  Qualifier 1, MENA Open Middle East/North Africa Qualifier 1).
- Old historical channel messages keep the old format; new commands render
  the new panels.

## Known issue found and fixed after deploy

The dashboard grouped count stopped at the first 40 upcoming rows, so it
showed 20 + 20 instead of 34 + 31. Fixed in `vct_bot/panels.py`
(`upcoming[:500]`). The fix is pushed but NOT yet deployed: FadeHost free
deploy quota was 0 of 3 left today (next free deploy in about 23 hours).
Press **Redeploy** on FadeHost after the quota resets to apply it.

A second small display upgrade is in commit `56c83ba` and later: `/vct
upcoming` and `/vct schedule` group TBD team rows by event. Local live
render now shows `VCT EMEA - Kickoff · 34 scheduled match(es)` and
`VCT Americas - Kickoff · 31 scheduled match(es)` on the dashboard.

## Not completed in production

- Click-through of team, player, event, rankings, stats, compare and
  favorites panels in Discord (rendered in unit tests only).
- `/vct player Jamppi` re-check in Discord after the lookup fix (unit test
  passes; local live GRID lookup returns Jamppi, Team Vitality).
- Reminder delivery after the change (no past-due matches in the window).

## Per-feature state

| Feature | State |
|---|---|
| All VALORANT series from GRID | COMPLETED AND TESTED — 230 accepted in production, 119 results backfilled |
| 60d forward / 45d back discovery window | COMPLETED AND TESTED — minimums enforced in code |
| Dashboard, Upcoming grouped, Recent Results | COMPLETED AND TESTED — verified in Discord; 40-row cap fixed, pending redeploy |
| `/vct events` grouped by type and region | COMPLETED AND TESTED — verified in Discord |
| `/vct upcoming`, `/vct schedule`, `/vct results` | COMPLETED AND TESTED — past rows hidden; verified by live temp-DB render |
| Event centre pages (schedule, results, teams, stats) | COMPLETED WITH DATA LIMITS |
| Bracket view | BLOCKED BY API — GRID Open Access has no bracket graph |
| Derived standings | COMPLETED WITH DATA LIMITS — calculated from stored matches, labelled unofficial |
| Official rankings, ACS, KAST, Rating, HS% | NOT SUPPORTED — not in GRID Open Access; not invented |
| VLR.gg parity | NOT SUPPORTED — GRID carries fewer matches than VLR.gg; VLR is not scraped |
| Matches in 2026-12-21 to 2027-01-13 gap | BLOCKED BY API — GRID has 0 series in that range |
| Kickoff team names | COMPLETED WITH DATA LIMITS — GRID sends TBD placeholders |
| Profile lookup fix (`name:` prefix, empty cache) | COMPLETED AND TESTED — unit test passes, not re-checked in Discord |
| Player/match/rankings/stats/compare/favorites click-through | PARTIAL — rendered in unit tests, not clicked in production |
