# User Experience — Phase 6

## Navigation
- `/vct home` = member dashboard (Components V2, ephemeral). Buttons open Live, Upcoming, Results, Events, Rankings, Statistics, Meta, Maps, Pick'em, My VCT, Teams, Players, Search, Digest.
- Channel dashboard (persistent) keeps its 13-button classic embed and refreshes in place; clicks on it open new ephemeral panels, never edit the channel message.
- Empty states name the reason (no stored matches, state unavailable, GRID not configured, sample too small) and give the next command to try.
- Panels are ephemeral so personal lists, predictions and preferences stay private.

## Information hierarchy
- Profile Overview first (record, K/D/A, coverage), then tabs: Performance, Agent Pool, Maps, Teams, Events.
- Reports put summary first, then map/agent bars, then methodology notes.
- Every calculated/proprietary metric is labelled (ArrowWee's Player Form, Consistency Index, Power Ranking).

## Mobile / desktop
- Embeds stay under 4000 characters, short lines, no Markdown pipe tables.
- Components V2 dashboard uses one container with separators and three action rows; fits Discord desktop and mobile.
- Not visually tested on a real Discord client in this session (deploy needed); construction and JSON serialization tested offline.

## Privacy and safety
- Only the member who opened a panel can use its buttons/selects (`_OwnedView`).
- `/vct me` has **Delete My Data**; `/vct admin` commands need Manage Server.
- No betting, no payments, no personal data beyond Discord user ID and preferences.
