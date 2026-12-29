# Discord Interaction Tests

## Already verified in production (before 2.0)

- Old `/vct status|live|upcoming|results|schedule|team|match` commands.
- `/vct admin sync|poll`.
- Alert role panel toggle subscribe/unsubscribe.
- Match scorecard navigation (map select, Previous/Next map, Summary).
- 15-minute reminders to self-selected roles.

## To verify after 2.0 deploy (not yet tested in Discord)

Use `#vct-live-centre` (`1586000521301590141`) or a private test channel. Do
not post fake results in the public channel.

### Dashboard

1. Confirm one dashboard message exists in `#vct-live-centre`.
2. Click Live, Upcoming, Events, Rankings, Stats, Teams, Players, Search.
3. Confirm the dashboard edits in place (no new dashboard messages).
4. Run `/vct admin configure dashboard_refresh: true` and confirm refresh.

### Matches and scorecards

1. Run `/vct match 3006389` (or another stored match).
2. Click Map select, Previous Map, Next Map, Series Summary, Performance,
   Economy, Map Scorecard, Back to Match.
3. Check that player fields fit on desktop and mobile and no pipe table shows.
4. Open a persistent match card button and confirm it opens the panel.
5. Confirm `VLR Match Page` shows only for an admin-saved verified URL.

### Team, player, event

1. `/vct team team:LOUD` → Overview, Upcoming, Previous, Roster, Performance,
   Map Stats, Player Stats, Compare, Follow Team.
2. `/vct player name:Jamppi` → Overview, Recent, Performance, Agent Pool, Maps,
   Teams, Events, Compare, Follow Player.
3. `/vct event name:VCT Americas Kickoff` → all 8 pages; check Bracket shows
   the unavailable note and Standings shows derived label.
4. `/vct events` → select an event.

### Rankings, stats, compare, favorites, alerts, search

1. `/vct rankings region:Americas` and change the region select.
2. `/vct stats` and change each of the 5 selects.
3. `/vct compare kind:Teams` and `kind:Players`, plus Compare buttons.
4. `/vct favorites` shows followed entries; remove one.
5. `/vct alerts` toggle a role; confirm roles only (no `@everyone`).
6. `/vct search query:LOUD` and pick results.

### Admin

1. `/vct admin health`, `/vct admin status`, `/vct admin cache` (split view and
   clear options), `/vct admin configure`.
2. Confirm non-admin members cannot use admin commands.

### Mobile and desktop

1. View dashboard, match card, scorecard map page and team page on desktop.
2. Repeat in Discord mobile; check that fields do not overflow and no field is
   empty or over 1024 characters.

Record results in `production_test_report.md`.
