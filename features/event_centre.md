# Event Centre (`/vct events`, `/vct event`)

## Behaviour

- `/vct events` lists all upcoming VALORANT events from GRID tournaments and
  stored upcoming matches, grouped by type (Kickoff, Qualifier, Challengers,
  Game Changers, Other) and region, with a select menu to open one. Finished
  events are hidden from Upcoming Events.
- `/vct event name:VCT Americas Kickoff` opens the event panel. Stored matches
  provide results/statistics; GRID tournament data provides dates, prize pool
  and participating teams; GRID series by tournament name provide the schedule.

## Pages

1. Overview — dates, region, type, status, prize pool (GRID), team count,
   stored match counts.
2. Schedule — upcoming stored matches + GRID tournament series (up to 50),
   with Discord local timestamps.
3. Bracket — explicit unavailable statement. GRID Open Access does not provide a
   bracket graph; no fake paths are drawn.
4. Standings — table derived from stored finished matches (position, W-L, map
   difference), clearly labelled derived and unofficial.
5. Teams — GRID tournament teams, or teams seen in stored matches.
6. Results — stored finished matches with IDs.
7. Statistics — top stored performers by ADR with sample sizes.
8. Broadcasts — verified official Twitch/YouTube links for the event region.

## Verified live data

- GRID `list_tournaments` with a start-date filter returns the 2027 VCT EMEA
  Kickoff (`838319`) and VCT Americas Kickoff (`838446`).
- Event series are queried by tournament name because series can live under a
  stage tournament ID that is not listed as a direct child (for example
  `838448`). The live check returned 31 schedule entries for Americas Kickoff.
- Kickoff series currently use `TBD-1`/`TBD-2` placeholders; they are shown as
  GRID supplies them.

## State

COMPLETED WITH DATA LIMITATIONS (bracket blocked by API availability; standings
derived from stored results only).
