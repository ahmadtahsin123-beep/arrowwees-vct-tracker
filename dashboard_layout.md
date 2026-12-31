# Dashboard layout

Two surfaces show the dashboard:

1. `/vct home` — ephemeral, Components V2 (`vct_bot/components_v2.py`).
2. Persistent channel dashboard — native embed, edited in place
   (`panels.render_dashboard` via `bot.refresh_dashboard`).

Both are text-first and contain no attached image.

## Header

- `🏆 ARROWWEE'S VCT LIVE CENTRE`
- `VALORANT ESPORTS TRACKER`
- Source: GRID Open Access
- Timezone: Asia/Kolkata (IST)
- Last successful data update timestamp plus relative time
- Data delay (about 5 min) and refresh interval

`last_update` comes from the last successful `discovery` ingest run
(`ingest_runs.ok = 1`), else the newest stored `matches.data_updated_at`.
If neither exists the dashboard says "not recorded yet". The dashboard never
claims an update when the last request failed.

## Section 01 — Live now

- Up to 3 live major matches.
- Each: `🔴 LIVE · <event>`, `**Team A 1 — 0 Team B**`, current map and map
  score, updated relative time, delayed warning when `stale`.
- Empty state: `🟢 No major VCT matches are currently live.`

## Section 02 — Upcoming matches

- Next 5 entries (channel dashboard) or 5 (`/vct home`).
- One block per match: event, teams, date, IST start time, format.
- Teams with TBD names are grouped per event with a count
  (`N scheduled match(es) · next <time>`), counted over all upcoming rows.
- More matches: buttons Live / Upcoming / Results open paginated lists with a
  match select menu.

## Section 03 — Upcoming events

- Next 3 events, sorted by type, start date and name.
- Name, region, start → end date, competition type and status.

## Section 04 — Recent results

- Latest 5 completed major matches.
- Teams, final score, winner and event; date on the channel dashboard.

## Section 05 — My following (when available)

- Followed items, next match, last result, Pick'em points and rank.

## Footer

- `Powered by GRID Open Access · delay about N min · refresh every N min ·
  Last successful data update: ... · Timezone: Asia/Kolkata (IST)`
- `/vct home` footer line: "Powered by GRID Open Access. Data may be delayed
  according to the official provider's access conditions."

## Controls

`/vct home` has three button rows: Live, Upcoming, Results, Events, Rankings /
Statistics, Meta, Maps, Pick'em, My VCT / Teams, Players, Search, Digest, Home.
The persistent dashboard embed has the same navigation as message buttons and
the Scorecard/select menus on list pages. Channel messages are never edited by
a click; a click opens an ephemeral panel.
