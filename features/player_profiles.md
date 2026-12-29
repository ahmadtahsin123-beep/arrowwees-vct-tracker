# Player Profiles (`/vct player`)

## Behaviour

`/vct player name:Jamppi` (autocomplete from stored player rows) opens an
ephemeral player panel. If no stored statistics exist, the bot searches GRID
for the player and shows an identity panel with a zero-stat state.

## Pages and buttons

| Button | Content |
|---|---|
| Overview | Nickname, current GRID team, sample size, headline metrics |
| Recent | Recent stored match appearances with K/D/A, ADR, K/D and match ID |
| Performance | K/D/A, K/D, ADR, KPR, APR, first-kill maps, raw HS count, formulas, sample size |
| Agent Pool | Maps, ADR, K/D, K/D/A per agent |
| Maps | Per-map performance |
| Teams | Current GRID team + teams seen in stored matches with first/last date |
| Events | Stored event appearances and match counts |
| Compare | Modal to compare with another player |
| Follow Player | Add/remove player from `/vct favorites` |

## Data limitations

- GRID Open Access permission-denies real name (`fullName`), age, nationality
  and profile image. These fields are not shown.
- ACS, KAST, Rating, first deaths and clutches are not provided and not shown.
- Career teams are the teams seen in stored matches, not a verified full
  transfer history.
- Event placements/trophies are not provided; only stored appearances appear.
- HS is a raw GRID headshot count, not a percentage.

## State

COMPLETED WITH DATA LIMITATIONS.
