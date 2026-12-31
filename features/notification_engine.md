# Notification Engine

Status: role alerts/reminders unchanged (working); followed-team DM results IMPLEMENTED BUT AWAITING REAL EVENT (DM result notifications, dedup; no live DM sent in tests); other personal alert types PARTIALLY IMPLEMENTED; digest schedule IMPLEMENTED BUT AWAITING REAL EVENT.

## Unified pieces
- **Role alerts** (existing): self-selected regional/global roles mentioned by 15-minute reminders.
- **Followed-team results** (`bot.send_followed_notifications`): every poll loop checks major finished matches from the last 24 h; followers of either team get one DM (`notifications_sent` prevents duplicates); respects `paused`, `notify_final`, `notify_followed`.
- **Weekly digest** (`bot._digest_once`): only if `/vct admin digest_setup enabled:true`; posts at most once every 6.5 days to `digest_channel_id` or the VCT channel; no role mentions.
- **Personal toggles** in `/vct me`: results, digest, pause/resume. Opt-in by design; digest off by default, results on by default only after a member follows a team.

## Not yet separate jobs
Match-start, tournament-start and player-appearance personal DMs. Discord rate limits are respected by keeping notifications per finished match, one per member, and catching Forbidden/HTTP errors. Do not spam: no more than one DM per followed match per member.
