# Personalization: Favorites, Alerts and Search

## Favorites

- **Follow Team** button on every team panel (`/vct team`).
- **Follow Player** button on every player panel (`/vct player`).
- `/vct favorites` lists the member's followed teams and players; a select menu
  removes a favorite.
- Stored per Discord user in the `favorites` table (`user_id`, `kind`, `key`,
  `label`).
- Follow buttons toggle the state and confirm ephemerally.

## Alerts

- The existing self-selectable alert role panel in `#vct-live-centre` is kept
  (`vct:alerts:*` handled in `VCTBot.on_interaction`).
- `/vct alerts` shows the same role buttons ephemerally for the member.
- `/vct admin alerts` (alias of `setup-alerts`) re-posts or refreshes the panel.
- 15-minute match reminders still ping the selected role only; @everyone and
  user mentions remain blocked.

## Search and discovery

- `/vct search query` searches stored teams/players/events/matches and cached
  GRID team/player results. Results open through select menus.
- Dashboard **Search**, **Teams**, **Players** buttons open modals with the same
  search/panel behaviour.
- Slash-command autocomplete: `/vct team`, `/vct player`, `/vct event`,
  `/vct match`, `/vct compare`, `/vct rankings` use local cached indexes (no API
  call during typing).

## Limitations

- Followed-team DM notifications and per-user notification frequency are not
  implemented; match alerts continue through Discord roles (opt-in).
- Region and event favorites are supported by the table schema but no UI button
  exists yet.
- `/vct favorites` is shown in the dashboard/panel framework, not yet linked
  from quick-nav buttons.

## State

PARTIALLY IMPLEMENTED (favorites, role alerts, search complete; personalized
DM alerts not built).
