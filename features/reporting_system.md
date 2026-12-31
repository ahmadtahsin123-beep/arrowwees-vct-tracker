# Reporting System

Status: IMPLEMENTED WITH DATA LIMITATIONS (text/bar embeds; PNG charts DESIGNED FOR FUTURE RELEASE).

Commands:
- `/vct report kind:Player name:` — overview, Form, Consistency, map win-rate bars, agent usage bars.
- `/vct report kind:Team name:` — record, form, streak, monthly form bars, map strength bars, events.
- `/vct report kind:Event name:` — event info, derived standings, top players, limitations.
- `/vct digest` — weekly digest embed.

Reports are embeds with Unicode bar charts (clean on mobile, no files). PNG image charts were not added: matplotlib is not a project dependency, and image generation/caching adds RAM/disk cost on FadeHost Free (256 MB / 3 GB). PNG reports are DESIGNED FOR FUTURE RELEASE; a lightweight renderer or external object storage would need a separate design. Nothing large is stored: reports are regenerated on demand from the SQLite DB.

Shareability: reports are ephemeral by default; members can copy the embed or re-run the command. A public share button is future work.
