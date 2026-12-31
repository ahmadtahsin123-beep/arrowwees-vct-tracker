# Phase 7 — Text-first UI redesign

## Rule

Information is shown as information, not as a picture.

- The bot uses native Discord embeds and Components V2 text for all data:
  dashboard, live cards, upcoming cards, results, scorecards, stats, events,
  reports, reminders, alerts, admin panels and search.
- Images are used only where they add visual identity: team logo thumbnails
  (from GRID `logoUrl`), and optional exported report graphics.
- No card is turned into a PNG or GIF for normal messages.

## What changed

| Area | Before (Phase 6 image cards) | After (Phase 7) |
|---|---|---|
| `views.card_kwargs` | Rendered PNG/GIF, attached file, slim embed | Always returns `{"embed": ...}` with the original native embed |
| `/vct home` | Components V2 plus full-dashboard PNG in MediaGallery | Components V2 text only |
| Persistent dashboard (`/vct refresh`) | Embed + PNG image | Native embed, structured sections |
| Live match card | Animated GIF | Native embed, selectable score text, LIVE indicator |
| Upcoming / result cards | PNG image | Native embed |
| Scorecard | PNG image | Native embed fields per player, map select, pagination |
| Team panel | PNG image | Native embed + team logo thumbnail |
| Player panel | PNG image | Native embed (GRID has no player photo) |
| Reminders / alerts / reports | PNG image | Native embed |
| `graphics.py` | Main render path | Optional export helper only |

## Backward compatibility

- No database, ingestion, GRID client, scheduler or notification code changed.
- All slash commands, buttons, selects, modal and persistent IDs are the same.
- Existing persistent channel messages (dashboard, match cards, alerts panel)
  change back to native embeds on their next edit/refresh. The bot removes the
  old attachment automatically because an edit without `attachments` clears it.
- `Pillow` stays in `requirements.txt` only for the optional export helper.

## Resource effect on FadeHost Free

- No PNG/GIF rendering per message, per button click or per dashboard refresh.
- No image bytes over the Discord API for normal cards.
- Lower CPU and memory use than the image-card version.

## Related docs

- `discord_embed_design.md`
- `dashboard_layout.md`
- `match_card_layout.md`
- `player_profile_layout.md`
- `team_profile_layout.md`
- `graphics_module_audit.md`
- `image_asset_policy.md`
- `mobile_ui_testing.md`
- `production_ui_test_report.md`
