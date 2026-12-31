"""Data quality checks and legacy GRID team-identity repair.

Older GRID Series State versions sometimes used different team IDs (and
occasionally different names) than the Central Data match row.  The match row
therefore could say "team 13 = Angry Titans" while every map and player row
of the same series said "team 3517 = Angry Titans, team 13 = ALTERNATE".

The player/game rows are the authoritative Series State identity: game
winners, map scores and player stats already use those IDs.  This module
re-aligns the match row to that identity and provides a read-only quality
check used by backfill reporting and tests.
"""
from __future__ import annotations

import logging
from typing import Any

from .models import iso, utc_now

logger = logging.getLogger(__name__)

REPAIR_SETTING = "team_identity_repair_v1"

_MISMATCH_SQL = """
WITH player_teams AS (
    SELECT match_id, team_id, MAX(team_name) AS team_name
    FROM player_stats
    WHERE team_id <> ''
    GROUP BY match_id, team_id
)
SELECT DISTINCT m.id, m.team1_id, m.team1_name, m.team2_id, m.team2_name,
       m.series1, m.series2, m.winner_team_id, m.scheduled_at, m.region
FROM matches m
JOIN player_teams p ON p.match_id = m.id
WHERE (p.team_id = m.team1_id AND lower(trim(p.team_name)) <> lower(trim(m.team1_name)))
   OR (p.team_id = m.team2_id AND lower(trim(p.team_name)) <> lower(trim(m.team2_name)))
   OR (p.team_id NOT IN (m.team1_id, m.team2_id))
ORDER BY m.scheduled_at ASC, m.id ASC
"""


def _norm(value: Any) -> str:
    return " ".join(str(value or "").split()).lower()


def find_team_identity_mismatches(db: Any) -> list[dict[str, Any]]:
    """Matches whose team IDs/names disagree with their stored player rows."""
    return db._fetchall(_MISMATCH_SQL)


def _player_team_map(db: Any, match_id: str) -> dict[str, str]:
    rows = db._fetchall(
        "SELECT team_id, team_name, COUNT(*) AS n FROM player_stats "
        "WHERE match_id=? AND team_id<>'' GROUP BY team_id, team_name "
        "ORDER BY n DESC, team_name ASC",
        (str(match_id),),
    )
    teams: dict[str, str] = {}
    for row in rows:
        teams.setdefault(str(row["team_id"]), str(row["team_name"] or ""))
    return teams


def _aligned(row: dict[str, Any], player_teams: dict[str, str]) -> dict[int, tuple[str, str]] | None:
    """Return aligned (id, name) pairs for both sides, or None if unclear."""
    if len(player_teams) != 2:
        return None
    old = {
        1: (str(row.get("team1_id") or ""), str(row.get("team1_name") or "")),
        2: (str(row.get("team2_id") or ""), str(row.get("team2_name") or "")),
    }
    assigned: dict[int, str] = {}
    for side in (1, 2):
        candidates = [
            tid for tid, name in player_teams.items()
            if tid not in assigned.values() and _norm(name) == _norm(old[side][1])
        ]
        if len(candidates) == 1:
            assigned[side] = candidates[0]
    if len(assigned) < 2:
        remaining = [tid for tid in sorted(player_teams) if tid not in assigned.values()]
        # Pure ID swap with indistinguishable names (for example two rows
        # called "Ovation eSports"): swap the old IDs into the state map.
        if not assigned and {old[1][0], old[2][0]} == set(player_teams):
            assigned = {1: old[2][0], 2: old[1][0]}
        else:
            for side in (1, 2):
                if side not in assigned and remaining:
                    assigned[side] = remaining.pop(0)
    if len(assigned) != 2 or assigned[1] == assigned[2]:
        return None
    if any(tid not in player_teams for tid in assigned.values()):
        return None
    return {side: (assigned[side], player_teams[assigned[side]]) for side in (1, 2)}


def _ensure_team_row(db: Any, match_id: str, row: dict[str, Any]) -> None:
    scheduled = str(row.get("scheduled_at") or iso(utc_now()))
    region = str(row.get("region") or "Unknown")
    db._execute(
        "INSERT OR IGNORE INTO teams(id,name,short_name,region,logo_url,first_seen,last_seen,updated_at) "
        "SELECT p.team_id, MAX(p.team_name), '', ?, NULL, ?, ?, ? FROM player_stats p "
        "WHERE p.match_id=? AND p.team_id<>'' GROUP BY p.team_id",
        (region, scheduled, scheduled, iso(utc_now()), str(match_id)),
    )


def repair_match(db: Any, match_id: str) -> bool:
    """Align one match row to its Series State player rows.  Returns True if changed."""
    row = db._fetchone("SELECT * FROM matches WHERE id=?", (str(match_id),))
    if not row:
        return False
    player_teams = _player_team_map(db, str(match_id))
    aligned = _aligned(row, player_teams)
    if not aligned:
        return False
    old = {
        1: (str(row.get("team1_id") or ""), str(row.get("team1_name") or "")),
        2: (str(row.get("team2_id") or ""), str(row.get("team2_name") or "")),
    }
    new = aligned
    if new[1] == old[1] and new[2] == old[2]:
        return False
    db._execute(
        "UPDATE matches SET team1_id=?, team1_name=?, team2_id=?, team2_name=? WHERE id=?",
        (new[1][0], new[1][1], new[2][0], new[2][1], str(match_id)),
    )
    logger.info(
        "Aligned legacy match %s teams: (%s, %s) -> (%s, %s)",
        match_id, old[1][0], old[1][1], new[1][0], new[1][1],
    )
    return True


