"""Derived analytics built only from stored official GRID match data.

Nothing in this module calls an external API. Every value is calculated from
match records and Series State player statistics already stored by the bot.
Calculated metrics are labelled as calculated in the Discord panels.

Metrics GRID Open Access does not provide (ACS, KAST, Rating, headshot-kill
percentage, first deaths, clutches, round economy) are deliberately absent.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from .models import parse_dt, utc_now

POWER_RANKING_K = 24.0
POWER_RANKING_START = 1000.0

METRICS: dict[str, dict[str, str]] = {
    "kd": {"label": "K/D", "formula": "kills / deaths"},
    "adr": {"label": "ADR", "formula": "damage dealt / rounds played"},
    "kpr": {"label": "KPR", "formula": "kills / rounds played"},
    "apr": {"label": "APR", "formula": "assists / rounds played"},
    "fk": {"label": "FK maps", "formula": "maps where GRID firstKill is true"},
    "kills": {"label": "Total kills", "formula": "sum of GRID kills"},
    "assists": {"label": "Total assists", "formula": "sum of GRID assists"},
    "damage": {"label": "Total damage", "formula": "sum of GRID damageDealt"},
    "hs": {"label": "HS / map", "formula": "GRID headshot count / maps (raw count, not %)"},
    "agent_usage": {"label": "Agent usage", "formula": "maps played on each agent"},
}

REGIONS = ("World", "International", "Americas", "EMEA", "Pacific", "China")


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _safe_div(a: float, b: float) -> float | None:
    if not b:
        return None
    return a / b


def _round(value: float | None, places: int = 2) -> float | None:
    return round(value, places) if value is not None else None


def _team_names(row: dict[str, Any]) -> tuple[str, str]:
    return str(row.get("team1_name") or "TBD"), str(row.get("team2_name") or "TBD")


def _winner_side(row: dict[str, Any]) -> int | None:
    winner_id = str(row.get("winner_team_id") or "")
    if winner_id:
        if winner_id == str(row.get("team1_id") or ""):
            return 1
        if winner_id == str(row.get("team2_id") or ""):
            return 2
    s1, s2 = int(row.get("series1") or 0), int(row.get("series2") or 0)
    if s1 != s2:
        return 1 if s1 > s2 else 2
    return None


def _team_side(row: dict[str, Any], team_id: str | None, team_name: str | None) -> int | None:
    if team_id:
        if str(row.get("team1_id") or "") == str(team_id):
            return 1
        if str(row.get("team2_id") or "") == str(team_id):
            return 2
    if team_name:
        wanted = team_name.lower()
        if str(row.get("team1_name") or "").lower() == wanted:
            return 1
        if str(row.get("team2_name") or "").lower() == wanted:
            return 2
    return None


def _is_placeholder(name: str) -> bool:
    lowered = (name or "").strip().lower()
    return not lowered or lowered == "tbd" or lowered.startswith("tbd-") or lowered.startswith("tbd ")


def _result_for_side(row: dict[str, Any], side: int | None) -> str | None:
    winner = _winner_side(row)
    if winner is None or side is None:
        return None
    return "W" if winner == side else "L"


def _row_short_date(row: dict[str, Any]) -> str:
    dt = parse_dt(row.get("scheduled_at"))
    return dt.strftime("%d %b %Y") if dt else "date unknown"


def _rows_for_db(db: Any) -> list[dict[str, Any]]:
    """All finished stored matches. No recent-500 cap: profiles use full history."""
    return db.all_finished_match_rows()


def period_bounds(period: str | None, now: datetime | None = None) -> tuple[str | None, str | None]:
    """Return (start_iso, end_iso) for a period filter name."""
    key = (period or "all").strip().lower()
    if key in ("", "all", "career", "all_time"):
        return None, None
    now = now or utc_now()
    if key in ("30d", "last30", "30 days"):
        return (now - timedelta(days=30)).isoformat(), None
    if key in ("90d", "last90", "90 days"):
        return (now - timedelta(days=90)).isoformat(), None
    if key in ("current_season", "season", "current"):
        start = datetime(now.year, 1, 1, tzinfo=timezone.utc)
        end = datetime(now.year + 1, 1, 1, tzinfo=timezone.utc)
        return start.isoformat(), end.isoformat()
    if key in ("previous_season", "last_season", "previous"):
        start = datetime(now.year - 1, 1, 1, tzinfo=timezone.utc)
        end = datetime(now.year, 1, 1, tzinfo=timezone.utc)
        return start.isoformat(), end.isoformat()
    return None, None


def _row_matches_scheduled(row: dict[str, Any], start: str | None, end: str | None) -> bool:
    when = str(row.get("scheduled_at") or "")
    if start and when < start:
        return False
    if end and when >= end:
        return False
    return True


def _row_matches_filters(
    row: dict[str, Any],
    *,
    start: str | None = None,
    end: str | None = None,
    event: str | None = None,
    region: str | None = None,
) -> bool:
    if not _row_matches_scheduled(row, start, end):
        return False
    if event and event.lower() not in str(row.get("event_name") or "").lower() and event.lower() not in str(row.get("tournament_name") or "").lower():
        return False
    if region and region not in ("All", "World") and str(row.get("region") or "") != region:
        return False
    return True


# ---------------------------------------------------------------------------
# power rankings
# ---------------------------------------------------------------------------
def compute_power_rankings(db: Any, region: str = "World", limit: int = 15) -> dict[str, Any]:
    """ArrowWee's Power Ranking: transparent Elo-like score from stored results."""
    rows = db.all_finished_match_rows()
    rows.sort(key=lambda r: str(r.get("scheduled_at") or ""))
    wanted = (region or "World").strip()
    teams: dict[str, dict[str, Any]] = {}

    def ensure(team_id: str, name: str, short: str, logo: str | None, row_region: str) -> dict[str, Any] | None:
        if _is_placeholder(name):
            return None
        key = team_id or name.lower()
        entry = teams.get(key)
        if entry is None:
            entry = {
                "key": key, "id": team_id, "name": name, "short": short, "logo": logo,
                "region": row_region or "Unknown", "rating": POWER_RANKING_START,
                "played": 0, "wins": 0, "losses": 0,
            }
            teams[key] = entry
        else:
            if short:
                entry["short"] = short
            if logo:
                entry["logo"] = logo
        return entry

    for row in rows:
        row_region = str(row.get("region") or "Unknown")
        if wanted not in ("World", "") and row_region != wanted:
            continue
        winner = _winner_side(row)
        if winner is None:
            continue
        t1_name, t2_name = _team_names(row)
        e1 = ensure(str(row.get("team1_id") or ""), t1_name, str(row.get("team1_short") or ""), row.get("team1_logo"), row_region)
        e2 = ensure(str(row.get("team2_id") or ""), t2_name, str(row.get("team2_short") or ""), row.get("team2_logo"), row_region)
        if e1 is None or e2 is None or e1["key"] == e2["key"]:
            continue
        expected1 = 1.0 / (1.0 + 10.0 ** ((e2["rating"] - e1["rating"]) / 400.0))
        actual1 = 1.0 if winner == 1 else 0.0
        delta = POWER_RANKING_K * (actual1 - expected1)
        e1["rating"] += delta
        e2["rating"] -= delta
        for entry, won in ((e1, winner == 1), (e2, winner == 2)):
            entry["played"] += 1
            entry["wins" if won else "losses"] += 1

    table = sorted(teams.values(), key=lambda t: (-t["rating"], -t["wins"], t["name"].lower()))
    for idx, entry in enumerate(table, start=1):
        entry["rank"] = idx
        entry["rating"] = round(entry["rating"], 1)
    return {
        "region": wanted,
        "rows": table[: max(1, limit)],
        "total_teams": len(table),
        "formula": (
            f"Start {int(POWER_RANKING_START)}. For each stored finished VALORANT match (oldest first): "
            f"expected = 1 / (1 + 10 ^ ((opponent rating - team rating) / 400)); "
            f"change = {int(POWER_RANKING_K)} x (result - expected), result = 1 for a win and 0 for a loss."
        ),
        "label": "ARROWWEE'S POWER RANKING",
        "note": "Proprietary form rating calculated by this bot from stored GRID results. Not an official Riot, GRID or VLR ranking.",
    }


