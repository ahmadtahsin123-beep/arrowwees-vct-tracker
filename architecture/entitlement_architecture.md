# Entitlement Architecture

Code: `vct_bot/entitlements.py`.

- Tiers: `free`, `pro`, `server_pro`, `organization` (ranked).
- `FEATURES` maps a feature name to its minimum tier, e.g. `pickem: free`, `report.image: pro`, `server.branding: server_pro`, `org.exports: organization`.
- `Entitlements.has(user_id, feature)` checks the member's tier; `tier_for` reads `default_tier` (`VCT_DEFAULT_TIER` env, default `free`) and `settings.entitlement_overrides` (JSON `user_id -> tier`).
- Local simulation: `/vct admin entitlement user tier` (Manage Server) or set the setting directly. All implemented Phase 6 features are `free`, so behaviour does not change today.
- No payment integration, no billing, no checkout. Entitlement checks are central; feature code should call `entitlements.has(...)` when paid features are introduced.
- `organization` tier exists only for future org tools; no org data is exposed today.