def repair_all(db: Any) -> dict[str, int]:
    """Repair every stored match whose team identity differs from player rows."""
    rows = find_team_identity_mismatches(db)
    repaired = 0
    unresolved = 0
    with db.batch():
        for row in rows:
            if repair_match(db, str(row["id"])):
                repaired += 1
                _ensure_team_row(db, str(row["id"]), row)
    unresolved = len(find_team_identity_mismatches(db))
    return {"scanned": len(rows), "repaired": repaired, "unresolved": unresolved}


def check(db: Any) -> dict[str, Any]:
    """Read-only checks that keep team, map and agent statistics consistent.

    Hard checks (``ok`` requires all to be 0):
    - team_identity_mismatches: match row IDs/names disagree with player rows
    - player_team_unknown: player rows use a team ID outside the match teams
    - game_winner_unknown: map winner ID is not one of the match teams
    - series_winner_unknown: series winner ID is not one of the match teams
    - series_winner_fewer_points: series winner has fewer map wins
    - map_agent_rows_with_winner_mismatch: player rows in a map with a known
      winner whose team IDs cannot be resolved against the match teams

    Informational counters expose known GRID source gaps that are not caused
    by identity mismatches (unfinished maps, forfeit scores, series without
    player rows).
    """

    def scalar(sql: str) -> int:
        return int((db._fetchone(sql) or {"n": 0}).get("n") or 0)

    team_identity_mismatches = len(find_team_identity_mismatches(db))
    player_team_unknown = scalar(
        "SELECT COUNT(DISTINCT p.match_id) AS n FROM player_stats p "
        "JOIN matches m ON m.id=p.match_id WHERE p.team_id<>'' "
        "AND p.team_id NOT IN (m.team1_id, m.team2_id)"
    )
    game_winner_unknown = scalar(
        "SELECT COUNT(*) AS n FROM games g JOIN matches m ON m.id=g.match_id "
        "WHERE g.winner_team_id IS NOT NULL AND trim(g.winner_team_id)<>'' "
        "AND g.winner_team_id NOT IN (m.team1_id, m.team2_id)"
    )
    series_winner_unknown = scalar(
        "SELECT COUNT(*) AS n FROM matches m WHERE m.winner_team_id IS NOT NULL "
        "AND trim(m.winner_team_id)<>'' AND m.winner_team_id NOT IN (m.team1_id, m.team2_id)"
    )
    series_winner_fewer_points = scalar(
        "SELECT COUNT(*) AS n FROM matches m WHERE m.winner_team_id IN (m.team1_id, m.team2_id) "
        "AND m.series1<>m.series2 AND ((m.winner_team_id=m.team1_id AND m.series1<m.series2) "
        "OR (m.winner_team_id=m.team2_id AND m.series2<m.series1))"
    )
    map_agent_rows_with_winner_mismatch = scalar(
        "SELECT COUNT(*) AS n FROM player_stats p "
        "JOIN games g ON g.match_id=p.match_id AND g.game_number=p.game_number "
        "JOIN matches m ON m.id=p.match_id "
        "WHERE g.winner_team_id IS NOT NULL AND trim(g.winner_team_id)<>'' "
        "AND (g.winner_team_id NOT IN (m.team1_id, m.team2_id) "
        "OR (p.team_id<>'' AND p.team_id NOT IN (m.team1_id, m.team2_id)))"
    )
    hard_ok = all(v == 0 for v in (
        team_identity_mismatches, player_team_unknown, game_winner_unknown,
        series_winner_unknown, series_winner_fewer_points, map_agent_rows_with_winner_mismatch,
    ))
    informational = {
        "game_winner_fewer_points": scalar(
            "SELECT COUNT(*) AS n FROM games g JOIN matches m ON m.id=g.match_id "
            "WHERE g.winner_team_id IN (m.team1_id, m.team2_id) AND g.team1_score<>g.team2_score "
            "AND ((g.winner_team_id=m.team1_id AND g.team1_score<g.team2_score) "
            "OR (g.winner_team_id=m.team2_id AND g.team2_score<g.team1_score))"
        ),
        "game_winner_tied_score": scalar(
            "SELECT COUNT(*) AS n FROM games g JOIN matches m ON m.id=g.match_id "
            "WHERE g.winner_team_id IN (m.team1_id, m.team2_id) AND g.team1_score=g.team2_score"
        ),
        "unfinished_game_player_rows": scalar(
            "SELECT COUNT(*) AS n FROM player_stats p "
            "JOIN games g ON g.match_id=p.match_id AND g.game_number=p.game_number "
            "WHERE g.winner_team_id IS NULL OR trim(g.winner_team_id)=''"
        ),
        "matches_without_player_rows": scalar(
            "SELECT COUNT(DISTINCT m.id) AS n FROM matches m JOIN games g ON g.match_id=m.id "
            "WHERE m.status='finished' AND NOT EXISTS "
            "(SELECT 1 FROM player_stats p WHERE p.match_id=m.id)"
        ),
    }
    checked = {
        "matches": scalar("SELECT COUNT(*) AS n FROM matches"),
        "matches_with_player_rows": scalar("SELECT COUNT(DISTINCT match_id) AS n FROM player_stats"),
        "games": scalar("SELECT COUNT(*) AS n FROM games"),
        "player_rows": scalar("SELECT COUNT(*) AS n FROM player_stats"),
    }
    return {
        "ok": hard_ok,
        "team_identity_mismatches": team_identity_mismatches,
        "player_team_unknown": player_team_unknown,
        "game_winner_unknown": game_winner_unknown,
        "series_winner_unknown": series_winner_unknown,
        "series_winner_fewer_points": series_winner_fewer_points,
        "map_agent_rows_with_winner_mismatch": map_agent_rows_with_winner_mismatch,
        "informational": informational,
        "checked": checked,
    }
