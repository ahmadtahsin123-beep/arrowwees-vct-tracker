# Product Roadmap — Phase 6

State date: 2026-12-31. Base: ArrowWee's VCT Tracker 2.0 + Phase 5 historical engine.

## Wave 1 — Visual quality
- Central dashboard `/vct home` now opens a **Components V2** LayoutView (discord.py 2.7.1: `LayoutView`, `Container`, `TextDisplay`, `Separator`, `ActionRow`). The persistent channel dashboard keeps the classic embed path so already-posted messages stay editable.
- Dashboard sections: LIVE NOW, UPCOMING, MY FOLLOWING, LATEST RESULTS, UPCOMING EVENTS, 3 action rows (Live, Upcoming, Results, Events, Rankings, Statistics, Meta, Maps, Pick'em, My VCT, Teams, Players, Search, Digest, Home).
- Match centre, team/player/event panels keep their existing embed tabs; additions: form timeline, best/weakest maps, Player Form, Consistency Index.
- Status: IMPLEMENTED AND TESTED (view construction/serialization test; live Discord visual check pending deploy).

## Wave 2 — Analytical features
- Team form timeline + streak, map strength, H2H, agent meta + compositions, map intelligence, player form + consistency, reports, event report.
- Status: team form / H2H / meta / maps / player form: IMPLEMENTED AND TESTED or IMPLEMENTED WITH DATA LIMITATIONS (see feature catalogue).

## Wave 3 — Personalization
- `/vct follow`, `/vct unfollow`, `/vct me`, notification prefs, followed-team DM result notifications, recent views, `/vct follow` for team/player/event/region/map.
- Status: IMPLEMENTED AND TESTED (data); view: IMPLEMENTED, AWAITING LIVE CHECK; IMPLEMENTED BUT AWAITING REAL EVENT (DM result notifications, dedup; no live DM sent in tests).

## Wave 4 — Community engagement
- Pick'em: winner + exact score (3 + 2 points), lock at start time, global / monthly / event leaderboards, my picks.
- Match MVP community vote.
- Champion pick storage exists; bracket predictor UI, fantasy, trivia, watch parties remain future waves.

## Wave 5 — Advanced product features
- Digest `/vct digest` + optional weekly channel post.
- Private admin analytics `/vct admin analytics`.
- Entitlement framework (`free`, `pro`, `server_pro`, `organization`) with local simulation; every implemented feature is currently free.
- No payment integration, no paid service (see `monetization/`).
