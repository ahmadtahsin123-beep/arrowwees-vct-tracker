# `vct_bot/graphics.py` audit

## What the module does

Pure Pillow renderer. `render_card_image(embed)` draws an embed dict into a
1200px PNG, or an 8-frame animated GIF when the title marks a live match
(`_is_live`). No network, no files, no database. Returns
`(bytes, filename, animated)` or `None` when Pillow is missing or drawing fails.

## Call sites before Phase 7

| Location | Use |
|---|---|
| `views.card_kwargs` | Attached a rendered image to every bot card send/edit |
| `bot.open_home` | Rendered the dashboard PNG for the Components V2 MediaGallery |
| `bot.refresh_dashboard` → `card_kwargs` | Persistent dashboard image |
| `bot.upsert_card` → `card_kwargs` | Live/upcoming/finished match card images and GIF |
| `bot.send_reminder` → `card_kwargs` | Reminder images |
| `product_ui.py` → `card_kwargs` | Pick'em, MVP, My VCT images |
| `panels.py` / `product_panels.py` via delivery → `card_kwargs` | Team, player, event, stats, reports, alerts |

## Decision

| Piece | Decision | Reason |
|---|---|---|
| Full-dashboard PNG | Removed from default rendering | Tall image, tiny unreadable text, poor mobile layout |
| Full match-card PNG / live GIF | Removed from default rendering | Score text was not selectable; GIF costs CPU on Free plan |
| Full scorecard / result / reminder PNG | Removed from default rendering | Native embeds are lighter and crumb-readable |
| `render_card_image` function | Kept as optional export helper | Useful for shareable report images later; no default caller |
| Pillow dependency | Kept (`Pillow>=10,<14`) | Imported lazily by the export helper; tests use it |

## Current call sites

None in the bot runtime. `tests/test_ui_text_first.py` checks that `bot.py`,
`views.py`, `components_v2.py`, `panels.py`, `render.py` and `product_ui.py` do
not call `render_card_image`. `tests/test_graphics.py` still covers the export
helper itself.

## Re-enabling an export

Call `graphics.render_card_image(card.embeds[0])` directly in a dedicated
export path (for example a report share command). Do not route normal message
delivery through it again.
