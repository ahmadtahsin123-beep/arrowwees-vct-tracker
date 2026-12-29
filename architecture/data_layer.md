# Data Layer

## Tables

Existing tables are kept: `settings`, `matches`, `reminders`, `games`,
`player_stats`, `delivery_log`, `ingest_runs`.

New tables:

```sql
CREATE TABLE favorites (
  user_id TEXT NOT NULL,
  kind TEXT NOT NULL,       -- team | player | event | region
  key TEXT NOT NULL,        -- GRID id or lowercase name
  label TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (user_id, kind, key)
);

CREATE TABLE cache_entries (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,      -- JSON
  expires_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
```

New columns (added by migration when missing):

- `games.team1_money`, `team2_money`, `team1_loadout`, `team2_loadout`,
  `team1_networth`, `team2_networth`
- `player_stats.net_worth`

## What is stored permanently vs cached

| Data | Storage | Reason |
|---|---|---|
| Match identity, event, teams, schedule, status | `matches` | Recovery, history, dashboard |
| Persistent Discord message IDs | `matches`, `settings` | Edit in place |
| Series score, map scores, duration | `matches`, `games` | History without extra API calls |
| Player map statistics | `player_stats` | Scorecards, analytics, history |
| Economy snapshot per map | `games`, `player_stats` | Economy page |
| Reminders | `reminders` | Idempotent alerts |
| Favorites | `favorites` | Personalization |
| GRID team, player, roster, event, event schedule | `cache_entries` | Temporary, bounded TTL |
| Raw GraphQL payloads | Not stored | Keeps DB small |

## Data sources for each panel

| Panel | Primary source | Fallback |
|---|---|---|
| Dashboard | Stored matches + cached GRID tournaments | Stored upcoming events |
| Match cards/scorecard | Stored Series State rows | "No map data" state |
| Match overview/performance/economy | Stored games/player rows | Unavailable notes |
| Team profile | Stored matches and player rows | GRID team identity only |
| Roster | GRID player-team links, cached 6 h | Unavailable message |
| Player profile | Stored player rows | GRID identity, zero-stats state |
| Event page | Stored matches + GRID tournament metadata | Stored data only |
| Event schedule | Stored series + GRID series by tournament name, cached 10 min | Stored schedule |
| Power rankings | Derived from stored finished matches | Empty state |
| Stats explorer | Stored finished player rows | Sample-size empty state |

## Accuracy rules

- GRID fields keep their exact meaning (kills, deaths, assists, damage,
  headshots raw count, firstKill flag).
- Calculated values are named and formula-labelled in the panel footer/notes.
- Unsupported GRID fields are never synthesised. ACS, KAST, Rating, headshot-kill
  percentage, first deaths, clutches and round economy are explicitly marked
  unavailable.
- Power Ranking is labelled `ARROWWEE'S POWER RANKING` with its formula and a
  note that it is not an official ranking.
- Event standings are labelled as derived and unofficial.
