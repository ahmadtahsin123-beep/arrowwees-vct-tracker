"""Phase 6 storage helpers: preferences, Pick'em, MVP votes, analytics, recents.

All functions accept a Database instance and use its connection/lock helpers.
Schema creation is additive (`CREATE TABLE IF NOT EXISTS`) so it is safe while
the historical backfill is writing to the same SQLite database.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from .models import iso, parse_dt, utc_now

SCHEMA = """
CREATE TABLE IF NOT EXISTS user_prefs (
  user_id TEXT PRIMARY KEY,
  notify_reminders INTEGER NOT NULL DEFAULT 1,
  notify_start INTEGER NOT NULL DEFAULT 0,
  notify_final INTEGER NOT NULL DEFAULT 1,
  notify_followed INTEGER NOT NULL DEFAULT 1,
  notify_digest INTEGER NOT NULL DEFAULT 0,
  paused INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pickem_predictions (
  user_id TEXT NOT NULL,
  match_id TEXT NOT NULL,
  winner_id TEXT NOT NULL,
  winner_name TEXT NOT NULL DEFAULT '',
  predicted_score TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (user_id, match_id)
);
CREATE TABLE IF NOT EXISTS pickem_champion (
  user_id TEXT NOT NULL,
  event_key TEXT NOT NULL,
  team_name TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (user_id, event_key)
);
CREATE TABLE IF NOT EXISTS match_votes (
  user_id TEXT NOT NULL,
  match_id TEXT NOT NULL,
  player_id TEXT NOT NULL,
  player_name TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  PRIMARY KEY (user_id, match_id)
);
CREATE TABLE IF NOT EXISTS analytics_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL,
  ref TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_analytics_kind ON analytics_events(kind, created_at);
CREATE TABLE IF NOT EXISTS user_recent (
  user_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  ref TEXT NOT NULL,
  label TEXT NOT NULL DEFAULT '',
  viewed_at TEXT NOT NULL,
  PRIMARY KEY (user_id, kind, ref)
);
CREATE TABLE IF NOT EXISTS notifications_sent (
  user_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  ref TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (user_id, kind, ref)
);
"""


def ensure_schema(db: Any) -> None:
    with db._lock:
        db.conn.executescript(SCHEMA)
        db.conn.commit()


# ---------------------------------------------------------------- preferences
def get_prefs(db: Any, user_id: str) -> dict[str, Any]:
    row = db._fetchone("SELECT * FROM user_prefs WHERE user_id=?", (str(user_id),)) or {}
    defaults = {
        "user_id": str(user_id), "notify_reminders": 1, "notify_start": 0,
        "notify_final": 1, "notify_followed": 1, "notify_digest": 0, "paused": 0,
    }
    defaults.update({k: row[k] for k in defaults if k in row})
    return defaults


def set_prefs(db: Any, user_id: str, **fields: Any) -> dict[str, Any]:
    allowed = {"notify_reminders", "notify_start", "notify_final", "notify_followed", "notify_digest", "paused"}
    current = get_prefs(db, user_id)
    for key, value in fields.items():
        if key in allowed:
            current[key] = 1 if value else 0
    current["updated_at"] = iso(utc_now())
    db._execute(
        "INSERT INTO user_prefs(user_id, notify_reminders, notify_start, notify_final, notify_followed, notify_digest, paused, updated_at) "
        "VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET notify_reminders=excluded.notify_reminders, "
        "notify_start=excluded.notify_start, notify_final=excluded.notify_final, notify_followed=excluded.notify_followed, "
        "notify_digest=excluded.notify_digest, paused=excluded.paused, updated_at=excluded.updated_at",
        (current["user_id"], current["notify_reminders"], current["notify_start"], current["notify_final"],
         current["notify_followed"], current["notify_digest"], current["paused"], current["updated_at"]),
    )
    return current


def delete_user_data(db: Any, user_id: str) -> dict[str, int]:
    uid = str(user_id)
    counts = {}
    for table, col in (("user_prefs", "user_id"), ("pickem_predictions", "user_id"), ("pickem_champion", "user_id"),
                       ("match_votes", "user_id"), ("user_recent", "user_id"), ("favorites", "user_id"),
                       ("notifications_sent", "user_id")):
        cur = db._execute(f"DELETE FROM {table} WHERE {col}=?", (uid,))
        counts[table] = cur.rowcount if cur is not None else 0
    return counts


# ---------------------------------------------------------------- favourites
def follow(db: Any, user_id: str, kind: str, key: str, label: str) -> bool:
    kind = kind.lower().strip()
    if kind not in ("team", "player", "event", "region", "map"):
        raise ValueError("kind must be team, player, event, region or map")
    return db.toggle_favorite(str(user_id), kind, str(key)[:100], str(label)[:100])


def unfollow(db: Any, user_id: str, kind: str, key: str | None = None) -> int:
    rows = db.list_favorites(str(user_id))
    removed = 0
    for row in rows:
        if row.get("kind") != kind.lower():
            continue
        if key and str(row.get("key")) != str(key) and str(row.get("label") or "").lower() != str(key).lower():
            continue
        if db.remove_favorite(str(user_id), row["kind"], row["key"]):
            removed += 1
    return removed


def delete_favorites(db: Any, user_id: str) -> int:
    cur = db._execute("DELETE FROM favorites WHERE user_id=?", (str(user_id),))
    return cur.rowcount if cur is not None else 0


# ---------------------------------------------------------------- Pick'em
def save_prediction(db: Any, user_id: str, match_id: str, winner_id: str, predicted_score: str | None = None) -> tuple[bool, str]:
    """Save a prediction only when the match is open (upcoming/postponed, before start)."""
    match = db.get_match_row(str(match_id))
    if not match:
        return False, "Match not found."
    now = utc_now()
    when = parse_dt(match.get("scheduled_at"))
    status = str(match.get("status") or "")
    if status not in ("upcoming", "postponed"):
        return False, "Predictions are locked: this match is already live or finished."
    if when is not None and now >= when:
        return False, "Predictions are locked: the scheduled start time has passed."
    if str(winner_id) not in (str(match.get("team1_id") or ""), str(match.get("team2_id") or "")):
        return False, "Winner must be one of the two teams."
    if predicted_score is not None:
        predicted_score = str(predicted_score).strip()[:10]
        if predicted_score and predicted_score not in ("2-0", "2-1", "3-0", "3-1", "3-2", "1-0"):
            return False, "Score must be 2-0, 2-1, 3-0, 3-1 or 3-2."
    winner_name = str(match.get("team1_name") if str(match.get("team1_id") or "") == str(winner_id) else match.get("team2_name") or "")
    now_iso = iso(now)
    db._execute(
        "INSERT INTO pickem_predictions(user_id, match_id, winner_id, winner_name, predicted_score, created_at, updated_at) "
        "VALUES(?,?,?,?,?,?,?) ON CONFLICT(user_id, match_id) DO UPDATE SET winner_id=excluded.winner_id, "
        "winner_name=excluded.winner_name, predicted_score=excluded.predicted_score, updated_at=excluded.updated_at",
        (str(user_id), str(match_id), str(winner_id), winner_name, predicted_score, now_iso, now_iso),
    )
    return True, "Prediction saved."


def get_prediction(db: Any, user_id: str, match_id: str) -> dict[str, Any] | None:
    return db._fetchone("SELECT * FROM pickem_predictions WHERE user_id=? AND match_id=?", (str(user_id), str(match_id)))


def list_user_predictions(db: Any, user_id: str, limit: int = 25) -> list[dict[str, Any]]:
    return db._fetchall(
        "SELECT p.*, m.team1_name, m.team2_name, m.series1, m.series2, m.winner_team_id, m.status, m.scheduled_at, m.event_name "
        "FROM pickem_predictions p LEFT JOIN matches m ON m.id=p.match_id WHERE p.user_id=? ORDER BY m.scheduled_at DESC LIMIT ?",
        (str(user_id), limit),
    )


def _score_row(row: dict[str, Any]) -> tuple[int, int]:
    """Return (winner_points, score_bonus) for one prediction row."""
    if str(row.get("status") or "") != "finished":
        return 0, 0
    winner = str(row.get("winner_team_id") or "")
    if not winner or winner != str(row.get("winner_id") or ""):
        return 0, 0
    points = 3
    bonus = 0
    predicted = str(row.get("predicted_score") or "")
    if predicted:
        try:
            s1, s2 = int(row.get("series1") or 0), int(row.get("series2") or 0)
            actual = f"{max(s1, s2)}-{min(s1, s2)}"
            if predicted == actual:
                bonus = 2
        except (TypeError, ValueError):
            pass
    return points, bonus


def scoreboard(db: Any, *, period: str = "all", event: str | None = None, limit: int = 15) -> list[dict[str, Any]]:
    """Aggregated Pick'em standings. period: all | month."""
    sql = (
        "SELECT p.user_id, p.match_id, p.winner_id, p.predicted_score, m.status, m.winner_team_id, "
        "m.team1_name, m.team2_name, m.series1, m.series2, m.scheduled_at, m.event_name, m.winner_team_id "
        "FROM pickem_predictions p LEFT JOIN matches m ON m.id=p.match_id"
    )
    params: list[Any] = []
    where = ["1=1"]
    now = datetime.now(timezone.utc)
    if period == "month":
        where.append("substr(COALESCE(m.scheduled_at, p.created_at),1,7)=?")
        params.append(now.strftime("%Y-%m"))
    if event:
        where.append("lower(COALESCE(m.event_name,'')) LIKE ?")
        params.append(f"%{event.lower()}%")
    rows = db._fetchall(sql + " WHERE " + " AND ".join(where), params)
    users: dict[str, dict[str, Any]] = {}
    for row in rows:
        entry = users.setdefault(str(row["user_id"]), {
            "user_id": str(row["user_id"]), "points": 0, "correct": 0, "exact": 0,
            "predictions": 0, "settled": 0,
        })
        entry["predictions"] += 1
        win_pts, bonus = _score_row(row)
        if str(row.get("status") or "") == "finished":
            entry["settled"] += 1
            entry["points"] += win_pts + bonus
            if win_pts:
                entry["correct"] += 1
            if bonus:
                entry["exact"] += 1
    table = sorted(users.values(), key=lambda e: (-e["points"], -e["exact"], -e["correct"], e["user_id"]))
    for idx, entry in enumerate(table, start=1):
        entry["rank"] = idx
    return table[: max(1, limit)]


def user_standing(db: Any, user_id: str, period: str = "all") -> dict[str, Any] | None:
    table = scoreboard(db, period=period, limit=100000)
    for entry in table:
        if entry["user_id"] == str(user_id):
            return entry
    return None


def save_champion_pick(db: Any, user_id: str, event_key: str, team_name: str) -> None:
    now_iso = iso(utc_now())
    db._execute(
        "INSERT INTO pickem_champion(user_id, event_key, team_name, created_at) VALUES(?,?,?,?) "
        "ON CONFLICT(user_id, event_key) DO UPDATE SET team_name=excluded.team_name, created_at=excluded.created_at",
        (str(user_id), str(event_key)[:120], str(team_name)[:100], now_iso),
    )


def champion_picks(db: Any, event_key: str) -> list[dict[str, Any]]:
    return db._fetchall(
        "SELECT team_name, COUNT(*) n FROM pickem_champion WHERE event_key=? GROUP BY team_name ORDER BY n DESC",
        (str(event_key),),
    )


# ---------------------------------------------------------------- MVP votes
def save_vote(db: Any, user_id: str, match_id: str, player_id: str, player_name: str = "") -> None:
    now_iso = iso(utc_now())
    db._execute(
        "INSERT INTO match_votes(user_id, match_id, player_id, player_name, created_at) VALUES(?,?,?,?,?) "
        "ON CONFLICT(user_id, match_id) DO UPDATE SET player_id=excluded.player_id, player_name=excluded.player_name, "
        "created_at=excluded.created_at",
        (str(user_id), str(match_id), str(player_id), str(player_name)[:100], now_iso),
    )


def vote_tally(db: Any, match_id: str) -> list[dict[str, Any]]:
    return db._fetchall(
        "SELECT player_id, player_name, COUNT(*) votes FROM match_votes WHERE match_id=? GROUP BY player_id, player_name ORDER BY votes DESC, player_name",
        (str(match_id),),
    )


def get_vote(db: Any, user_id: str, match_id: str) -> dict[str, Any] | None:
    return db._fetchone("SELECT * FROM match_votes WHERE user_id=? AND match_id=?", (str(user_id), str(match_id)))


# ---------------------------------------------------------------- analytics
def log_event(db: Any, kind: str, ref: str = "") -> None:
    try:
        db._execute("INSERT INTO analytics_events(kind, ref, created_at) VALUES(?,?,?)",
                    (str(kind)[:60], str(ref)[:120], iso(utc_now())))
    except Exception:
        pass


def top_events(db: Any, *, days: int = 30, limit: int = 15) -> list[dict[str, Any]]:
    cutoff = iso(utc_now() - __import__("datetime").timedelta(days=days))
    return db._fetchall(
        "SELECT kind, ref, COUNT(*) n FROM analytics_events WHERE created_at>=? GROUP BY kind, ref ORDER BY n DESC LIMIT ?",
        (cutoff, limit),
    )


def event_counts(db: Any, *, days: int = 30) -> list[dict[str, Any]]:
    cutoff = iso(utc_now() - __import__("datetime").timedelta(days=days))
    return db._fetchall(
        "SELECT kind, COUNT(*) n FROM analytics_events WHERE created_at>=? GROUP BY kind ORDER BY n DESC", (cutoff,)
    )


def record_view(db: Any, user_id: str, kind: str, ref: str, label: str) -> None:
    try:
        db._execute(
            "INSERT INTO user_recent(user_id, kind, ref, label, viewed_at) VALUES(?,?,?,?,?) "
            "ON CONFLICT(user_id, kind, ref) DO UPDATE SET label=excluded.label, viewed_at=excluded.viewed_at",
            (str(user_id), kind, str(ref)[:100], str(label)[:100], iso(utc_now())),
        )
    except Exception:
        pass


def recent_views(db: Any, user_id: str, limit: int = 8) -> list[dict[str, Any]]:
    return db._fetchall("SELECT * FROM user_recent WHERE user_id=? ORDER BY viewed_at DESC LIMIT ?", (str(user_id), limit))


# ---------------------------------------------------------------- notifications
def mark_notified(db: Any, user_id: str, kind: str, ref: str) -> bool:
    """True when this notification is new (not sent before)."""
    existing = db._fetchone("SELECT 1 AS x FROM notifications_sent WHERE user_id=? AND kind=? AND ref=?",
                            (str(user_id), kind, str(ref)))
    if existing:
        return False
    db._execute("INSERT OR IGNORE INTO notifications_sent(user_id, kind, ref, created_at) VALUES(?,?,?,?)",
                (str(user_id), kind, str(ref), iso(utc_now())))
    return True


def prefs_for_followers(db: Any, kind: str, key: str) -> list[dict[str, Any]]:
    return db._fetchall(
        "SELECT f.user_id, COALESCE(p.notify_final,1) AS notify_final, COALESCE(p.notify_followed,1) AS notify_followed, "
        "COALESCE(p.paused,0) AS paused FROM favorites f LEFT JOIN user_prefs p ON p.user_id=f.user_id "
        "WHERE f.kind=? AND (lower(f.key)=? OR lower(f.label)=?)",
        (kind, str(key).lower(), str(key).lower()),
    )