# ---------------------------------------------------------------------------
# team profiles
# ---------------------------------------------------------------------------
def team_profile(
    db: Any,
    query: str,
    team_id: str | None = None,
    *,
    period: str | None = "all",
    event: str | None = None,
    region: str | None = None,
    opponent: str | None = None,
    map_filter: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Build a team profile from ALL stored matches (no recent-row limit)."""
    wanted = (query or "").strip().lower()
    matched: list[dict[str, Any]] = []
    if team_id:
        matched = db.team_matches(str(team_id), "")
    if not matched and wanted:
        matched = db.team_matches("", wanted)
    if not matched:
        return None

    # Resolve the canonical team identity from the strongest row match.
    identity = None
    for row in matched:
        if team_id:
            if team_id == str(row.get("team1_id") or ""):
                identity = (team_id, row.get("team1_name"), row.get("team1_short"), row.get("team1_logo"))
                break
            if team_id == str(row.get("team2_id") or ""):
                identity = (team_id, row.get("team2_name"), row.get("team2_short"), row.get("team2_logo"))
                break
    if identity is None:
        for row in matched:
            for id_key, name_key, short_key, logo_key in (
                ("team1_id", "team1_name", "team1_short", "team1_logo"),
                ("team2_id", "team2_name", "team2_short", "team2_logo"),
            ):
                name = str(row.get(name_key) or "")
                short = str(row.get(short_key) or "")
                if wanted and (wanted in name.lower() or wanted in short.lower() or name.lower() == wanted):
                    identity = (str(row.get(id_key) or ""), name, short, row.get(logo_key))
                    break
            if identity:
                break
    if identity is None:
        identity = (str(matched[0].get("team1_id") or ""), matched[0].get("team1_name"), matched[0].get("team1_short"), matched[0].get("team1_logo"))

    resolved_id, name, short, logo = identity
    name = str(name or query)

    selected: list[dict[str, Any]] = []
    for row in matched:
        if resolved_id and resolved_id in (str(row.get("team1_id") or ""), str(row.get("team2_id") or "")):
            selected.append(row)
        elif str(row.get("team1_name") or "").lower() == name.lower() or str(row.get("team2_name") or "").lower() == name.lower():
            selected.append(row)
    if not selected:
        selected = matched

    def _opponent_name(row: dict[str, Any]) -> str:
        if resolved_id:
            if str(row.get("team1_id") or "") == resolved_id:
                return str(row.get("team2_name") or "")
            if str(row.get("team2_id") or "") == resolved_id:
                return str(row.get("team1_name") or "")
        if str(row.get("team1_name") or "").lower() == name.lower():
            return str(row.get("team2_name") or "")
        return str(row.get("team1_name") or "")

    start_iso, end_iso = period_bounds(period, now)
    filtered = [
        r for r in selected
        if _row_matches_filters(r, start=start_iso, end=end_iso, event=event, region=region)
        and (not opponent or opponent.lower() in _opponent_name(r).lower())
    ]

    finished = sorted([r for r in filtered if r.get("status") == "finished"], key=lambda r: str(r.get("scheduled_at") or ""), reverse=True)
    upcoming = sorted(
        [r for r in selected if r.get("status") in ("upcoming", "live", "postponed")],
        key=lambda r: str(r.get("scheduled_at") or ""),
    )

    wins = losses = 0
    form: list[str] = []
    map_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"played": 0, "wins": 0, "losses": 0, "rounds_won": 0, "rounds_lost": 0})
    events: Counter[str] = Counter()
    region_votes: Counter[str] = Counter()

    for row in finished:
        events[str(row.get("event_name") or "VCT Event")] += 1
        if row.get("region") and row.get("region") != "Unknown":
            region_votes[str(row["region"])] += 1

    for row in reversed(finished):
        side = _team_side(row, resolved_id, name)
        result = _result_for_side(row, side)
        if result == "W":
            wins += 1
            form.append("W")
        elif result == "L":
            losses += 1
            form.append("L")
    form = form[-5:]

    for row in finished:
        side = _team_side(row, resolved_id, name)
        if side is None:
            continue
        for game in db.get_games(row["id"]):
            map_name = str(game.get("map_name") or "Unknown")
            if map_filter and map_filter.lower() not in ("all", map_name.lower()):
                continue
            score1, score2 = int(game.get("team1_score") or 0), int(game.get("team2_score") or 0)
            team_score, opp_score = (score1, score2) if side == 1 else (score2, score1)
            entry = map_stats[map_name]
            entry["played"] += 1
            entry["rounds_won"] += team_score
            entry["rounds_lost"] += opp_score
            if team_score > opp_score:
                entry["wins"] += 1
            elif team_score < opp_score:
                entry["losses"] += 1

    # Player aggregates for this team from stored player stats (SQL filtered).
    finished_ids = {str(r["id"]) for r in finished}
    stats_rows = db.team_stat_rows(resolved_id, name)
    team_rows = [r for r in stats_rows if str(r.get("match_id")) in finished_ids]
    player_aggs: dict[str, dict[str, Any]] = {}
    for r in team_rows:
        key = str(r.get("player_id") or r.get("player_name") or "unknown")
        agg = player_aggs.setdefault(key, {
            "name": str(r.get("player_name") or "Unknown"), "maps": set(), "rounds": 0,
            "kills": 0, "deaths": 0, "assists": 0, "damage": 0, "first_kills": 0, "agents": Counter(),
        })
        agg["name"] = str(r.get("player_name") or agg["name"])
        agg["maps"].add((r.get("match_id"), r.get("game_number")))
        agg["rounds"] += int(r.get("rounds_played") or 0)
        agg["kills"] += int(r.get("kills") or 0)
        agg["deaths"] += int(r.get("deaths") or 0)
        agg["assists"] += int(r.get("assists") or 0)
        agg["damage"] += int(r.get("damage_dealt") or 0)
        if r.get("first_kill"):
            agg["first_kills"] += 1
        if r.get("agent"):
            agg["agents"][str(r["agent"])] += 1
    players = []
    for agg in player_aggs.values():
        maps = len(agg["maps"])
        adr = _safe_div(agg["damage"], agg["rounds"])
        kd = _safe_div(agg["kills"], agg["deaths"])
        players.append({
            "name": agg["name"], "maps": maps, "rounds": agg["rounds"], "kills": agg["kills"],
            "deaths": agg["deaths"], "assists": agg["assists"], "adr": _round(adr, 1),
            "kd": _round(kd, 2), "first_kills": agg["first_kills"],
            "top_agent": agg["agents"].most_common(1)[0][0] if agg["agents"] else "—",
        })
    players.sort(key=lambda p: (-(p["adr"] or 0), -(p["kd"] or 0), p["name"].lower()))

    rankings = compute_power_rankings(db, "World", 100)
    rank = next((r for r in rankings["rows"] if r["name"].lower() == name.lower()), None)

    return {
        "id": resolved_id,
        "name": name,
        "short": str(short or ""),
        "logo": logo,
        "region": region_votes.most_common(1)[0][0] if region_votes else (rank["region"] if rank else "Unknown"),
        "played": wins + losses,
        "wins": wins,
        "losses": losses,
        "win_rate": _round(_safe_div(wins, wins + losses) * 100 if wins + losses else None, 1),
        "form": form,
        "map_stats": dict(map_stats),
        "events": dict(events),
        "players": players,
        "recent": finished[:12],
        "upcoming": upcoming[:12],
        "rank": rank["rank"] if rank else None,
        "rating": rank["rating"] if rank else None,
        "rating_total_teams": rankings["total_teams"],
        "filters": {
            "period": period or "all", "event": event, "region": region,
            "opponent": opponent, "map": map_filter,
        },
        "all_time_played": sum(1 for r in selected if r.get("status") == "finished"),
    }


# ---------------------------------------------------------------------------
# player profiles and statistics
# ---------------------------------------------------------------------------
def _aggregate_player_rows(rows: list[dict[str, Any]], group_key: str = "player") -> dict[str, dict[str, Any]]:
    """Group stat rows into per-player aggregates.

    group_key='player' groups by player id; group_key='agent' groups by agent.
    """
    aggs: dict[str, dict[str, Any]] = {}
    for r in rows:
        if group_key == "agent":
            key = str(r.get("agent") or "Unknown")
        else:
            key = str(r.get("player_id") or r.get("player_name") or "unknown")
        agg = aggs.setdefault(key, {
            "key": key,
            "player_id": str(r.get("player_id") or ""),
            "name": str(r.get("player_name") or "Unknown") if group_key == "player" else key,
            "teams": Counter(), "agents": Counter(), "events": set(),
            "maps": set(), "match_ids": set(),
            "rounds": 0, "kills": 0, "deaths": 0, "assists": 0, "headshots": 0,
            "damage": 0, "damage_taken": 0, "first_kills": 0,
            "map_rows": defaultdict(lambda: {"maps": 0, "maps_set": set(), "rounds": 0, "kills": 0, "deaths": 0, "assists": 0, "damage": 0, "first_kills": 0, "wins": 0}),
            "agent_rows": defaultdict(lambda: {"maps_set": set(), "rounds": 0, "kills": 0, "deaths": 0, "assists": 0, "damage": 0, "first_kills": 0, "wins": 0}),
        })
        team_name = str(r.get("team_name") or "")
        agent = str(r.get("agent") or "Unknown")
        if team_name:
            agg["teams"][team_name] += 1
        if agent != "Unknown":
            agg["agents"][agent] += 1
        event_name = str(r.get("event_name") or "")
        if event_name:
            agg["events"].add(event_name)
        map_key = (r.get("match_id"), r.get("game_number"))
        agg["maps"].add(map_key)
        agg["match_ids"].add(r.get("match_id"))
        rounds = int(r.get("rounds_played") or 0)
        kills = int(r.get("kills") or 0)
        deaths = int(r.get("deaths") or 0)
        assists = int(r.get("assists") or 0)
        damage = int(r.get("damage_dealt") or 0)
        first_kill = 1 if r.get("first_kill") else 0
        agg["rounds"] += rounds
        agg["kills"] += kills
        agg["deaths"] += deaths
        agg["assists"] += assists
        agg["headshots"] += int(r.get("headshots") or 0)
        agg["damage"] += damage
        agg["damage_taken"] += int(r.get("damage_taken") or 0)
        agg["first_kills"] += first_kill
        map_name = str(r.get("map_name") or "Unknown")
        won_map = bool(str(r.get("map_winner_team_id") or "")) and str(r.get("map_winner_team_id") or "") == str(r.get("player_team_id") or "")
        m = agg["map_rows"][map_name]
        m["maps_set"].add(map_key)
        m["rounds"] += rounds
        m["kills"] += kills
        m["deaths"] += deaths
        m["assists"] += assists
        m["damage"] += damage
        m["first_kills"] += first_kill
        if won_map:
            m["wins"] += 1
        a = agg["agent_rows"][agent]
        a["maps_set"].add(map_key)
        a["rounds"] += rounds
        a["kills"] += kills
        a["deaths"] += deaths
        a["assists"] += assists
        a["damage"] += damage
        a["first_kills"] += first_kill
        if won_map:
            a["wins"] += 1
    return aggs


def player_metrics(agg: dict[str, Any]) -> dict[str, Any]:
    maps = len(agg["maps"])
    rounds = agg["rounds"]
    kd = _safe_div(agg["kills"], agg["deaths"])
    adr = _safe_div(agg["damage"], rounds)
    kpr = _safe_div(agg["kills"], rounds)
    apr = _safe_div(agg["assists"], rounds)
    return {
        "maps": maps,
        "matches": len(agg["match_ids"]),
        "rounds": rounds,
        "kills": agg["kills"],
        "deaths": agg["deaths"],
        "assists": agg["assists"],
        "headshots": agg["headshots"],
        "damage": agg["damage"],
        "damage_taken": agg["damage_taken"],
        "first_kills": agg["first_kills"],
        "kd": _round(kd, 2),
        "adr": _round(adr, 1),
        "kpr": _round(kpr, 2),
        "apr": _round(apr, 2),
        "fk_per_map": _round(_safe_div(agg["first_kills"], maps), 2),
        "hs_per_map": _round(_safe_div(agg["headshots"], maps), 1),
        "top_agent": agg["agents"].most_common(1)[0][0] if agg["agents"] else "—",
        "team": agg["teams"].most_common(1)[0][0] if agg["teams"] else "Unknown",
    }


def _metric_value(metrics: dict[str, Any], metric: str) -> float | None:
    return {
        "kd": metrics.get("kd"),
        "adr": metrics.get("adr"),
        "kpr": metrics.get("kpr"),
        "apr": metrics.get("apr"),
        "fk": metrics.get("fk_per_map"),
        "kills": metrics.get("kills"),
        "assists": metrics.get("assists"),
        "damage": metrics.get("damage"),
        "hs": metrics.get("hs_per_map"),
    }.get(metric)


def _find_player_id(db: Any, query: str) -> str:
    """Resolve a player nickname to a stable GRID player ID (exact first)."""
    wanted = (query or "").strip().lower()
    if not wanted:
        return ""
    row = db._fetchone(
        "SELECT player_id FROM player_stats WHERE lower(name)=? GROUP BY player_id ORDER BY COUNT(*) DESC LIMIT 1",
        (wanted,),
    )
    if row:
        return str(row["player_id"])
    row = db._fetchone(
        "SELECT player_id FROM player_stats WHERE lower(name) LIKE ? GROUP BY player_id ORDER BY COUNT(*) DESC LIMIT 1",
        (f"%{wanted}%",),
    )
    return str(row["player_id"]) if row else ""


def player_profile(
    db: Any,
    query: str,
    player_id: str | None = None,
    *,
    period: str | None = "all",
    event: str | None = None,
    region: str | None = None,
    team: str | None = None,
    agent: str | None = None,
    recent_limit: int | None = 10,
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Build a player career profile from ALL stored matches (SQL filtered)."""
    wanted = (query or "").strip().lower()
    resolved_id = str(player_id or "")
    selected: list[dict[str, Any]] = []
    display_name = query
    if resolved_id:
        selected = db.player_stat_rows(player_id=resolved_id)
    if not selected and wanted:
        selected = db.player_stat_rows(name=wanted)
        if not selected:
            resolved_id = _find_player_id(db, wanted)
            if resolved_id:
                selected = db.player_stat_rows(player_id=resolved_id)
    if not selected:
        return None
    display_name = str(selected[0].get("player_name") or query)
    start_iso, end_iso = period_bounds(period, now)

    def _keep(r: dict[str, Any]) -> bool:
        if not _row_matches_filters(r, start=start_iso, end=end_iso, event=event, region=region):
            return False
        if team and team.lower() not in str(r.get("team_name") or "").lower():
            return False
        if agent and agent.lower() != "all" and str(r.get("agent") or "").lower() != agent.lower():
            return False
        return True

    selected = [r for r in selected if _keep(r)]
    if not selected:
        return None

    aggs = _aggregate_player_rows(selected, "player")
    key = next(iter(aggs))
    agg = aggs[key]
    metrics = player_metrics(agg)

    # Recent matches: aggregate the player's rows per match.
    by_match: dict[str, dict[str, Any]] = {}
    for r in selected:
        entry = by_match.setdefault(str(r.get("match_id")), {
            "match_id": r.get("match_id"), "event_name": r.get("event_name"),
            "scheduled_at": r.get("scheduled_at"), "team_name": r.get("team_name"),
            "team1_id": r.get("team1_id"), "team2_id": r.get("team2_id"),
            "team1_name": r.get("team1_name"), "team2_name": r.get("team2_name"),
            "series1": r.get("series1"), "series2": r.get("series2"),
            "winner_team_id": r.get("winner_team_id"), "player_team_id": r.get("player_team_id"),
            "kills": 0, "deaths": 0, "assists": 0, "damage": 0, "rounds": 0, "maps": set(),
        })
        entry["kills"] += int(r.get("kills") or 0)
        entry["deaths"] += int(r.get("deaths") or 0)
        entry["assists"] += int(r.get("assists") or 0)
        entry["damage"] += int(r.get("damage_dealt") or 0)
        entry["rounds"] += int(r.get("rounds_played") or 0)
        entry["maps"].add(r.get("map_name"))

    total_matches = len(by_match)
    wins = losses = 0
    for entry in by_match.values():
        winner_id = str(entry.get("winner_team_id") or "")
        p_team = str(entry.get("player_team_id") or "")
        t1, t2 = str(entry.get("team1_id") or ""), str(entry.get("team2_id") or "")
        if winner_id and p_team and p_team in (t1, t2):
            if winner_id == p_team:
                wins += 1
            else:
                losses += 1
    ordered = sorted(by_match.values(), key=lambda e: str(e.get("scheduled_at") or ""), reverse=True)
    limit = recent_limit or total_matches
    recent = []
    for entry in ordered[:max(0, int(limit))]:
        adr = _safe_div(entry["damage"], entry["rounds"])
        kd = _safe_div(entry["kills"], entry["deaths"])
        winner_id = str(entry.get("winner_team_id") or "")
        p_team = str(entry.get("player_team_id") or "")
        result = None
        if winner_id and p_team in (str(entry.get("team1_id") or ""), str(entry.get("team2_id") or "")):
            result = "W" if winner_id == p_team else "L"
        recent.append({
            "match_id": entry["match_id"], "event_name": entry["event_name"],
            "scheduled_at": entry["scheduled_at"], "team_name": entry["team_name"],
            "team1_name": entry["team1_name"], "team2_name": entry["team2_name"],
            "series1": entry["series1"], "series2": entry["series2"], "result": result,
            "maps": len(entry["maps"]), "kills": entry["kills"], "deaths": entry["deaths"],
            "assists": entry["assists"], "adr": _round(adr, 1), "kd": _round(kd, 2),
        })

    total_maps = len(agg["maps"])
    maps = []
    for map_name, m in agg["map_rows"].items():
        map_count = len(m["maps_set"])
        maps.append({
            "map_name": map_name, "maps": map_count,
            "wins": m.get("wins", 0),
            "win_rate": _round(_safe_div(m.get("wins", 0), map_count) * 100, 1) if map_count else None,
            "adr": _round(_safe_div(m["damage"], m["rounds"]), 1),
            "kd": _round(_safe_div(m["kills"], m["deaths"]), 2),
            "kills": m["kills"], "deaths": m["deaths"], "assists": m["assists"],
            "rounds": m["rounds"],
        })
    maps.sort(key=lambda m: (-m["maps"], m["map_name"]))

    agents = []
    for agent_name, a in agg["agent_rows"].items():
        agent_maps = len(a["maps_set"])
        agents.append({
            "agent": agent_name, "maps": agent_maps,
            "usage": _round(_safe_div(agent_maps, total_maps) * 100, 1) if total_maps else None,
            "wins": a.get("wins", 0),
            "win_rate": _round(_safe_div(a.get("wins", 0), agent_maps) * 100, 1) if agent_maps else None,
            "adr": _round(_safe_div(a["damage"], a["rounds"]), 1),
            "kd": _round(_safe_div(a["kills"], a["deaths"]), 2),
            "kills": a["kills"], "deaths": a["deaths"], "assists": a["assists"],
        })
    agents.sort(key=lambda a: (-a["maps"], a["agent"]))

    career_teams = []
    team_dates: dict[str, list[str]] = defaultdict(list)
    for r in selected:
        if r.get("team_name"):
            team_dates[str(r["team_name"])].append(str(r.get("scheduled_at") or ""))
    for team_name, dates in team_dates.items():
        clean = [d for d in dates if d]
        career_teams.append({
            "team": team_name, "matches": len(set(clean)),
            "first_seen": min(clean)[:10] if clean else "—",
            "last_seen": max(clean)[:10] if clean else "—",
        })
    career_teams.sort(key=lambda t: t["last_seen"], reverse=True)

    events = []
    event_matches: dict[str, set[str]] = defaultdict(set)
    for r in selected:
        if r.get("event_name"):
            event_matches[str(r["event_name"])].add(str(r.get("match_id")))
    for event_name, match_ids in event_matches.items():
        events.append({"event": event_name, "matches": len(match_ids)})
    events.sort(key=lambda e: (-e["matches"], e["event"]))

    dates = sorted(str(r.get("scheduled_at") or "")[:10] for r in selected if r.get("scheduled_at"))
    return {
        "id": agg["player_id"],
        "name": display_name,
        "team": metrics["team"],
        "metrics": metrics,
        "metrics_by_agent": aggs,
        "recent": recent,
        "recent_limit": recent_limit,
        "total_matches": total_matches,
        "record": {
            "wins": wins, "losses": losses,
            "win_rate": _round(_safe_div(wins, wins + losses) * 100, 1) if wins + losses else None,
        },
        "first_seen": dates[0] if dates else None,
        "last_seen": dates[-1] if dates else None,
        "maps": maps,
        "agents": agents,
        "career_teams": career_teams,
        "events": events,
        "events_unique": sorted(agg["events"]),
        "agent_rows": agents,
        "filters": {"period": period or "all", "event": event, "region": region, "team": team, "agent": agent},
    }


def _stats_where(region, map_name, agent, event, team, since_iso):
    where = ["m.status='finished'"]
    params: list[Any] = []
    if region and region not in ("All", "World"):
        where.append("m.region=?"); params.append(region)
    if map_name and map_name != "All":
        where.append("lower(g.map_name)=?"); params.append(map_name.lower())
    if agent and agent != "All":
        where.append("lower(COALESCE(p.agent,''))=?"); params.append(agent.lower())
    if event and event != "All":
        where.append("lower(m.event_name) LIKE ?"); params.append(f"%{event.lower()}%")
    if team and team != "All":
        where.append("lower(p.team_name) LIKE ?"); params.append(f"%{team.lower()}%")
    if since_iso:
        where.append("m.scheduled_at >= ?"); params.append(since_iso)
    return " AND ".join(where), params


def stats_explorer(
    db: Any,
    *,
    metric: str = "kd",
    region: str = "All",
    map_name: str = "All",
    agent: str = "All",
    days: int | None = None,
    event: str = "All",
    team: str = "All",
    min_maps: int = 2,
    limit: int = 15,
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or utc_now()
    since_iso = (now - timedelta(days=days)).astimezone(timezone.utc).isoformat() if days else None
    metric = metric if metric in METRICS else "kd"
    where_sql, where_params = _stats_where(region, map_name, agent, event, team, since_iso)
    base_from = (
        "FROM player_stats p JOIN games g ON g.match_id=p.match_id AND g.game_number=p.game_number "
        "JOIN matches m ON m.id=p.match_id WHERE " + where_sql
    )
    match_count = int((db._fetchone("SELECT COUNT(DISTINCT m.id) AS n " + base_from, where_params) or {}).get("n") or 0)
    filters = {"region": region, "map": map_name, "agent": agent, "days": days, "event": event, "team": team}

    if metric == "agent_usage":
        sql = (
            "SELECT COALESCE(p.agent,'Unknown') AS agent, "
            "COUNT(DISTINCT p.match_id || ':' || p.game_number) AS maps, "
            "COUNT(DISTINCT p.match_id) AS matches, SUM(p.rounds_played) AS rounds, "
            "SUM(p.kills) AS kills, SUM(p.deaths) AS deaths, SUM(p.assists) AS assists, "
            "SUM(p.damage_dealt) AS damage, SUM(p.headshots) AS headshots, "
            "SUM(CASE WHEN p.first_kill = 1 THEN 1 ELSE 0 END) AS first_kills " + base_from + " GROUP BY COALESCE(p.agent,'Unknown')"
        )
        rows = db._fetchall(sql, where_params)
        result_rows = []
        for r in rows:
            maps = int(r["maps"] or 0)
            if maps < max(1, min_maps):
                continue
            rounds = int(r["rounds"] or 0)
            result_rows.append({
                "name": r["agent"], "team": "All teams", "agents": r["agent"],
                "value": maps, "maps": maps, "rounds": rounds,
                "kills": int(r["kills"] or 0), "deaths": int(r["deaths"] or 0),
                "assists": int(r["assists"] or 0),
                "adr": _round(_safe_div(int(r["damage"] or 0), rounds), 1),
                "kd": _round(_safe_div(int(r["kills"] or 0), int(r["deaths"] or 0)), 2),
            })
        result_rows.sort(key=lambda r: (-r["value"], r["name"].lower()))
        return {
            "metric": metric, "metric_label": METRICS[metric]["label"], "formula": METRICS[metric]["formula"],
            "rows": result_rows[:limit], "total_players": len(result_rows),
            "matches": match_count, "filters": filters, "min_maps": min_maps,
        }

    rows = db.aggregate_players_sql(
        region=region, map_name=map_name, agent=agent,
        event_like=event, team_like=team, since_iso=since_iso,
    )
    result_rows = []
    for r in rows:
        maps = int(r["maps"] or 0)
        if maps < max(1, min_maps):
            continue
        rounds = int(r["rounds"] or 0)
        kills, deaths = int(r["kills"] or 0), int(r["deaths"] or 0)
        assists, damage = int(r["assists"] or 0), int(r["damage"] or 0)
        headshots, first_kills = int(r["headshots"] or 0), int(r["first_kills"] or 0)
        metrics = {
            "maps": maps, "matches": int(r["matches"] or 0), "rounds": rounds,
            "kills": kills, "deaths": deaths, "assists": assists, "damage": damage,
            "headshots": headshots, "first_kills": first_kills,
            "kd": _round(_safe_div(kills, deaths), 2),
            "adr": _round(_safe_div(damage, rounds), 1),
            "kpr": _round(_safe_div(kills, rounds), 2),
            "apr": _round(_safe_div(assists, rounds), 2),
            "fk_per_map": _round(_safe_div(first_kills, maps), 2),
            "hs_per_map": _round(_safe_div(headshots, maps), 1),
        }
        value = _metric_value(metrics, metric)
        if value is None:
            continue
        agent_row = db._fetchone(
            "SELECT COALESCE(p.agent,'Unknown') AS agent " + base_from + " AND p.player_id=? "
            "GROUP BY COALESCE(p.agent,'Unknown') ORDER BY COUNT(*) DESC LIMIT 1",
            [*where_params, str(r["player_id"])],
        )
        result_rows.append({
            "name": str(r["player_name"] or "Unknown"),
            "team": str(r.get("team") or "Unknown"),
            "agents": str((agent_row or {}).get("agent") or "—"),
            "value": value, "maps": maps, "rounds": rounds,
            "kills": kills, "deaths": deaths, "assists": assists,
            "adr": metrics["adr"], "kd": metrics["kd"],
        })
    result_rows.sort(key=lambda r: (-r["value"], r["name"].lower()))
    return {
        "metric": metric, "metric_label": METRICS[metric]["label"], "formula": METRICS[metric]["formula"],
        "rows": result_rows[:limit], "total_players": len(result_rows),
        "matches": match_count, "filters": filters, "min_maps": min_maps,
    }


def filter_options(db: Any) -> dict[str, list[str]]:
    agents = [r["agent"] for r in db._fetchall("SELECT DISTINCT agent FROM player_stats WHERE agent IS NOT NULL AND agent != '' ORDER BY agent") if r.get("agent")]
    maps = [r["map_name"] for r in db._fetchall("SELECT DISTINCT map_name FROM games WHERE map_name != '' ORDER BY map_name") if r.get("map_name")]
    regions = [r["region"] for r in db._fetchall("SELECT DISTINCT region FROM matches WHERE status='finished' AND region NOT IN ('', 'Unknown') ORDER BY region") if r.get("region")]
    return {"agents": agents, "maps": maps, "regions": regions}


# ---------------------------------------------------------------------------
# events
# ---------------------------------------------------------------------------
def event_overview(db: Any, query: str) -> dict[str, Any] | None:
    query = (query or "").strip()
    if not query:
        return None
    wanted = query.lower()
    matched = db.event_matches(query)
    canonical = ""
    if matched:
        votes = Counter(str(r.get("event_name") or "") for r in matched)
        canonical = votes.most_common(1)[0][0]
        rows = [
            r for r in matched
            if str(r.get("event_name") or "").lower() == canonical.lower()
            or wanted in str(r.get("tournament_name") or "").lower()
        ]
    else:
        rows = []
    rows.sort(key=lambda r: str(r.get("scheduled_at") or ""))

    teams: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row.get("status") != "finished":
            continue
        winner = _winner_side(row)
        for side, id_key, name_key, short_key, score_key, opp_key in (
            (1, "team1_id", "team1_name", "team1_short", "series1", "series2"),
            (2, "team2_id", "team2_name", "team2_short", "series2", "series1"),
        ):
            name = str(row.get(name_key) or "TBD")
            if _is_placeholder(name):
                continue
            key = str(row.get(id_key) or name.lower())
            entry = teams.setdefault(key, {
                "id": str(row.get(id_key) or ""), "name": name, "short": str(row.get(short_key) or ""),
                "played": 0, "wins": 0, "losses": 0, "map_wins": 0, "map_losses": 0,
            })
            entry["played"] += 1
            if winner == side:
                entry["wins"] += 1
            elif winner is not None:
                entry["losses"] += 1
            entry["map_wins"] += int(row.get(score_key) or 0)
            entry["map_losses"] += int(row.get(opp_key) or 0)
    standings = sorted(
        teams.values(),
        key=lambda t: (-t["wins"], t["losses"], -(t["map_wins"] - t["map_losses"]), t["name"].lower()),
    )
    for idx, entry in enumerate(standings, start=1):
        entry["position"] = idx
        entry["map_diff"] = entry["map_wins"] - entry["map_losses"]

    match_ids = sorted({str(r["id"]) for r in rows})
    stats_rows = db.stats_rows_for_matches(match_ids)
    player_aggs = _aggregate_player_rows(stats_rows, "player")
    top_players = []
    for agg in player_aggs.values():
        metrics = player_metrics(agg)
        top_players.append({"name": agg["name"], "team": metrics["team"], **metrics})
    top_players.sort(key=lambda p: (-(p.get("adr") or 0), -(p.get("kd") or 0), p["name"].lower()))

    regions = Counter(str(r.get("region") or "Unknown") for r in rows)
    now = utc_now()
    live = [r for r in rows if r.get("status") == "live"]
    upcoming = [r for r in rows if r.get("status") == "upcoming"]
    finished = sorted([r for r in rows if r.get("status") == "finished"], key=lambda r: str(r.get("scheduled_at") or ""), reverse=True)
    dates = [str(r.get("scheduled_at") or "")[:10] for r in rows if r.get("scheduled_at")]
    status = "Live now" if live else ("Upcoming" if upcoming else ("Completed" if finished else "Scheduled"))
    if status == "Upcoming" and rows and all(parse_dt(r.get("scheduled_at")) and parse_dt(r.get("scheduled_at")) < now for r in rows):
        status = "Completed"

    return {
        "name": canonical or query,
        "query": query,
        "rows": rows,
        "upcoming": upcoming,
        "live": live,
        "finished": finished,
        "standings": standings,
        "teams": sorted(teams.values(), key=lambda t: t["name"].lower()),
        "top_players": top_players[:12],
        "regions": dict(regions),
        "start": min(dates) if dates else None,
        "end": max(dates) if dates else None,
        "status": status,
        "stored": bool(rows),
    }


# ---------------------------------------------------------------------------
# comparisons
# ---------------------------------------------------------------------------
def compare_teams(db: Any, team_a: str, team_b: str) -> dict[str, Any]:
    a = team_profile(db, team_a)
    b = team_profile(db, team_b)
    head_to_head = []
    if a and b:
        names_a = {a["name"].lower(), (a.get("short") or "").lower()} - {""}
        names_b = {b["name"].lower(), (b.get("short") or "").lower()} - {""}
        id_a, id_b = str(a.get("id") or ""), str(b.get("id") or "")
        for row in db.team_matches(id_a, a["name"]):
            if row.get("status") != "finished":
                continue
            t1, t2 = _team_names(row)
            t1l, t2l = t1.lower(), t2.lower()
            t1_id, t2_id = str(row.get("team1_id") or ""), str(row.get("team2_id") or "")
            a_here = (id_a and id_a in (t1_id, t2_id)) or t1l in names_a or t2l in names_a
            b_here = (id_b and id_b in (t1_id, t2_id)) or t1l in names_b or t2l in names_b
            if a_here and b_here:
                head_to_head.append(row)
        head_to_head.sort(key=lambda r: str(r.get("scheduled_at") or ""), reverse=True)
    return {"a": a, "b": b, "head_to_head": head_to_head[:10]}


def _player_agg_for(db: Any, query: str, player_id: str | None = None) -> dict[str, Any] | None:
    wanted = (query or "").strip().lower()
    selected: list[dict[str, Any]] = []
    if player_id:
        selected = db.player_stat_rows(player_id=str(player_id))
    if not selected and wanted:
        selected = db.player_stat_rows(name=wanted)
        if not selected:
            pid = _find_player_id(db, wanted)
            if pid:
                selected = db.player_stat_rows(player_id=pid)
    if not selected:
        return None
    aggs = _aggregate_player_rows(selected, "player")
    agg = next(iter(aggs.values()))
    return {
        "name": str(selected[0].get("player_name") or query),
        "metrics": player_metrics(agg),
        "agg": agg,
        "match_ids": {str(r.get("match_id")) for r in selected},
    }


def compare_players(db: Any, player_a: str, player_b: str) -> dict[str, Any]:
    a = _player_agg_for(db, player_a)
    b = _player_agg_for(db, player_b)
    shared_matches: list[str] = []
    if a and b:
        shared = sorted(a["match_ids"] & b["match_ids"])
        shared_matches = shared[:10]
    return {"a": a, "b": b, "shared_matches": shared_matches}


# ---------------------------------------------------------------------------
# local search
# ---------------------------------------------------------------------------
def search_local(db: Any, query: str, limit: int = 6) -> dict[str, Any]:
    q = (query or "").strip().lower()
    if not q:
        return {"teams": [], "players": [], "events": [], "matches": [], "maps": [], "regions": []}
    teams = [name for name in db.distinct_team_names() if q in name.lower()][:limit]
    players = [name for name in db.distinct_player_names() if q in name.lower()][:limit]
    events = [name for name in db.distinct_event_names() if q in name.lower()][:limit]
    matches = [
        {
            "id": row.get("id"), "team1_name": row.get("team1_name"),
            "team2_name": row.get("team2_name"), "scheduled_at": row.get("scheduled_at"),
            "status": row.get("status"), "event_name": row.get("event_name"),
        }
        for row in db.search_matches(q, limit)
    ]
    maps = [m["name"] for m in db._fetchall("SELECT DISTINCT map_name name FROM games WHERE lower(map_name) LIKE ? ORDER BY map_name LIMIT ?", (f"%{q}%", limit))]
    regions = [r for r in REGIONS if q in r.lower()][:limit]
    return {"teams": teams, "players": players, "events": events, "matches": matches, "maps": maps, "regions": regions}
