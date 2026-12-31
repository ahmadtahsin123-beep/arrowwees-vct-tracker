"""Phase 6 data gathering for personalization, reports, MVP and admin analytics."""
from __future__ import annotations

from typing import Any

from . import analytics, intelligence, product_store
from .models import iso, parse_dt, utc_now


def _team_followed(row: dict[str, Any], follows: list[dict[str, Any]]) -> bool:
    names = set()
    for f in follows:
        if f.get("kind") != "team":
            continue
        names.add(str(f.get("key") or "").lower())
        names.add(str(f.get("label") or "").lower())
    for side in ("team1", "team2"):
        if str(row.get(f"{side}_id") or "").lower() in names or str(row.get(f"{side}_name") or "").lower() in names:
            return True
    return False


def me_data(db: Any, user_id: str, user_name: str = "") -> dict[str, Any]:
    uid = str(user_id)
    favs = db.list_favorites(uid)
    team_follows = [f for f in favs if f.get("kind") == "team"]
    upcoming = []
    if team_follows:
        now = utc_now()
        rows = db._fetchall(
            "SELECT * FROM matches WHERE status IN ('upcoming','postponed') AND scheduled_at>=? ORDER BY scheduled_at ASC LIMIT 200",
            (iso(now),),
        )
        upcoming = [r for r in rows if _team_followed(r, team_follows)][:6]
    recent = []
    if team_follows:
        rows = db._fetchall(
            "SELECT * FROM matches WHERE status='finished' ORDER BY scheduled_at DESC LIMIT 400"
        )
        recent = [r for r in rows if _team_followed(r, team_follows)][:6]
    standing = product_store.user_standing(db, uid, "all")
    preds = product_store.list_user_predictions(db, uid, 50)
    pick = {
        "predictions": len(preds), "points": 0, "correct": 0, "exact": 0, "rank": None,
    }
    if standing:
        pick.update({"points": standing["points"], "correct": standing["correct"], "exact": standing["exact"], "rank": standing["rank"]})
    return {
        "user_id": uid, "user_name": user_name or "", "favorites": favs,
        "upcoming_favorites": upcoming, "recent_favorites": recent, "pickem": pick,
        "prefs": product_store.get_prefs(db, uid), "recent_views": product_store.recent_views(db, uid, 6),
    }


def pickem_upcoming(db: Any, limit: int = 25) -> list[dict[str, Any]]:
    now = utc_now()
    return db._fetchall(
        "SELECT * FROM matches WHERE status IN ('upcoming','postponed') AND live_feed=1 AND scheduled_at>=? "
        "ORDER BY scheduled_at ASC LIMIT ?", (iso(now), int(limit))
    )


def mvp_candidates(db: Any, match_id: str) -> list[dict[str, Any]]:
    rows = db._fetchall(
        "SELECT player_id, name, team_name, COUNT(*) maps, SUM(kills) kills, SUM(deaths) deaths, "
        "SUM(assists) assists, SUM(damage_dealt) damage, SUM(rounds_played) rounds "
        "FROM player_stats WHERE match_id=? GROUP BY player_id, name, team_name "
        "ORDER BY (CASE WHEN SUM(rounds_played)>0 THEN SUM(damage_dealt)*1.0/SUM(rounds_played) ELSE 0 END) DESC, kills DESC LIMIT 25",
        (str(match_id),),
    )
    result = []
    for r in rows:
        result.append({
            "player_id": r["player_id"], "name": r["name"], "team_name": r["team_name"],
            "maps": int(r["maps"] or 0), "kills": int(r["kills"] or 0), "deaths": int(r["deaths"] or 0),
            "assists": int(r["assists"] or 0),
            "kd": round(r["kills"] / r["deaths"], 2) if r["deaths"] else None,
            "adr": round(r["damage"] / r["rounds"], 1) if r["rounds"] and r["damage"] else None,
        })
    return result


def analytics_summary(db: Any, days: int = 30) -> dict[str, Any]:
    def count(table: str) -> int:
        try:
            return int((db._fetchone(f"SELECT COUNT(*) n FROM {table}") or {}).get("n") or 0)
        except Exception:
            return 0
    return {
        "days": days,
        "kinds": product_store.event_counts(db, days=days),
        "top": product_store.top_events(db, days=days, limit=12),
        "predictions": count("pickem_predictions"),
        "votes": count("match_votes"),
        "favorites": count("favorites"),
        "prefs": count("user_prefs"),
        "cache": db.cache_count(),
        "events_total": count("analytics_events"),
    }


def build_report(bot: Any, kind: str, name: str) -> dict[str, Any] | None:
    """Build data for a text/bar-chart report. Raises no exceptions for missing data."""
    kind = (kind or "").lower()
    if kind == "player":
        profile = bot.platform._player_profile_sync(name) if hasattr(bot.platform, "_player_profile_sync") else analytics.player_profile(bot.db, name, recent_limit=10)
        if not profile:
            return None
        insights = intelligence.player_form(bot.db, str(profile.get("id") or "")) if profile.get("id") else None
        return {"kind": "player", "profile": profile, "insights": insights or {}}
    if kind == "team":
        profile = analytics.team_profile(bot.db, name)
        if not profile:
            return None
        form = intelligence.team_form(bot.db, str(profile.get("id") or ""), str(profile.get("name") or name))
        return {"kind": "team", "profile": profile, "form": form}
    if kind == "event":
        data = analytics.event_overview(bot.db, name)
        if not data:
            return None
        return {"kind": "event", "event": data}
    return None


def player_insights(db: Any, profile: dict[str, Any]) -> dict[str, Any]:
    pid = str(profile.get("id") or "")
    if not pid:
        return {"matches": 0, "form": None, "consistency": None, "reason": "Player ID is not known."}
    return intelligence.player_form(db, pid)
