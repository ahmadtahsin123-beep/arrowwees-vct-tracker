# Interaction Framework

- **Classic embed cards** (`RenderedCard`, `ComponentView`, `TeamView`, `PlayerView`, `EventView`, `ScorecardView`, `StatsView`) stay for persistent messages and existing tabs.
- **Components V2** (`components_v2.DashboardV2View` built with `discord.ui.LayoutView`): `/vct home` opens an ephemeral container with text sections, separators and three button action rows. Verified with `view.to_components()`: 1 container, 15 children, serializes on discord.py 2.7.1. No Components V2 media/gallery used because GRID Open Access gives no authorised media assets.
- **Owner-only views**: `product_ui._OwnedView` rejects controls from other members with an ephemeral message.
- **Pick'em flow**: choose match → optional score select → press team button → saved immediately; locked matches show disabled buttons and a lock message; server-side `save_prediction` enforces lock again.
- **Me view**: toggle results/digest/pause, delete data, open Pick'em.
- **MVP view**: select candidate from stored match players; vote replaces previous vote; tally shown live.
- Unknown component ids return a friendly "not available anymore" message instead of failing silently.
