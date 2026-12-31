"""Feature entitlement layer (Phase 6).

No payment integration is active. All implemented features are available to
every user in the `free` tier. The layer exists so future premium features can
be switched on centrally (see `monetization/` docs).

Local simulation: `/vct admin entitlement` or `settings` key
`entitlement_overrides` (JSON object user_id -> tier). Environment variable
`VCT_DEFAULT_TIER` sets the default tier for testing.
"""
from __future__ import annotations

import json
import os
from typing import Any

TIERS = ("free", "pro", "server_pro", "organization")
TIER_RANK = {name: i for i, name in enumerate(TIERS)}

# feature -> minimum tier. Everything implemented today is free.
FEATURES: dict[str, str] = {
    "dashboard": "free",
    "match.centre": "free",
    "team.profile": "free",
    "player.profile": "free",
    "event.centre": "free",
    "rankings": "free",
    "stats.explorer": "free",
    "meta.explorer": "free",
    "maps.explorer": "free",
    "h2h": "free",
    "search": "free",
    "pickem": "free",
    "mvp.vote": "free",
    "digest": "free",
    "report.text": "free",
    "me.dashboard": "free",
    "watchlist": "free",
    "alerts.roles": "free",
    # Planned paid-tier capabilities (not built yet; listed for the matrix).
    "report.image": "pro",
    "picker.advanced_filters": "pro",
    "fantasy.league": "pro",
    "server.branding": "server_pro",
    "server.community_leaderboards": "server_pro",
    "org.exports": "organization",
}


class Entitlements:
    def __init__(self, db: Any, *, default_tier: str | None = None):
        self.db = db
        self.default_tier = (default_tier or os.environ.get("VCT_DEFAULT_TIER") or "free").strip().lower()
        if self.default_tier not in TIERS:
            self.default_tier = "free"

    def _overrides(self) -> dict[str, str]:
        raw = self.db.get_setting("entitlement_overrides") or {}
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except ValueError:
                raw = {}
        return raw if isinstance(raw, dict) else {}

    def tier_for(self, user_id: str | None = None, *, guild_owner: bool = False) -> str:
        if guild_owner:
            return "organization"
        overrides = self._overrides()
        if user_id and str(user_id) in overrides:
            tier = str(overrides[str(user_id)]).lower()
            if tier in TIERS:
                return tier
        return self.default_tier

    def has(self, user_id: str | None, feature: str, *, guild_owner: bool = False) -> bool:
        required = FEATURES.get(feature, "free")
        return TIER_RANK[self.tier_for(user_id, guild_owner=guild_owner)] >= TIER_RANK[required]

    def set_override(self, user_id: str, tier: str | None) -> dict[str, str]:
        overrides = self._overrides()
        if tier is None or str(tier).lower() == "reset":
            overrides.pop(str(user_id), None)
        else:
            tier = str(tier).lower()
            if tier not in TIERS:
                raise ValueError("tier must be free, pro, server_pro, organization or reset")
            overrides[str(user_id)] = tier
        self.db.set_setting("entitlement_overrides", overrides)
        return overrides

    def matrix(self) -> list[tuple[str, str]]:
        return sorted(FEATURES.items())
