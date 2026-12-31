# Feature Catalogue — Phase 6

| Feature | Status | Where | Notes |
|---|---|---|---|
| Central dashboard `/vct home` (Components V2) | IMPLEMENTED AND TESTED (view construction/serialization test; live Discord visual check pending deploy) | `components_v2.py`, `bot.open_home` | Ephemeral member dashboard; channel dashboard unchanged |
| `/vct meta` agent meta | IMPLEMENTED WITH DATA LIMITATIONS | `intelligence.agent_meta`, `product_panels.render_meta_panel` | Pick rate = maps with agent / all maps; pick win rate = share of player-picks whose team won; top 5-agent compositions; minimum sample |
| `/vct maps` map intelligence | IMPLEMENTED WITH DATA LIMITATIONS | `intelligence.map_intelligence` | Play rate, best teams, agents, players, regions; no attack/defence splits |
| `/vct h2h` | IMPLEMENTED AND TESTED | `intelligence.head_to_head` | Series/map wins, meetings, map breakdown, player stats in meetings |
| `/vct report player/team/event` | IMPLEMENTED WITH DATA LIMITATIONS (text/bar embeds; PNG charts DESIGNED FOR FUTURE RELEASE) | `product_service.build_report`, `product_panels.render_report_panel` | Text bars instead of PNG files |
| `/vct digest` + weekly post | IMPLEMENTED AND TESTED (renderer/data); automatic weekly post: IMPLEMENTED BUT AWAITING REAL EVENT | `intelligence.weekly_digest`, `bot._digest_once` | Admin opt-in `/vct admin digest_setup` |
| Player Form + Consistency | IMPLEMENTED AND TESTED | `intelligence.player_form`, PlayerView Performance page | Proprietary, methodology shown in panel |
| Team form timeline / streak / best-worst maps | IMPLEMENTED AND TESTED | `intelligence.team_form`, `panels.render_team_panel` | Based on stored finished matches |
| `/vct follow`, `/vct unfollow`, `/vct me` | IMPLEMENTED AND TESTED (data); view: IMPLEMENTED, AWAITING LIVE CHECK | `product_store`, `product_ui.MeView` | Private ephemeral; delete data button |
| Followed-team DM result notifications | IMPLEMENTED BUT AWAITING REAL EVENT (DM result notifications, dedup; no live DM sent in tests) | `bot.send_followed_notifications` | Opt-in, deduplicated, opt-out in `/vct me` |
| `/vct pickem` | IMPLEMENTED AND TESTED (engine, lock, scoring, leaderboards); interactive view: IMPLEMENTED, AWAITING LIVE CHECK | `product_store`, `product_ui.PickemView` | Free points, no betting; global/monthly/tournament leaderboards |
| `/vct mvp match_id` | IMPLEMENTED AND TESTED (storage/tally); view: IMPLEMENTED, AWAITING LIVE CHECK | `product_ui.MvpView` | Community opinion, not official |
| Champion picks storage | PARTIALLY IMPLEMENTED | `product_store.save_champion_pick` | No UI yet |
| Smart search maps/regions | PARTIALLY IMPLEMENTED | `analytics.search_local`, `platform.search`, `panels.render_search_panel` | Existing local + GRID search + map select; no pagination |
| Private admin analytics | IMPLEMENTED AND TESTED | `product_store.log_event`, `/vct admin analytics` | Aggregate counters only |
| Entitlement framework | IMPLEMENTED AND TESTED | `entitlements.py`, `/vct admin entitlement` | Simulation only; all features free |
| Fantasy esports | DESIGNED FOR FUTURE RELEASE | `features/fantasy_system.md` | Needs data/product design |
| Tournament bracket predictor | PARTIALLY IMPLEMENTED (champion picks storage only; bracket paths BLOCKED BY DATA ACCESS) | `features/pickem_system.md` | GRID OA has no bracket graph |
| Trivia / guess player / team / watch parties | DESIGNED FOR FUTURE RELEASE | `features/pickem_system.md` | No code yet |
| PNG charts / image reports | DESIGNED FOR FUTURE RELEASE | `features/reporting_system.md` | Avoids memory/disk cost on 256 MB free plan |
