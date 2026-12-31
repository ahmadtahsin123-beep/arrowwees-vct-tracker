# Missing Data Report

Generated: 2026-12-31 18:18 UTC.

## Statuses

- HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE (`FAILED`, `seriesState missing`): **323** series.
- UNSUPPORTED (state exists but series not finished): **20** series.
- Pending discovery/fetch: **0** series.

How GRID returns missing state: the series exists in Central Data (teams, schedule, tournament) but the Series State API returns `seriesState: null` for it. Data cannot be created without inventing records; these series keep metadata only and are excluded from statistics.

## Missing series grouped by event

| Event | Error | Series | Status |
|---|---|---:|---|
| VALORANT EU: S2 Stage 3 | ValueError: seriesState missing | 80 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Valorant East United S2 St2 | ValueError: seriesState missing | 48 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| East United 3 | ValueError: seriesState missing | 25 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Valorant India Invitational | ValueError: seriesState missing | 22 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers Ascension EMEA - 2024 | ValueError: seriesState missing | 9 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers North//East - Split 2 2025 | ValueError: seriesState missing | 8 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers France - Summer 2025 | ValueError: seriesState missing | 6 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers BR - Split 2 2025 | ValueError: seriesState missing | 5 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers France - Winter 2025 | ValueError: seriesState missing | 5 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers MENA - Kickoff 2026 | GRID has no map/team state for this series | 5 | UNSUPPORTED |
| Challengers Spain - Winter 2025 | ValueError: seriesState missing | 5 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers DACH - Split 1 2025 | ValueError: seriesState missing | 4 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers MENA - Kickoff 2026 | ValueError: seriesState missing | 4 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers MENA - Split 1 2024 | ValueError: seriesState missing | 4 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers North//East - Split 1 2025 | ValueError: seriesState missing | 4 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers SEA PH - Split 1 2024 | ValueError: seriesState missing | 4 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Last Chance Qualifier EMEA - 2026 | ValueError: seriesState missing | 4 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Split 2 2025 | ValueError: seriesState missing | 4 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers EMEA | ValueError: seriesState missing | 3 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers EMEA - Split 1 2026 | ValueError: seriesState missing | 3 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers LATAM N - ACE MASTERS 2 | ValueError: seriesState missing | 3 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers MENA - Split 2 2024 | ValueError: seriesState missing | 3 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers NA - Split 1 2025 | ValueError: seriesState missing | 3 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers NA - Split 1 2026 | ValueError: seriesState missing | 3 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers NA - Stage 3 2024 | ValueError: seriesState missing | 3 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers SEA HKG & TWN - Split 1 2024 | ValueError: seriesState missing | 3 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers BR - Split 2 2026 | ValueError: seriesState missing | 2 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers DACH - Split 2 | ValueError: seriesState missing | 2 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers DACH - Split 2 2023 | ValueError: seriesState missing | 2 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers DACH - Split 2 2024 | ValueError: seriesState missing | 2 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers EMEA - Split 1 2026 | GRID has no map/team state for this series | 2 | UNSUPPORTED |
| Challengers KR - Split 1 2024 | ValueError: seriesState missing | 2 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers MENA - Kickoff 2025 | ValueError: seriesState missing | 2 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers NA - Split 2 2026 | ValueError: seriesState missing | 2 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers North//East - Split 1 2026 | ValueError: seriesState missing | 2 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers SEA PH - Split 2 2024 | ValueError: seriesState missing | 2 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| MENA 2025 : Resilience Finals | ValueError: seriesState missing | 2 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Play In Knockouts | ValueError: seriesState missing | 2 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Split 3 2025 | ValueError: seriesState missing | 2 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| VCT Pacific - 2023 | ValueError: seriesState missing | 2 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Alpha Group | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers Ascension Pacific - 2024 | GRID series state is not finished | 1 | UNSUPPORTED |
| Challengers DACH - Split 1 2026 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers France - Spring 2025 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers France - Stage 1 2026 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers Italy - Split 2 2024 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers KR - Split 2 2025 | GRID has no map/team state for this series | 1 | UNSUPPORTED |
| Challengers LATAM N - Kickoff 2025 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers LATAM N - Split 1 2024 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers LATAM N - Split 2 2024 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers LATAM N - Split 2 2025 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers LATAM N - Split 3 2024 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers LATAM S - Split 1 2024 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers MENA - Kickoff 2025 | GRID has no map/team state for this series | 1 | UNSUPPORTED |
| Challengers MENA - Pulse 2026 | GRID has no map/team state for this series | 1 | UNSUPPORTED |
| Challengers MENA - Split 2 2025 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers NA - Split 2 2025 | GRID series state is not finished | 1 | UNSUPPORTED |
| Challengers NA - Split 2 2025 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers NA - Split 3 2026 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers Oceania - Split 1 2024 | GRID series state is not finished | 1 | UNSUPPORTED |
| Challengers Portugal - Split 1 2024 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers Portugal - Split 2 2024 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers SEA - Split 1 2025 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers SEA - Split 1 2026 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers SEA - Split 2 2025 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers SEA HKG & TWN - Split 2 2024 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers SEA ID - Split 2 2024 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers SEA MY & SG - Split 2 2024 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers South Asia - Split 1 2024 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers South Asia - Split 2 2025 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers South Asia - Split 2 2026 | GRID has no map/team state for this series | 1 | UNSUPPORTED |
| Challengers Spain - Split 2 2024 | GRID series state is not finished | 1 | UNSUPPORTED |
| Challengers Spain - Split 2 2026 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers Spain - Split 3 2025 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers Türkiye - Split 2 2025 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Challengers Türkiye - Split 2 2026 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| EMEA Clash - 2026 | GRID has no map/team state for this series | 1 | UNSUPPORTED |
| Europe - Europe Qualifier Playoffs | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| Play In Groups | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| VALORANT East S2 Stage 1 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| VALORANT Masters - Masters Santiago | GRID has no map/team state for this series | 1 | UNSUPPORTED |
| VCT CN - Kickoff 2026 | ValueError: seriesState missing | 1 | HISTORICAL MATCH DISCOVERED BUT STATE UNAVAILABLE |
| VCT EMEA - Stage 1 2025 | GRID has no map/team state for this series | 1 | UNSUPPORTED |
| VCT EMEA - Stage 1 2025 | GRID series state is not finished | 1 | UNSUPPORTED |
| group_1 | GRID series state is not finished | 1 | UNSUPPORTED |

## Other boundaries

- OUTSIDE GRID HISTORICAL COVERAGE: before 2022-05-09 GRID Open Access returns no VALORANT series.
- Fields outside GRID Open Access: ACS, KAST, Rating, headshot-kill %, clutches, first deaths, round economy, brackets/standings. Not stored, not invented.
- Legacy 2022–2024 Series State has no timestamps/duration/forfeit/damage/first-kill fields; derived metrics needing them show `—`.
- BLOCKED BY GRID ACCESS: any event whose Series State is null; no unauthorized workaround was used.
