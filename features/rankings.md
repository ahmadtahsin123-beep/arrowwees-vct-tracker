# Rankings (`/vct rankings`)

## Command

`/vct rankings [region]` with regions World, International, Americas, EMEA,
Pacific and China. The panel has a region select menu.

## Source integrity

GRID Open Access does not provide an official team ranking (team `rating` is
permission-denied). The upgrade therefore implements Option B: a clearly
labelled proprietary rating.

**Label:** ARROWWEE'S POWER RANKING

**Formula (shown in the panel):**

- Start rating: 1000.
- Process stored finished approved matches from oldest to newest (filtered to
  the selected region unless World).
- expected = 1 / (1 + 10 ^ ((opponent rating - team rating) / 400))
- change = 24 x (result - expected), where result = 1 for a win and 0 for a loss.

**Note (shown in every panel):** proprietary form rating calculated by this bot
from stored GRID results; not an official Riot, GRID or VLR ranking.

## Limitations

- Only matches stored by the bot are counted. The sample size per team is shown
  as matches played.
- No ranking movement arrows are shown because no historical snapshot table is
  stored.
- TBD placeholder teams are excluded.
- With an empty store the panel shows an honest empty state instead of a fake
  table.

## State

COMPLETED WITH DATA LIMITATIONS (derived Proprietary ranking; no official
ranking source on Open Access).
