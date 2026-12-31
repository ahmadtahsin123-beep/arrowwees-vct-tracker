# Personalization & Watchlists

Status: IMPLEMENTED AND TESTED (data); view: IMPLEMENTED, AWAITING LIVE CHECK.

## Commands
- `/vct follow kind name` — follow a team, player, event, region or map (toggles).
- `/vct unfollow kind [name]` — remove one follow or all follows of a kind.
- `/vct favorites` — list followed items with remove buttons.
- `/vct me` — personal home: followed items, next favourite matches (major and lower-tier stored matches of followed teams), recent favourite results, Pick'em points/rank, notification prefs, recently viewed profiles. Buttons: toggle followed results, toggle weekly digest, pause/resume notifications, delete my data, open Pick'em.
- `/vct follow` and `/vct me` replies are ephemeral; data is keyed by Discord user ID only.

## Storage
`favorites` (existing), `user_prefs`, `user_recent`, `pickem_predictions`, `match_votes`, `notifications_sent`. Delete My Data removes prefs, favourites, predictions, champion picks, MVP votes, recent views and notification dedup rows.

## Followed player/event notifications
Followed team result DMs are implemented. Followed-player appearance and event-start notifications are not separate jobs yet (PARTIALLY IMPLEMENTED); reminder roles cover match reminders.
