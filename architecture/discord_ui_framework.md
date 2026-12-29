# Discord UI Framework

Target library: `discord.py>=2.4,<3` (installed locally: 2.7.1, which also
supports Components V2).

## Decision: structured embeds + legacy components

Components V2 (`discord.ui.LayoutView`, `Container`, `TextDisplay`) is
available in discord.py 2.7.1, but the production bot already has persistent
embed messages (match cards, alerts panel). Mixing Components V2 and embeds on
the same persistent message requires flag changes and a message rewrite, which
would risk the existing production history. The upgrade therefore uses:

- structured embeds with fields (no Markdown pipe tables),
- buttons, select menus, modals,
- ephemeral detailed panels,
- persistent views for the dashboard and match cards.

All components used are supported by discord.py 2.4 and newer, so the bot stays
compatible if the host installs an older 2.x release.

## Rendering split

- `render.py`: match card, reminder, scorecard, alerts panel (existing APIs
  preserved).
- `panels.py`: pure functions returning `RenderedCard` for dashboard, lists,
  team, player, event, rankings, stats, compare, favorites, search. No
  discord.py import, fully unit-tested.
- `views.py`: `ComponentView` (renders a `RenderedCard` and routes custom_ids
  to the bot dispatcher), `ScorecardView`, `TeamView`, `PlayerView`,
  `EventView`, `StatsView`, `AlertsView`, `SearchModal`, `TextPromptModal`.

## Scorecard layout

- Map page: header description (event, region, format, map, state, duration,
  score, data notes), then one team-total field and one field per player
  (`**Name** · Agent`, K/D/A, ADR, KPR, DMG, DT, HS raw count, FK star).
- Series Summary: map results and series totals in fields.
- Performance: team totals and top performers per map.
- Economy: end-of-map money, loadout, net worth per team and player.
- Controls: map select, Previous Map, Next Map, Series Summary, Performance,
  Economy, Map Scorecard, Back to Match, VLR link (only if verified).

## Custom ID scheme

| Prefix | Handler | Meaning |
|---|---|---|
| `vct:score:<match_id>` | `VCTBot.handle_component` | Open scorecard |
| `vct:view:<match_id>:<page>` | `VCTBot.handle_component` | Open scorecard page |
| `vct:mapnav:<match_id>:<n>` | `ScorecardView` | Previous/Next map |
| `vct:summary:<match_id>` | `ScorecardView` | Series summary |
| `vct:mapselect:<match_id>` | `MapSelect` | Choose map |
| `vct:alerts:<key>` | `VCTBot.on_interaction` | Toggle alert role |
| `vct:nav:<target>` | `VCTBot.open_nav` | Dashboard quick nav |
| `vct:pick:match/team/player/event` | `VCTBot.handle_component` | Select a result |
| `vct:rank:region` | `VCTBot.handle_component` | Change ranking region |
| `vct:teamnav:<page>` | `TeamView` | Team page/follow/compare |
| `vct:playernav:<page>` | `PlayerView` | Player page/follow/compare |
| `vct:eventnav:<page>` | `EventView` | Event page |
| `vct:stats:<filter>` | `StatsView` | Stats explorer filters |
| `vct:fav:remove` | `VCTBot.handle_component` | Remove favorite |

## Persistent messages

- Dashboard: one message in the configured channel, edited in place, hash-based
  skip, recreated only if deleted.
- Match cards: one message per approved match, edited in place.
- Alerts role panel: one self-selectable role panel (existing).
- Reminders: separate announcement messages (existing).

## Limits handled

- Embeds are truncated to Discord limits (title 256, description 4000, field
  values 1024, 25 fields). Lists paginate by caps (top N / select up to 25).
- Detailed panels are ephemeral to avoid channel noise.
- Views time out after 900 s (scorecard 300 s); persistent views never time out.
