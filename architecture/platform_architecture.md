# Platform Architecture

## Overview

The bot keeps the original working core (discovery, reminders, polling,
persistent match messages, SQLite, FadeHost) and adds a thin platform layer
on top.

```
main.py -> vct_bot/__main__.py
  Settings.from_env()
  Database (SQLite)
  GridClient (Central Data + Series State)
  CompetitionFilter
  VCTService        discovery, polling, reminders, match cards
  PlatformService   cached on-demand profiles, events, dashboard data
  VCTBot (discord.Client + CommandTree)
    commands        /vct group + /vct admin group
    views           persistent + ephemeral Component Views, modals
    panels          pure embed/card renderers
    analytics       derived stats, power rankings, comparisons
```

## Modules

| Module | Responsibility |
|---|---|
| `config.py` | Environment settings, new dashboard/stats options |
| `queries.py` | GraphQL documents for Open Access (allowed fields only) |
| `grid_client.py` | HTTP, retries, rate-limit spacing, response normalisation |
| `models.py` | Match, game, player data classes; GRID parsers |
| `competitions.py` | Editable VCT competition approval and region filter |
| `database.py` | SQLite schema/migrations, matches, reminders, favorites, bounded cache |
| `service.py` | Discovery, status lifecycle, reminders, persistent match cards |
| `analytics.py` | Pure derived calculations from stored data |
| `platform.py` | Cached GRID profile fetches, event merging, dashboard data |
| `render.py` | Match card, reminder, structured scorecard, alerts panel |
| `panels.py` | Pure renderers for dashboard, lists, team, player, event, stats, compare |
| `views.py` | discord.py views, modals, select/button handling |
| `bot.py` | Client, slash commands, component dispatcher, dashboard loop |

## Data flow

1. Discovery (every 15 min) finds approved VCT series in the rolling window and
   stores match records.
2. Polling (every 60 s) fetches Series State for live/near-start matches, saves
   games and player rows, and edits the persistent match message in place.
3. Dashboard loop (default every 5 min) renders stored live/upcoming/results
   plus cached upcoming events and edits one persistent dashboard message.
4. User opens a panel: stored data is used first; GRID profile data is fetched
   on demand and cached in SQLite.
5. Detailed panels are ephemeral; the public channel keeps only the dashboard,
   persistent match cards, alerts role panel and reminders.

## Reliability

- Existing GRID retry, 429 backoff and stale-data behaviour is unchanged.
- A GRID profile failure never breaks a panel; panels fall back to stored data
  or show an explicit unavailable note.
- SQLite writes use a thread lock and WAL mode.
- Persistent views are re-registered on startup for the dashboard and existing
  match messages.
- No new infrastructure, no Redis, no paid services.
