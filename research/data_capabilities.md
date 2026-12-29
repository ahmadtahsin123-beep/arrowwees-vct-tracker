# GRID Open Access Data Capabilities (Verified 2026-12-29)

Source: live queries against the authorized GRID Open Access endpoints with the
project's own key. No secret values are recorded here.

- Central Data: `https://api-op.grid.gg/central-data/graphql`
- Series State: `https://api-op.grid.gg/live-data-feed/series-state/graphql`
- VALORANT title ID: `6`
- Rate limits: Central 20 requests/min; Series State 180 requests/min overall,
  6 requests/min per series. The client spaces Central requests by 3.1 s.
- Data delay: about 5 minutes for live series data.

## Available fields (used by the bot)

### Central Data

| Entity | Allowed fields | Use |
|---|---|---|
| Title | id, name, nameShortened | Find VALORANT |
| Series | id, startTimeScheduled, updatedAt, format{name,nameShortened}, title, tournament{id,name,nameShortened}, teams[].baseInfo{id,name,nameShortened,logoUrl}, streams[].url | Discovery, schedule, cards |
| Team | id, name, nameShortened, logoUrl, colorPrimary, colorSecondary, updatedAt | Team profile identity |
| Player | id, nickname, team{id,name,nameShortened}, roles{name}, updatedAt | Player identity, linked roster |
| Tournament | id, name, nameShortened, startDate, endDate, prizePool.amount, teams, children | Events, dates, participating teams |

Verified filters:

- `teams(filter: {titleId, name: {contains: ...}})`
- `players(filter: {titleId, teamIdFilter: {id: "<teamId>"}, nickname: {contains: ...}})`
- `tournaments(filter: {titleId, name: {contains: ...}})`
- `tournaments(filter: {titleId, startDate: {gte: "YYYY-MM-DD"}})`
- `allSeries(filter: {titleIds: {in}, tournament: {name: {contains}}, startTimeScheduled: {gte, lte}})`

### Series State

- Series: id, format, started, finished, forfeited, valid, updatedAt,
  startedAt, duration, teams{id,name,won,score}.
- Games: id, sequenceNumber, map{name}, started, finished, duration,
  teams{id,name,side,won,score,money,loadoutValue,netWorth}.
- Players per map: id, name, character{name}, kills, deaths,
  killAssistsGiven, firstKill, headshots, damageDealt, damageTaken, netWorth.

## Fields NOT available on the free plan (verified permission errors)

- Team `rating` — requester forbidden.
- Player `fullName`, `age`, `nationality`, `imageUrl` — requester forbidden
  (player list query denied `fullName`; `age`, `nationality`, `imageUrl` denied
  on roster/player queries).
- Round-by-round logs, buy classification, clutches, first deaths, KAST, ACS,
  official team rankings, bracket graphs, tournament standings — not present or
  not exposed by the Open Access endpoints. The bot never fabricates them.
- `multikills` exists in the schema but returned empty arrays for the sampled
  VALORANT series, so it is not presented as a statistic.
- `headshots` can exceed kills in GRID data (for example 18 headshots on 15
  kills). Therefore HS% = headshots / kills is invalid; the bot shows the raw
  GRID headshot count and says it is not a percentage.

## Derived metrics (calculated by ArrowWee's, labelled in Discord)

- K/D = kills / deaths
- ADR = damage dealt / rounds played
- KPR = kills / rounds played
- APR = assists / rounds played
- FK maps = count of maps where GRID `firstKill` is true
- Agent usage = maps played per agent
- Map performance, team record, recent form, event standings (unofficial)
- ArrowWee's Power Ranking (proprietary Elo-like score, not official)

## Observed event data behaviour

- The parent tournament and the stage that owns series can have different IDs
  (for example `VCT Americas - Kickoff` parent `838446`, series under
  `838448`). Event schedules are therefore fetched with GRID's
  `allSeries(tournament.name contains ...)` filter, not by child IDs.
- 2027 Kickoff series currently use placeholder teams (`TBD-1`, `TBD-2`) until
  teams qualify. The bot displays them as GRID reports them.
- Discovery now uses 60 days forward and 45 days back and accepts every
  VALORANT series (not only major VCT). Live probe on 2026-12-29 (temp DB)
  returned 190 series in that window: 65 VCT Kickoff series (31 Americas,
  34 EMEA, teams `TBD-1`/`TBD-2`) and 125 qualifier/LCQ series (Europe,
  Türkiye, MENA, Korea, Japan, All SEA, LATAM, Americas LCQ, Pacific LCQ).
- GRID Open Access has no VALORANT series between 2026-12-21 and 2027-01-13.
  A query for 2026-12-29 to 2027-01-12 returned 0 series. Empty lists in that
  gap are real GRID coverage limits, not a bot bug. New Open Qualifier
  tournaments appear in events from GRID Central Data tournaments, but their
  individual series are not published yet.
- GRID Central Data carries only a small set of stage tournaments for series
  (`Knockouts`, `Groups`, `Round 1`, ...). The bot cleans those stage labels
  and uses the full tournament name as the event name.

## Authorization status

- VLR.gg: reference only. Automated access requires written permission from
  `community@vlr.gg`. No automated VLR access exists in this project.
- Official streams: only verified official channel links in
  `config/streams.json`, or series stream URLs supplied by GRID.
