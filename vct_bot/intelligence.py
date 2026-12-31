"""Phase 6 analytics: team form, agent meta, map intelligence, H2H, player
form/consistency, digest. All metrics are computed from stored GRID rows.
Proprietary ArrowWee's metrics are labelled and documented in statistics/.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import timedelta
from typing import Any

from .models import iso, parse_dt, utc_now

REGIONS = ("Americas", "EMEA", "Pacific", "China", "International")


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _resolve_team(db: Any, query: str) -> tuple[str, str]:
    q = (query or "").strip().lower()
    if not q:
        return "", ""
    row = db._fetchone("SELECT id, name FROM teams WHERE lower(name)=? OR lower(short_name)=? ORDER BY name LIMIT 1", (q, q))
    if row:
        return str(row["id"]), str(row["name"])
    row = db._fetchone(
        "SELECT team1_id id, team1_name name FROM matches WHERE lower(team1_name) LIKE ? "
        "UNION ALL SELECT team2_id, team2_name FROM matches WHERE lower(team2_name) LIKE ? LIMIT 1",
        (f"%{q}%", f"%{q}%"),
    )
    if row:
        return str(row["id"] or ""), str(row["name"] or "")
    row = db._fetchone("SELECT id, name FROM teams WHERE lower(name) LIKE ? ORDER BY length(name), name LIMIT 1", (f"%{q}%",))
    return (str(row["id"]), str(row["name"])) if row else ("", "")


def _resolve_player(db: Any, query: str) -> tuple[str, str]:
    q = (query or "").strip().lower()
    if not q:
        return "", ""
    row = db._fetchone(
        "SELECT player_id, name FROM player_stats WHERE lower(name)=? GROUP BY player_id ORDER BY COUNT(*) DESC LIMIT 1", (q,)
    )
    if not row:
        row = db._fetchone(
            "SELECT player_id, name FROM player_stats WHERE lower(name) LIKE ? GROUP BY player_id ORDER BY COUNT(*) DESC LIMIT 1",
            (f"%{q}%",),
        )
    return (str(row["player_id"]), str(row["name"])) if row else ("", "")


# --------------------------------------------------------------------------- team form
def team_form(db: Any, team_id: str, name: str, *, days: int | None = None) -> dict[str, Any]:
    params: list[Any] = [str(team_id), str(team_id), name.lower()]
    sql = (
        "SELECT id, scheduled_at, team1_id, team2_id, team1_name, team2_name, series1, series2, winner_team_id, "
        "event_name, status FROM matches WHERE status='finished' AND "
        "((?<>'' AND (team1_id=? OR team2_id=?)) OR lower(team1_name)=? OR lower(team2_name)=?)"
    )
    params = [str(team_id), str(team_id), str(team_id), name.lower(), name.lower()]
    if days:
        sql += " AND scheduled_at>=?"
        params.append(iso(utc_now() - timedelta(days=int(days))))
    sql += " ORDER BY scheduled_at ASC"
    rows = db._fetchall(sql, params)
    months: dict[str, dict[str, Any]] = {}
    results: list[dict[str, Any]] = []
    for row in rows:
        is_team1 = (team_id and str(row["team1_id"]) == str(team_id)) or str(row["team1_name"]).lower() == name.lower()
        side = 1 if is_team1 else 2
        opp = row["team2_name"] if side == 1 else row["team1_name"]
        winner = str(row.get("winner_team_id") or "")
        won = None
        if winner:
            won = winner == (str(row["team1_id"]) if side == 1 else str(row["team2_id"]))
        elif int(row.get("series1") or 0) != int(row.get("series2") or 0):
            s_team = int(row["series1"] if side == 1 else row["series2"])
            s_opp = int(row["series2"] if side == 1 else row["series1"])
            won = s_team > s_opp
        if won is None:
            continue
        month = str(row.get("scheduled_at") or "")[:7]
        bucket = months.setdefault(month, {"month": month, "wins": 0, "losses": 0})
        bucket["wins" if won else "losses"] += 1
        results.append({
            "match_id": row["id"], "scheduled_at": row.get("scheduled_at"), "won": won,
            "opponent": opp, "event_name": row.get("event_name"),
            "score": f"{row['series1']}-{row['series2']}" if side == 1 else f"{row['series2']}-{row['series1']}",
        })
    recent = results[-10:][::-1]
    last5 = "".join("W" if r["won"] else "L" for r in results[-5:]) or "—"
    streak = 0
    streak_kind = None
    for r in reversed(results):
        kind = "W" if r["won"] else "L"
        if streak_kind is None:
            streak_kind = kind
        if kind != streak_kind:
            break
        streak += 1
    monthly = [months[k] for k in sorted(months)][-12:]
    return {
        "team_id": team_id, "name": name, "months": monthly, "recent": recent,
        "recent20": results[-20:], "last5": last5, "streak": f"{streak}{streak_kind}" if streak_kind else "—",
        "total": len(results),
    }


# --------------------------------------------------------------------------- H2H
def head_to_head(db: Any, query_a: str, query_b: str) -> dict[str, Any] | None:
    id_a, name_a = _resolve_team(db, query_a)
    id_b, name_b = _resolve_team(db, query_b)
    if not name_a or not name_b:
        return None
    rows = db._fetchall(
        "SELECT * FROM matches WHERE status='finished' AND ("
        "((?<>'' AND (team1_id=? OR team2_id=?)) OR lower(team1_name)=? OR lower(team2_name)=?) AND "
        "((?<>'' AND (team1_id=? OR team2_id=?)) OR lower(team1_name)=? OR lower(team2_name)=?)) "
        "ORDER BY scheduled_at DESC",
        (id_a, id_a, id_a, name_a.lower(), name_a.lower(), id_b, id_b, id_b, name_b.lower(), name_b.lower()),
    )
    if not rows:
        return None
    series = {name_a: 0, name_b: 0}
    map_wins = {name_a: 0, name_b: 0}
    map_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"games": 0, name_a: 0, name_b: 0})
    meetings = []
    for row in rows:
        a_is_1 = (id_a and str(row["team1_id"]) == id_a) or str(row["team1_name"]).lower() == name_a.lower()
        a_id = str(row["team1_id"] if a_is_1 else row["team2_id"])
        winner = str(row.get("winner_team_id") or "")
        if winner == a_id or (not winner and (int(row["series1"]) if a_is_1 else int(row["series2"])) > (int(row["series2"]) if a_is_1 else int(row["series1"]))):
            series[name_a] += 1
            winner_name = name_a
        elif winner:
            series[name_b] += 1
            winner_name = name_b
        else:
            winner_name = "Unknown"
        for g in db.get_games(row["id"]):
            s1, s2 = int(g.get("team1_score") or 0), int(g.get("team2_score") or 0)
            a_score, b_score = (s1, s2) if a_is_1 else (s2, s1)
            entry = map_stats[str(g.get("map_name") or "Unknown")]
            entry["games"] += 1
            if a_score > b_score:
                entry[name_a] += 1
                map_wins[name_a] += 1
            elif b_score > a_score:
                entry[name_b] += 1
                map_wins[name_b] += 1
        meetings.append({
            "match_id": row["id"], "scheduled_at": row.get("scheduled_at"),
            "event_name": row.get("event_name"), "winner_name": winner_name,
            "team1_name": row.get("team1_name"), "team2_name": row.get("team2_name"),
            "series1": row.get("series1"), "series2": row.get("series2"),
        })
    match_ids = [str(r["id"]) for r in rows]
    player_rows = []
    if match_ids:
        marks = ",".join("?" for _ in match_ids)
        player_rows = db._fetchall(
            f"SELECT p.name, COUNT(DISTINCT p.match_id) matches, SUM(p.kills) kills, SUM(p.deaths) deaths, "
            f"SUM(p.assists) assists, SUM(p.damage_dealt) damage, SUM(p.rounds_played) rounds "
            f"FROM player_stats p JOIN matches m ON m.id=p.match_id WHERE p.match_id IN ({marks}) "
            f"AND m.status='finished' GROUP BY p.player_id, p.name ORDER BY matches DESC, kills DESC LIMIT 8",
            tuple(match_ids),
        )
    top_players = []
    for p in player_rows:
        adr = round(p["damage"] / p["rounds"], 1) if p["rounds"] and p["damage"] else None
        kd = round(p["kills"] / p["deaths"], 2) if p["deaths"] else None
        top_players.append({"name": p["name"], "matches": p["matches"], "kills": p["kills"], "deaths": p["deaths"],
                            "assists": p["assists"], "adr": adr, "kd": kd})
    return {
        "team_a": {"id": id_a, "name": name_a}, "team_b": {"id": id_b, "name": name_b},
        "series": series, "map_wins": map_wins, "meetings_total": len(rows),
        "meetings": meetings[:20], "map_stats": dict(map_stats), "top_players": top_players,
        "first": str(rows[-1].get("scheduled_at") or "")[:10], "last": str(rows[0].get("scheduled_at") or "")[:10],
    }


# --------------------------------------------------------------------------- player form / consistency
def player_form(db: Any, player_id: str) -> dict[str, Any]:
    """ArrowWee's Player Form (last 10 matches) and Consistency Index (last 50 maps).

    Form = 100 * (0.35*min(KD/2,1) + 0.35*min(ADR/200,1) + 0.30*win_rate) when
    ADR exists, else 100 * (0.55*min(KD/2,1) + 0.45*win_rate). Needs >= 5
    finished matches. Consistency = 100 * (1 - min(1, std/mean)) of per-map
    impact (kills + 0.5*assists - deaths) over the last 50 maps, needs >= 10 maps.
    """
    rows = db._fetchall(
        "SELECT p.match_id, p.game_number, p.kills, p.deaths, p.assists, p.damage_dealt, p.rounds_played, "
        "m.scheduled_at, m.team1_id, m.team2_id, m.winner_team_id, p.team_id "
        "FROM player_stats p JOIN matches m ON m.id=p.match_id WHERE p.player_id=? AND m.status='finished' "
        "ORDER BY m.scheduled_at ASC, p.game_number ASC",
        (str(player_id),),
    )
    if not rows:
        return {"matches": 0, "form": None, "consistency": None, "reason": "No stored finished matches."}
    by_match: dict[str, dict[str, Any]] = {}
    impacts: list[float] = []
    for r in rows:
        entry = by_match.setdefault(str(r["match_id"]), {"kills": 0, "deaths": 0, "assists": 0, "damage": 0, "rounds": 0, "won": None})
        entry["kills"] += int(r.get("kills") or 0)
        entry["deaths"] += int(r.get("deaths") or 0)
        entry["assists"] += int(r.get("assists") or 0)
        entry["damage"] += int(r.get("damage_dealt") or 0)
        entry["rounds"] += int(r.get("rounds_played") or 0)
        if entry["won"] is None and r.get("winner_team_id"):
            entry["won"] = str(r["winner_team_id"]) == str(r.get("team_id") or "")
        impacts.append(int(r.get("kills") or 0) + 0.5 * int(r.get("assists") or 0) - int(r.get("deaths") or 0))
    ordered = list(by_match.values())
    recent = ordered[-10:]
    last5 = "".join("W" if e["won"] else ("L" if e["won"] is False else "?") for e in ordered[-5:]) or "—"
    form = None
    form_detail: dict[str, Any] = {}
    if len(recent) >= 5:
        k = sum(e["kills"] for e in recent)
        d = sum(e["deaths"] for e in recent)
        dm = sum(e["damage"] for e in recent)
        rd = sum(e["rounds"] for e in recent)
        kd = k / d if d else None
        adr = dm / rd if rd and dm else None
        decided = [e["won"] for e in recent if e["won"] is not None]
        wr = sum(1 for w in decided if w) / len(decided) if decided else 0.0
        if kd is None:
            form = None
        elif adr is not None:
            form = 100 * (0.35 * min(kd / 2.0, 1.0) + 0.35 * min(adr / 200.0, 1.0) + 0.30 * wr)
        else:
            form = 100 * (0.55 * min(kd / 2.0, 1.0) + 0.45 * wr)
        form_detail = {"matches": len(recent), "kd": round(kd, 2) if kd is not None else None,
                       "adr": round(adr, 1) if adr is not None else None, "win_rate": round(wr * 100, 1)}
    consistency = None
    used = impacts[-50:]
    if len(used) >= 10:
        mean = sum(used) / len(used)
        if mean > 0:
            var = sum((x - mean) ** 2 for x in used) / len(used)
            std = math.sqrt(var)
            consistency = _clamp(100 * (1 - min(1.0, std / mean)))
    return {
        "matches": len(by_match), "maps": len(rows), "form": round(form, 1) if form is not None else None,
        "form_detail": form_detail, "consistency": round(consistency, 1) if consistency is not None else None,
        "last5": last5,
        "note": "ARROWWEE'S PLAYER FORM and Consistency Index are proprietary, not official Riot/GRID/VLR metrics.",
    }


# --------------------------------------------------------------------------- agent meta
def _match_filter(region: str | None, event: str | None, days: int | None, alias: str = "m") -> tuple[str, list[Any]]:
    where = [f"{alias}.status='finished'"]
    params: list[Any] = []
    if region and region not in ("All", "World"):
        where.append(f"{alias}.region=?")
        params.append(region)
    if event and event != "All":
        where.append(f"lower({alias}.event_name) LIKE ?")
        params.append(f"%{event.lower()}%")
    if days:
        where.append(f"{alias}.scheduled_at>=?")
        params.append(iso(utc_now() - timedelta(days=int(days))))
    return " AND ".join(where), params


def agent_meta(db: Any, *, region: str | None = None, map_name: str | None = None, event: str | None = None,
               days: int | None = None, min_maps: int = 10, limit: int = 15) -> dict[str, Any]:
    where, params = _match_filter(region, event, days)
    if map_name and map_name != "All":
        where += " AND lower(g.map_name)=?"
        params.append(map_name.lower())
    base = (
        "FROM player_stats p JOIN games g ON g.match_id=p.match_id AND g.game_number=p.game_number "
        "JOIN matches m ON m.id=p.match_id WHERE " + where + " AND p.agent IS NOT NULL AND p.agent<>''"
    )
    total_picks = int((db._fetchone("SELECT COUNT(*) n " + base, params) or {}).get("n") or 0)
    distinct_maps = int((db._fetchone("SELECT COUNT(DISTINCT p.match_id || ':' || p.game_number) n " + base, params) or {}).get("n") or 0)
    rows = db._fetchall(
        "SELECT p.agent AS agent, COUNT(*) picks, COUNT(DISTINCT p.match_id || ':' || p.game_number) maps, "
        "SUM(CASE WHEN g.winner_team_id<>'' AND p.team_id=g.winner_team_id THEN 1 ELSE 0 END) wins, "
        "SUM(p.kills) kills, SUM(p.deaths) deaths, SUM(p.assists) assists, SUM(p.damage_dealt) damage, SUM(p.rounds_played) rounds "
        + base + " GROUP BY p.agent ORDER BY picks DESC LIMIT ?", params + [max(1, int(limit))],
    )
    agents = []
    for r in rows:
        maps = int(r["maps"] or 0)
        if maps < max(1, int(min_maps)):
            continue
        played = int(r["picks"] or 0)
        agents.append({
            "agent": r["agent"], "picks": played, "maps": maps,
            "pick_rate": round(maps / distinct_maps * 100, 1) if distinct_maps else None,
            "win_rate": round(int(r["wins"] or 0) / played * 100, 1) if played else None,
            "kd": round(r["kills"] / r["deaths"], 2) if r["deaths"] else None,
            "adr": round(r["damage"] / r["rounds"], 1) if r["rounds"] and r["damage"] else None,
            "kills": int(r["kills"] or 0), "deaths": int(r["deaths"] or 0), "assists": int(r["assists"] or 0),
        })
    comp_where = where + " AND p.agent IS NOT NULL AND p.agent<>''"
    comp_params = list(params)
    if map_name and map_name != "All":
        comp_where += " AND lower(g.map_name)=?"
        comp_params.append(map_name.lower())
    comp_rows = db._fetchall(
        "SELECT g.map_name AS map_name, p.match_id, p.game_number, p.team_id, GROUP_CONCAT(DISTINCT p.agent) AS agents "
        "FROM player_stats p JOIN games g ON g.match_id=p.match_id AND g.game_number=p.game_number "
        "JOIN matches m ON m.id=p.match_id WHERE " + comp_where +
        " GROUP BY p.match_id, p.game_number, p.team_id, g.map_name", comp_params,
    )
    comp_counter: Counter[tuple[str, str]] = Counter()
    valid_games = 0
    for r in comp_rows:
        parts = sorted(a.strip() for a in str(r["agents"] or "").split(",") if a.strip())
        if len(parts) != 5:
            continue
        valid_games += 1
        comp_counter[(str(r["map_name"] or "Unknown"), " · ".join(parts))] += 1
    compositions = [
        {"map": k[0], "agents": k[1], "count": n, "share": round(n / max(1, valid_games) * 100, 1)}
        for k, n in comp_counter.most_common(8)
    ]
    return {
        "filters": {"region": region or "All", "map": map_name or "All", "event": event or "All", "days": days},
        "total_picks": total_picks, "distinct_maps": distinct_maps, "agents": agents,
        "compositions": compositions, "min_maps": min_maps,
        "source": "Stored GRID Series State player rows; pick rate = maps where the agent was picked / all maps; win rate = share of player-picks whose team won the map.",
    }


# --------------------------------------------------------------------------- map intelligence
def map_intelligence(db: Any, *, map_name: str | None = None, region: str | None = None, event: str | None = None,
                     days: int | None = None, team: str | None = None, min_games: int = 5) -> dict[str, Any]:
    where, params = _match_filter(region, event, days)
    team_id, team_name = ("", "")
    if team:
        team_id, team_name = _resolve_team(db, team)
        where += " AND (lower(m.team1_name)=? OR lower(m.team2_name)=? OR m.team1_id=? OR m.team2_id=?)"
        params += [team_name.lower(), team_name.lower(), team_id, team_id]
    if map_name and map_name != "All":
        where += " AND lower(g.map_name)=?"
        params.append(map_name.lower())
    summary_rows = db._fetchall(
        "SELECT lower(g.map_name) AS map_name, COUNT(*) games, COUNT(DISTINCT g.match_id) series, "
        "AVG(g.team1_score + g.team2_score) avg_total, COUNT(DISTINCT m.region) regions "
        "FROM games g JOIN matches m ON m.id=g.match_id WHERE " + where +
        " GROUP BY lower(g.map_name) ORDER BY games DESC", params,
    )
    maps = [{
        "map": str(r["map_name"]).title().replace("Kay/o", "KAY/O"), "games": int(r["games"] or 0), "series": int(r["series"] or 0),
        "avg_total": round(float(r["avg_total"] or 0), 1),
    } for r in summary_rows]
    result: dict[str, Any] = {
        "filters": {"map": map_name or "All", "region": region or "All", "event": event or "All", "days": days, "team": team or "All"},
        "maps": maps, "detail": None,
    }
    if not map_name or map_name == "All" or not maps:
        return result
    game_rows = db._fetchall(
        "SELECT m.team1_id, m.team1_name, m.team2_id, m.team2_name, g.team1_score, g.team2_score, g.winner_team_id "
        "FROM games g JOIN matches m ON m.id=g.match_id WHERE " + where, params
    )
    team_acc: dict[str, dict[str, Any]] = {}
    for gr in game_rows:
        winner = str(gr.get("winner_team_id") or "")
        for tid, tname, my_score, opp_score in (
            (gr.get("team1_id"), gr.get("team1_name"), int(gr.get("team1_score") or 0), int(gr.get("team2_score") or 0)),
            (gr.get("team2_id"), gr.get("team2_name"), int(gr.get("team2_score") or 0), int(gr.get("team1_score") or 0)),
        ):
            key = str(tid or tname or "")
            if not key:
                continue
            entry = team_acc.setdefault(key, {"team_name": tname or key, "games": 0, "wins": 0})
            entry["games"] += 1
            if (winner and winner == str(tid)) or (not winner and my_score > opp_score):
                entry["wins"] += 1
    matched_teams = [e for e in team_acc.values() if e["games"] >= int(min_games)]
    team_rows = sorted(matched_teams, key=lambda e: (-(e["wins"] / e["games"]), -e["games"]))[:8]
    agent_rows = db._fetchall(
        "SELECT p.agent AS agent, COUNT(*) picks, COUNT(DISTINCT p.match_id || ':' || p.game_number) maps, "
        "SUM(CASE WHEN p.team_id=g.winner_team_id THEN 1 ELSE 0 END) wins, SUM(p.kills) kills, SUM(p.deaths) deaths "
        "FROM player_stats p JOIN games g ON g.match_id=p.match_id AND g.game_number=p.game_number "
        "JOIN matches m ON m.id=p.match_id WHERE " + where + " AND p.agent IS NOT NULL AND p.agent<>'' "
        "GROUP BY p.agent ORDER BY picks DESC LIMIT 10", params,
    )
    total_picks = sum(int(r["picks"] or 0) for r in agent_rows)
    detail_maps = int((db._fetchone(
        "SELECT COUNT(DISTINCT g.match_id || ':' || g.game_number) n FROM games g JOIN matches m ON m.id=g.match_id WHERE " + where, params
    ) or {}).get("n") or 0)
    players = db._fetchall(
        "SELECT p.name, p.player_id, COUNT(*) maps, SUM(p.kills) kills, SUM(p.deaths) deaths, SUM(p.assists) assists, "
        "SUM(p.damage_dealt) damage, SUM(p.rounds_played) rounds FROM player_stats p "
        "JOIN games g ON g.match_id=p.match_id AND g.game_number=p.game_number JOIN matches m ON m.id=p.match_id "
        "WHERE " + where + " GROUP BY p.player_id, p.name HAVING maps>=? ORDER BY "
        "(CASE WHEN SUM(p.rounds_played)>0 THEN SUM(p.damage_dealt)*1.0/SUM(p.rounds_played) ELSE 0 END) DESC, kills DESC LIMIT 10",
        params + [max(3, int(min_games))],
    )
    region_rows = db._fetchall(
        "SELECT m.region AS region, COUNT(DISTINCT m.id) series, COUNT(*) games FROM games g JOIN matches m ON m.id=g.match_id "
        "WHERE " + where + " GROUP BY m.region ORDER BY games DESC", params,
    )
    result["detail"] = {
        "teams": [{
            "team": r["team_name"], "games": int(r["games"] or 0),
            "win_rate": round(int(r["wins"] or 0) / int(r["games"] or 1) * 100, 1),
        } for r in team_rows][:8],
        "agents": [{
            "agent": r["agent"], "picks": int(r["picks"] or 0), "maps": int(r["maps"] or 0),
            "pick_rate": round(int(r["maps"] or 0) / detail_maps * 100, 1) if detail_maps else None,
            "win_rate": round(int(r["wins"] or 0) / max(1, int(r["picks"] or 0)) * 100, 1),
            "kd": round(r["kills"] / r["deaths"], 2) if r["deaths"] else None,
        } for r in agent_rows],
        "players": [{
            "name": r["name"], "maps": int(r["maps"] or 0), "kills": int(r["kills"] or 0),
            "deaths": int(r["deaths"] or 0), "assists": int(r["assists"] or 0),
            "kd": round(r["kills"] / r["deaths"], 2) if r["deaths"] else None,
            "adr": round(r["damage"] / r["rounds"], 1) if r["rounds"] and r["damage"] else None,
        } for r in players],
        "regions": [dict(r) for r in region_rows],
        "attack_defence": None,
        "limitations": "Attack/defence side splits and round history are not in GRID Open Access Series State.",
    }
    return result


# --------------------------------------------------------------------------- digest
def weekly_digest(db: Any, *, days: int = 7, major_only: bool = True) -> dict[str, Any]:
    now = utc_now()
    since = iso(now - timedelta(days=days))
    until = iso(now + timedelta(days=days))
    live_filter = " AND live_feed=1" if major_only else ""
    results = db._fetchall(
        "SELECT * FROM matches WHERE status='finished' AND scheduled_at>=?" + live_filter + " ORDER BY scheduled_at DESC LIMIT 12", (since,)
    )
    upcoming = db._fetchall(
        "SELECT * FROM matches WHERE status IN ('upcoming','postponed') AND scheduled_at>=? AND scheduled_at<=?" + live_filter + " ORDER BY scheduled_at ASC LIMIT 12",
        (since, until),
    )
    where, params = _match_filter(None, None, days)
    agent_rows = db._fetchall(
        "SELECT p.agent, COUNT(*) picks FROM player_stats p JOIN matches m ON m.id=p.match_id WHERE " + where +
        " AND p.agent IS NOT NULL AND p.agent<>'' GROUP BY p.agent ORDER BY picks DESC LIMIT 5", params,
    )
    player_rows = db._fetchall(
        "SELECT p.name, COUNT(DISTINCT p.match_id) matches, SUM(p.kills) kills, SUM(p.deaths) deaths, SUM(p.damage_dealt) damage, SUM(p.rounds_played) rounds "
        "FROM player_stats p JOIN matches m ON m.id=p.match_id WHERE " + where +
        " GROUP BY p.player_id, p.name HAVING matches>=3 ORDER BY (CASE WHEN SUM(p.rounds_played)>0 THEN SUM(p.damage_dealt)*1.0/SUM(p.rounds_played) ELSE 0 END) DESC, kills DESC LIMIT 5", params,
    )
    return {
        "generated_at": iso(now), "days": days, "major_only": major_only, "results": results, "upcoming": upcoming,
        "top_agents": [{"agent": r["agent"], "picks": int(r["picks"] or 0)} for r in agent_rows],
        "top_players": [{
            "name": r["name"], "matches": int(r["matches"] or 0), "kills": int(r["kills"] or 0), "deaths": int(r["deaths"] or 0),
            "adr": round(r["damage"] / r["rounds"], 1) if r["rounds"] and r["damage"] else None,
        } for r in player_rows],
    }
