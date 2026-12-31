# User Experience Test

Status: offline/structural checks only; live Discord visual checks are pending deploy (FadeHost panel login unavailable in this session).

## Checked offline
- Components V2 dashboard serializes on discord.py 2.7.1.
- Every new panel description is non-empty and ≤4000 characters.
- Pick'em locked match disables team buttons and shows lock text.
- Empty states exist for: no stored meetings (`/vct h2h`), no map games for filter (`/vct maps`), no agent sample (`/vct meta`), no match stats for MVP, no favourites in `/vct me`, no report data.
- Owner check rejects other members on Pick'em/Me/MVP panels.

## To check after deploy (in a private/test channel or ephemeral commands)
1. `/vct home` renders Components V2 dashboard on desktop and mobile.
2. Buttons open each panel; persistent channel dashboard stays unchanged.
3. `/vct meta`, `/vct maps map:Ascent`, `/vct h2h FUT NAVI`, `/vct report kind:Player name:aspas`, `/vct digest`.
4. `/vct follow kind:team name:FUT`, `/vct me`, toggle buttons, delete data.
5. `/vct pickem`: pick a team + score, confirm saved, confirm locked on a live/finished match.
6. `/vct mvp match_id`: vote and see tally.
7. `/vct admin analytics`, `/vct admin entitlement`.
