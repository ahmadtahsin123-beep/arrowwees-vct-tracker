from __future__ import annotations

import json
import logging
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterable, Iterator

from . import data_quality
from .models import (
    GameState,
    MatchRecord,
    PlayerStat,
    SeriesState,
    Team,
    iso,
    parse_dt,
    utc_now,
)

logger = logging.getLogger(__name__)

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS matches (
  id TEXT PRIMARY KEY,
  event_id TEXT NOT NULL DEFAULT '',
  tournament_name TEXT NOT NULL DEFAULT '',
  event_name TEXT NOT NULL DEFAULT '',
  title_name TEXT NOT NULL DEFAULT 'VALORANT',
  region TEXT NOT NULL DEFAULT 'Unknown',
  taxonomy TEXT NOT NULL DEFAULT 'VCT',
  scheduled_at TEXT NOT NULL,
  format_name TEXT NOT NULL DEFAULT '',
  format_short TEXT NOT NULL DEFAULT '',
  team1_id TEXT NOT NULL DEFAULT '',
  team1_name TEXT NOT NULL DEFAULT 'TBD',
  team1_short TEXT NOT NULL DEFAULT '',
  team1_logo TEXT,
  team2_id TEXT NOT NULL DEFAULT '',
  team2_name TEXT NOT NULL DEFAULT 'TBD',
  team2_short TEXT NOT NULL DEFAULT '',
  team2_logo TEXT,
  status TEXT NOT NULL DEFAULT 'upcoming',
  series1 INTEGER NOT NULL DEFAULT 0,
  series2 INTEGER NOT NULL DEFAULT 0,
  current_map TEXT,
  current_map1 INTEGER NOT NULL DEFAULT 0,
  current_map2 INTEGER NOT NULL DEFAULT 0,
  winner_team_id TEXT,
  stream_url TEXT,
  vlr_url TEXT,
  vlr_verified INTEGER NOT NULL DEFAULT 0,
  channel_id INTEGER,
  message_id INTEGER,
  reminder_sent_at TEXT,
  data_updated_at TEXT,
  last_success_at TEXT,
  last_fetch_at TEXT,
  stale INTEGER NOT NULL DEFAULT 0,
  render_hash TEXT,
  missing_syncs INTEGER NOT NULL DEFAULT 0,
  live_started_at TEXT,
  finished_at TEXT,
  series_duration_seconds INTEGER,
  live_feed INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reminders (
  match_id TEXT PRIMARY KEY REFERENCES matches(id) ON DELETE CASCADE,
  due_at TEXT NOT NULL,
  scheduled_at TEXT NOT NULL,
  sent_at TEXT,
  status TEXT NOT NULL DEFAULT 'pending',
  message_id TEXT,
  attempts INTEGER NOT NULL DEFAULT 0,
  last_error TEXT,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS games (
  match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
  game_number INTEGER NOT NULL,
  game_id TEXT,
  map_name TEXT NOT NULL,
  team1_score INTEGER NOT NULL DEFAULT 0,
  team2_score INTEGER NOT NULL DEFAULT 0,
  winner_team_id TEXT,
  started INTEGER NOT NULL DEFAULT 0,
  finished INTEGER NOT NULL DEFAULT 0,
  duration_seconds INTEGER,
  team1_money INTEGER NOT NULL DEFAULT 0,
  team2_money INTEGER NOT NULL DEFAULT 0,
  team1_loadout INTEGER NOT NULL DEFAULT 0,
  team2_loadout INTEGER NOT NULL DEFAULT 0,
  team1_networth INTEGER NOT NULL DEFAULT 0,
  team2_networth INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (match_id, game_number)
);

CREATE TABLE IF NOT EXISTS player_stats (
  match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
  game_number INTEGER NOT NULL,
  player_id TEXT NOT NULL,
  name TEXT NOT NULL,
  team_id TEXT NOT NULL DEFAULT '',
  team_name TEXT NOT NULL DEFAULT '',
  agent TEXT,
  kills INTEGER NOT NULL DEFAULT 0,
  deaths INTEGER NOT NULL DEFAULT 0,
  assists INTEGER NOT NULL DEFAULT 0,
  headshots INTEGER NOT NULL DEFAULT 0,
  damage_dealt INTEGER NOT NULL DEFAULT 0,
  damage_taken INTEGER NOT NULL DEFAULT 0,
  first_kill INTEGER,
  rounds_played INTEGER NOT NULL DEFAULT 0,
  net_worth INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (match_id, game_number, player_id)
);

CREATE TABLE IF NOT EXISTS favorites (
  user_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  key TEXT NOT NULL,
  label TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  PRIMARY KEY (user_id, kind, key)
);

CREATE TABLE IF NOT EXISTS cache_entries (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS delivery_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  match_id TEXT,
  action TEXT NOT NULL,
  status TEXT NOT NULL,
  detail TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ingest_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_type TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  ok INTEGER NOT NULL DEFAULT 0,
  detail TEXT
);

-- Historical entities (Phase 5). Stable GRID IDs are the keys.
CREATE TABLE IF NOT EXISTS tournaments (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL DEFAULT '',
  short_name TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL DEFAULT '',
  tier TEXT NOT NULL DEFAULT 'Other',
  region TEXT NOT NULL DEFAULT 'Unknown',
  season TEXT NOT NULL DEFAULT '',
  start_date TEXT,
  end_date TEXT,
  parent_id TEXT NOT NULL DEFAULT '',
  matches INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS teams (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL DEFAULT '',
  short_name TEXT NOT NULL DEFAULT '',
  region TEXT NOT NULL DEFAULT 'Unknown',
  logo_url TEXT,
  first_seen TEXT,
  last_seen TEXT,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS players (
  id TEXT PRIMARY KEY,
  nickname TEXT NOT NULL DEFAULT '',
  current_team_id TEXT NOT NULL DEFAULT '',
  current_team_name TEXT NOT NULL DEFAULT '',
  first_seen TEXT,
  last_seen TEXT,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS player_team_appearances (
  player_id TEXT NOT NULL,
  team_id TEXT NOT NULL,
  match_id TEXT NOT NULL,
  team_name TEXT NOT NULL DEFAULT '',
  scheduled_at TEXT,
  PRIMARY KEY (player_id, team_id, match_id)
);

CREATE TABLE IF NOT EXISTS series_ingest (
  series_id TEXT PRIMARY KEY,
  state TEXT NOT NULL DEFAULT 'DISCOVERED',
  attempts INTEGER NOT NULL DEFAULT 0,
  last_error TEXT,
  next_retry_at TEXT,
  data_version TEXT,
  discovered_at TEXT,
  fetched_at TEXT,
  stored_at TEXT,
  validated_at TEXT,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS history_partitions (
  id TEXT PRIMARY KEY,
  start_at TEXT NOT NULL,
  end_at TEXT NOT NULL,
  cursor TEXT,
  pages INTEGER NOT NULL DEFAULT 0,
  discovered INTEGER NOT NULL DEFAULT 0,
  total_count INTEGER,
  status TEXT NOT NULL DEFAULT 'PENDING',
  last_error TEXT,
  updated_at TEXT NOT NULL
);
"""

MATCH_FIELDS = {
    "event_id", "tournament_name", "event_name", "title_name", "region", "taxonomy",
    "scheduled_at", "format_name", "format_short",
    "team1_id", "team1_name", "team1_short", "team1_logo",
    "team2_id", "team2_name", "team2_short", "team2_logo",
    "status", "series1", "series2", "current_map", "current_map1", "current_map2",
    "winner_team_id", "stream_url", "vlr_url", "vlr_verified",
    "channel_id", "message_id", "reminder_sent_at", "data_updated_at",
    "last_success_at", "last_fetch_at", "stale", "render_hash", "missing_syncs",
    "live_started_at", "finished_at", "updated_at", "series_duration_seconds",
    "tournament_id", "season", "stage", "data_version", "ingest_state", "source", "live_feed",
}


class Database:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._batch_depth = 0
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False, timeout=30)
        self.conn.row_factory = sqlite3.Row
        with self._lock:
            self.conn.executescript(SCHEMA)
            self._migrate()
            from . import product_store
            product_store.ensure_schema(self)
            self.conn.commit()
        # Repair legacy GRID rows where the match teams differ from the
        # Series State player rows. Safe and idempotent; runs once per DB.
        try:
            if not self.get_setting(data_quality.REPAIR_SETTING):
                with self.batch():
                    result = data_quality.repair_all(self)
                    self.set_setting(data_quality.REPAIR_SETTING, 1)
                logger.info("Legacy team identity repair: %s matches repaired", result.get("repaired", 0))
        except Exception:
            logger.exception("Legacy team identity repair failed")

    def _migrate(self) -> None:
        """Add columns introduced after the first deployed schema."""
        additions = (
            ("matches", "series_duration_seconds", "INTEGER"),
            ("games", "duration_seconds", "INTEGER"),
            ("player_stats", "damage_taken", "INTEGER NOT NULL DEFAULT 0"),
            ("player_stats", "net_worth", "INTEGER NOT NULL DEFAULT 0"),
            ("games", "team1_money", "INTEGER NOT NULL DEFAULT 0"),
            ("games", "team2_money", "INTEGER NOT NULL DEFAULT 0"),
            ("games", "team1_loadout", "INTEGER NOT NULL DEFAULT 0"),
            ("games", "team2_loadout", "INTEGER NOT NULL DEFAULT 0"),
            ("games", "team1_networth", "INTEGER NOT NULL DEFAULT 0"),
            ("games", "team2_networth", "INTEGER NOT NULL DEFAULT 0"),
            ("matches", "tournament_id", "TEXT NOT NULL DEFAULT ''"),
            ("matches", "season", "TEXT NOT NULL DEFAULT ''"),
            ("matches", "stage", "TEXT NOT NULL DEFAULT ''"),
            ("matches", "data_version", "TEXT"),
            ("matches", "ingest_state", "TEXT NOT NULL DEFAULT ''"),
            ("matches", "source", "TEXT NOT NULL DEFAULT 'GRID'"),
            ("matches", "live_feed", "INTEGER NOT NULL DEFAULT 1"),
        )
        for table, column, definition in additions:
            columns = {row[1] for row in self.conn.execute(f"PRAGMA table_info({table})").fetchall()}
            if column not in columns:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        self.conn.executescript(
            """
            CREATE INDEX IF NOT EXISTS idx_matches_scheduled ON matches(scheduled_at);
            CREATE INDEX IF NOT EXISTS idx_matches_status_sched ON matches(status, scheduled_at);
            CREATE INDEX IF NOT EXISTS idx_matches_team1 ON matches(team1_id);
            CREATE INDEX IF NOT EXISTS idx_matches_team2 ON matches(team2_id);
            CREATE INDEX IF NOT EXISTS idx_matches_event ON matches(event_name);
            CREATE INDEX IF NOT EXISTS idx_games_match ON games(match_id);
            CREATE INDEX IF NOT EXISTS idx_games_game_id ON games(game_id);
            CREATE INDEX IF NOT EXISTS idx_stats_player ON player_stats(player_id);
            CREATE INDEX IF NOT EXISTS idx_stats_name ON player_stats(name);
            CREATE INDEX IF NOT EXISTS idx_stats_match ON player_stats(match_id);
            CREATE INDEX IF NOT EXISTS idx_stats_team ON player_stats(team_id);
            CREATE INDEX IF NOT EXISTS idx_ingest_state ON series_ingest(state, next_retry_at);
            CREATE INDEX IF NOT EXISTS idx_team_app_player ON player_team_appearances(player_id);
            CREATE INDEX IF NOT EXISTS idx_team_app_team ON player_team_appearances(team_id);
            CREATE VIEW IF NOT EXISTS player_team_history AS
              SELECT a.player_id, a.team_id, a.team_name, COUNT(DISTINCT a.match_id) AS matches,
                     MIN(a.scheduled_at) AS first_match_at, MAX(a.scheduled_at) AS last_match_at
              FROM player_team_appearances a GROUP BY a.player_id, a.team_id;
            """
        )

    @contextmanager
    def batch(self) -> Iterator[None]:
        """Group many writes in one transaction (one commit at the end)."""
        with self._lock:
            self._batch_depth += 1
            try:
                yield
            except Exception:
                self._batch_depth -= 1
                if self._batch_depth == 0:
                    self.conn.rollback()
                raise
            else:
                self._batch_depth -= 1
                if self._batch_depth == 0:
                    self.conn.commit()

    def close(self) -> None:
        with self._lock:
            self.conn.close()

    def _execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self.conn.execute(sql, tuple(params))
            if self._batch_depth == 0:
                self.conn.commit()
            return cur

    def _fetchone(self, sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
        with self._lock:
            row = self.conn.execute(sql, tuple(params)).fetchone()
            return dict(row) if row else None

    def _fetchall(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self.conn.execute(sql, tuple(params)).fetchall()]

    # ---- settings ---------------------------------------------------------
    def get_setting(self, key: str, default: Any = None) -> Any:
        row = self._fetchone("SELECT value FROM settings WHERE key=?", (key,))
        if not row:
            return default
        try:
            return json.loads(row["value"])
        except json.JSONDecodeError:
            return row["value"]

    def set_setting(self, key: str, value: Any) -> None:
        self._execute(
            "INSERT INTO settings(key,value,updated_at) VALUES(?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (key, json.dumps(value), iso(utc_now())),
        )

    # ---- match rows -------------------------------------------------------
    def get_match_row(self, match_id: str) -> dict[str, Any] | None:
        return self._fetchone("SELECT * FROM matches WHERE id=?", (str(match_id),))

    def insert_match(self, match: MatchRecord, *, region: str, taxonomy: str, live_feed: int = 1) -> None:
        now = iso(utc_now())
        self._execute(
            """
            INSERT OR IGNORE INTO matches(
              id,event_id,tournament_id,tournament_name,event_name,title_name,region,taxonomy,scheduled_at,
              season,format_name,format_short,team1_id,team1_name,team1_short,team1_logo,
              team2_id,team2_name,team2_short,team2_logo,stream_url,data_updated_at,created_at,updated_at,live_feed
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                str(match.id), match.event_id, match.event_id, match.tournament_name, match.event_name,
                match.title_name, region, taxonomy, iso(match.scheduled_at), str(match.scheduled_at.year),
                match.format_name, match.format_short, match.team1.id, match.team1.name, match.team1.short,
                match.team1.logo_url, match.team2.id, match.team2.name, match.team2.short,
                match.team2.logo_url, match.stream_url, iso(match.data_updated_at), now, now, int(live_feed),
            ),
        )

    def update_match(self, match_id: str, **fields: Any) -> None:
        filtered = {k: v for k, v in fields.items() if k in MATCH_FIELDS}
        if not filtered:
            return
        for key in ("scheduled_at", "reminder_sent_at", "data_updated_at", "last_success_at", "last_fetch_at", "live_started_at", "finished_at"):
            if key in filtered and isinstance(filtered[key], datetime):
                filtered[key] = iso(filtered[key])
        filtered["updated_at"] = iso(utc_now())
        cols = ", ".join(f"{k}=?" for k in filtered)
        params = list(filtered.values()) + [str(match_id)]
        self._execute(f"UPDATE matches SET {cols} WHERE id=?", params)

    def list_match_rows(self, *, statuses: tuple[str, ...] | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if statuses:
            marks = ",".join("?" for _ in statuses)
            return self._fetchall(
                f"SELECT * FROM matches WHERE status IN ({marks}) ORDER BY scheduled_at ASC LIMIT ?",
                (*statuses, limit),
            )
        return self._fetchall("SELECT * FROM matches ORDER BY scheduled_at DESC LIMIT ?", (limit,))

    def list_upcoming_rows(self, *, since: datetime | None = None, limit: int = 50) -> list[dict[str, Any]]:
        """Upcoming live-feed rows (major VCT events) in the current window."""
        cutoff = since or (utc_now() - timedelta(hours=2))
        return self._fetchall(
            "SELECT * FROM matches WHERE status='upcoming' AND live_feed=1 AND scheduled_at >= ? ORDER BY scheduled_at ASC LIMIT ?",
            (iso(cutoff), limit),
        )

    def list_active_feed_rows(self, limit: int = 200) -> list[dict[str, Any]]:
        return self._fetchall(
            "SELECT * FROM matches WHERE status IN ('upcoming','live') AND live_feed=1 ORDER BY scheduled_at ASC LIMIT ?",
            (limit,),
        )

    def list_upcoming_between(
        self,
        *,
        start: datetime,
        end: datetime,
        statuses: tuple[str, ...] = ("upcoming", "postponed"),
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Rows in a date range. Keeps history rows from hiding current rows."""
        marks = ",".join("?" for _ in statuses)
        return self._fetchall(
            f"SELECT * FROM matches WHERE status IN ({marks}) AND scheduled_at >= ? AND scheduled_at <= ? "
            "ORDER BY scheduled_at ASC LIMIT ?",
            (*statuses, iso(start), iso(end), limit),
        )

    def list_backfill_candidates(
        self,
        *,
        cutoff: datetime,
        retry_before: datetime,
        limit: int = 400,
    ) -> list[dict[str, Any]]:
        """Past rows without a successful Series State fetch, newest first."""
        return self._fetchall(
            "SELECT * FROM matches WHERE status IN ('upcoming','postponed') AND scheduled_at < ? "
            "AND last_success_at IS NULL AND (last_fetch_at IS NULL OR last_fetch_at < ?) "
            "ORDER BY scheduled_at DESC LIMIT ?",
            (iso(cutoff), iso(retry_before), limit),
        )

    def recent_results(self, limit: int = 10, *, include_all: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM matches WHERE status='finished'"
        if not include_all:
            sql += " AND live_feed=1"
        sql += " ORDER BY scheduled_at DESC LIMIT ?"
        return self._fetchall(sql, (limit,))

    def matches_for_team(self, team_query: str, limit: int = 20) -> list[dict[str, Any]]:
        q = f"%{team_query.lower()}%"
        return self._fetchall(
            "SELECT * FROM matches WHERE lower(team1_name) LIKE ? OR lower(team2_name) LIKE ? "
            "OR lower(team1_short) LIKE ? OR lower(team2_short) LIKE ? "
            "ORDER BY scheduled_at DESC LIMIT ?",
            (q, q, q, q, limit),
        )

    # ---- series state persistence ----------------------------------------
    def save_series_state(self, state: SeriesState, *, match: MatchRecord | None = None) -> None:
        now = iso(utc_now())
        t1 = state.team1
        t2 = state.team2
        with self.batch():
            if t1 is not None and t2 is not None:
                self.update_match(
                    state.match_id,
                    series1=t1.score if t1.score or state.started else 0,
                    series2=t2.score if t2.score or state.started else 0,
                    current_map=(state.current_game.map_name if state.current_game else None),
                    current_map1=(state.current_game.team1_score if state.current_game else 0),
                    current_map2=(state.current_game.team2_score if state.current_game else 0),
                    winner_team_id=state.winner_team_id,
                    series_duration_seconds=state.duration_seconds,
                    data_version=state.data_version,
                )
            self._execute("DELETE FROM games WHERE match_id=?", (state.match_id,))
            self._execute("DELETE FROM player_stats WHERE match_id=?", (state.match_id,))
            game_rows = []
            stat_rows = []
            for game in state.games:
                game_rows.append((
                    state.match_id, game.number, game.game_id, game.map_name, game.team1_score,
                    game.team2_score, game.winner_team_id, int(game.started), int(game.finished),
                    game.duration_seconds, game.team1_money, game.team2_money, game.team1_loadout,
                    game.team2_loadout, game.team1_networth, game.team2_networth, now,
                ))
                for p in game.players:
                    stat_rows.append((
                        state.match_id, game.number, p.player_id, p.name, p.team_id, p.team_name,
                        p.agent, p.kills, p.deaths, p.assists, p.headshots, p.damage_dealt,
                        p.damage_taken, None if p.first_kill is None else int(p.first_kill),
                        p.rounds_played, p.net_worth, now,
                    ))
            if game_rows:
                self.conn.executemany(
                    "INSERT OR REPLACE INTO games(match_id,game_number,game_id,map_name,team1_score,team2_score,winner_team_id,started,finished,duration_seconds,team1_money,team2_money,team1_loadout,team2_loadout,team1_networth,team2_networth,updated_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    game_rows,
                )
            if stat_rows:
                self.conn.executemany(
                    "INSERT OR REPLACE INTO player_stats(match_id,game_number,player_id,name,team_id,team_name,agent,kills,deaths,assists,headshots,damage_dealt,damage_taken,first_kill,rounds_played,net_worth,updated_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    stat_rows,
                )
        # Keep legacy match rows aligned with the Series State team IDs.
        try:
            data_quality.repair_match(self, state.match_id)
        except Exception:
            logger.exception("Team identity repair failed for match %s", state.match_id)

    def get_games(self, match_id: str) -> list[dict[str, Any]]:
        return self._fetchall("SELECT * FROM games WHERE match_id=? ORDER BY game_number ASC", (str(match_id),))

    def get_players(self, match_id: str, game_number: int) -> list[dict[str, Any]]:
        return self._fetchall(
            "SELECT * FROM player_stats WHERE match_id=? AND game_number=? ORDER BY team_id ASC, kills DESC, deaths ASC",
            (str(match_id), int(game_number)),
        )

    def load_match(self, match_id: str) -> MatchRecord | None:
        row = self.get_match_row(match_id)
        if not row:
            return None
        return self._row_to_match(row)

    def _row_to_match(self, row: dict[str, Any]) -> MatchRecord:
        games = []
        for g in self.get_games(row["id"]):
            players = [
                PlayerStat(
                    player_id=p["player_id"], name=p["name"], team_id=p["team_id"],
                    team_name=p["team_name"], agent=p.get("agent"), kills=p["kills"],
                    deaths=p["deaths"], assists=p["assists"], headshots=p["headshots"],
                    damage_dealt=p["damage_dealt"], damage_taken=int(p.get("damage_taken") or 0),
                    first_kill=(None if p.get("first_kill") is None else bool(p["first_kill"])),
                    rounds_played=p["rounds_played"],
                    net_worth=int(p.get("net_worth") or 0),
                )
                for p in self.get_players(row["id"], g["game_number"])
            ]
            games.append(
                GameState(
                    number=g["game_number"], map_name=g["map_name"],
                    team1_score=g["team1_score"], team2_score=g["team2_score"],
                    winner_team_id=g.get("winner_team_id"), started=bool(g["started"]),
                    finished=bool(g["finished"]), players=players, game_id=g.get("game_id"),
                    duration_seconds=g.get("duration_seconds"),
                    team1_money=int(g.get("team1_money") or 0), team2_money=int(g.get("team2_money") or 0),
                    team1_loadout=int(g.get("team1_loadout") or 0), team2_loadout=int(g.get("team2_loadout") or 0),
                    team1_networth=int(g.get("team1_networth") or 0), team2_networth=int(g.get("team2_networth") or 0),
                )
            )
        scheduled = parse_dt(row["scheduled_at"]) or utc_now()
        match = MatchRecord(
            id=row["id"], event_id=row["event_id"], tournament_name=row["tournament_name"],
            event_name=row["event_name"], region=row["region"], taxonomy=row["taxonomy"],
            title_name=row["title_name"], scheduled_at=scheduled,
            format_name=row["format_name"], format_short=row["format_short"],
            team1=Team(row["team1_id"], row["team1_name"], row["team1_short"], row.get("team1_logo")),
            team2=Team(row["team2_id"], row["team2_name"], row["team2_short"], row.get("team2_logo")),
            stream_url=row.get("stream_url"), vlr_url=row.get("vlr_url"),
            vlr_verified=bool(row.get("vlr_verified")), status=row["status"],
            series1=row["series1"], series2=row["series2"], current_map=row.get("current_map"),
            current_map1=row["current_map1"], current_map2=row["current_map2"],
            winner_team_id=row.get("winner_team_id"), channel_id=row.get("channel_id"),
            message_id=row.get("message_id"),
            reminder_due_at=None, reminder_sent_at=parse_dt(row.get("reminder_sent_at")),
            reminder_status="pending", data_updated_at=parse_dt(row.get("data_updated_at")),
            series_duration_seconds=row.get("series_duration_seconds"),
            last_success_at=parse_dt(row.get("last_success_at")),
            last_fetch_at=parse_dt(row.get("last_fetch_at")),
            stale=bool(row.get("stale")), render_hash=row.get("render_hash"),
            missing_syncs=int(row.get("missing_syncs") or 0), games=games,
        )
        rem = self.get_reminder(row["id"])
        if rem:
            match.reminder_due_at = parse_dt(rem.get("due_at"))
            match.reminder_status = rem.get("status") or "pending"
            if rem.get("sent_at"):
                match.reminder_sent_at = parse_dt(rem.get("sent_at"))
        return match

    def list_matches(self, *, statuses: tuple[str, ...] | None = None, limit: int = 50) -> list[MatchRecord]:
        return [self._row_to_match(r) for r in self.list_match_rows(statuses=statuses, limit=limit)]

    # ---- reminders --------------------------------------------------------
    def get_reminder(self, match_id: str) -> dict[str, Any] | None:
        return self._fetchone("SELECT * FROM reminders WHERE match_id=?", (str(match_id),))

    def ensure_reminder(self, match_id: str, scheduled_at: datetime, reminder_minutes: int) -> None:
        from datetime import timedelta
        due = scheduled_at - timedelta(minutes=reminder_minutes)
        now = iso(utc_now())
        existing = self.get_reminder(match_id)
        if existing is None:
            self._execute(
                "INSERT INTO reminders(match_id,due_at,scheduled_at,status,updated_at) VALUES(?,?,?,?,?)",
                (str(match_id), iso(due), iso(scheduled_at), "pending", now),
            )
            return
        old_scheduled = existing.get("scheduled_at")
        if old_scheduled != iso(scheduled_at):
            # Schedule changed: recompute the reminder. A new alert is allowed
            # for the new official start time.
            self._execute(
                "UPDATE reminders SET due_at=?, scheduled_at=?, sent_at=NULL, status='pending', message_id=NULL, attempts=0, last_error=NULL, updated_at=? WHERE match_id=?",
                (iso(due), iso(scheduled_at), now, str(match_id)),
            )

    def reset_reminder_pending(self, match_id: str, status: str = "pending") -> None:
        self._execute("UPDATE reminders SET status=?, updated_at=? WHERE match_id=?", (status, iso(utc_now()), str(match_id)))

    def due_reminders(self, now: datetime) -> list[dict[str, Any]]:
        return self._fetchall(
            "SELECT r.* FROM reminders r JOIN matches m ON m.id=r.match_id "
            "WHERE r.status='pending' AND r.due_at <= ? AND m.status='upcoming' "
            "ORDER BY r.due_at ASC",
            (iso(now),),
        )

    def mark_reminder(self, match_id: str, status: str, *, message_id: str | None = None, error: str | None = None) -> None:
        now = iso(utc_now())
        if status == "sent":
            self._execute(
                "UPDATE reminders SET status='sent', sent_at=?, message_id=?, attempts=attempts+1, last_error=NULL, updated_at=? WHERE match_id=?",
                (now, message_id, now, str(match_id)),
            )
            self.update_match(match_id, reminder_sent_at=utc_now())
        elif status == "failed":
            self._execute(
                "UPDATE reminders SET attempts=attempts+1, last_error=?, updated_at=? WHERE match_id=?",
                (error, now, str(match_id)),
            )
        else:
            self._execute(
                "UPDATE reminders SET status=?, updated_at=? WHERE match_id=?",
                (status, now, str(match_id)),
            )

    # ---- logging / health -------------------------------------------------
    def log_delivery(self, match_id: str | None, action: str, status: str, detail: str | None = None) -> None:
        self._execute(
            "INSERT INTO delivery_log(match_id,action,status,detail,created_at) VALUES(?,?,?,?,?)",
            (str(match_id) if match_id else None, action, status, detail, iso(utc_now())),
        )

    def start_ingest_run(self, run_type: str) -> int:
        cur = self._execute(
            "INSERT INTO ingest_runs(run_type,started_at,ok,detail) VALUES(?,?,0,?)",
            (run_type, iso(utc_now()), "running"),
        )
        return int(cur.lastrowid)

    def finish_ingest_run(self, run_id: int, ok: bool, detail: str | None = None) -> None:
        self._execute(
            "UPDATE ingest_runs SET finished_at=?, ok=?, detail=? WHERE id=?",
            (iso(utc_now()), int(ok), detail, int(run_id)),
        )

    def last_ingest_run(self, run_type: str) -> dict[str, Any] | None:
        return self._fetchone(
            "SELECT * FROM ingest_runs WHERE run_type=? ORDER BY id DESC LIMIT 1", (run_type,)
        )

    # ---- shared expiring cache (bounded) ----------------------------------
    CACHE_MAX_ENTRIES = 300

    def cache_get(self, key: str) -> Any | None:
        row = self._fetchone("SELECT value, expires_at FROM cache_entries WHERE key=?", (key,))
        if not row:
            return None
        expires = parse_dt(row.get("expires_at"))
        if expires and expires <= utc_now():
            self._execute("DELETE FROM cache_entries WHERE key=?", (key,))
            return None
        try:
            return json.loads(row["value"])
        except (json.JSONDecodeError, TypeError):
            return None

    def cache_set(self, key: str, value: Any, ttl_seconds: int) -> None:
        now = utc_now()
        expires = now + timedelta(seconds=max(1, int(ttl_seconds)))
        self._execute(
            "INSERT INTO cache_entries(key,value,expires_at,updated_at) VALUES(?,?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, expires_at=excluded.expires_at, updated_at=excluded.updated_at",
            (key, json.dumps(value, default=str), iso(expires), iso(now)),
        )
        self._execute("DELETE FROM cache_entries WHERE expires_at <= ?", (iso(now),))
        count = self._fetchone("SELECT COUNT(*) AS n FROM cache_entries")["n"]
        if count > self.CACHE_MAX_ENTRIES:
            self._execute(
                "DELETE FROM cache_entries WHERE key IN (SELECT key FROM cache_entries ORDER BY updated_at ASC LIMIT ?)",
                (count - self.CACHE_MAX_ENTRIES,),
            )

    def cache_clear(self) -> int:
        count = self.cache_count()
        self._execute("DELETE FROM cache_entries")
        return count

    def cache_count(self) -> int:
        row = self._fetchone("SELECT COUNT(*) AS n FROM cache_entries")
        return int(row["n"]) if row else 0

    # ---- favorites (personal watchlists) ----------------------------------
    def add_favorite(self, user_id: str, kind: str, key: str, label: str = "") -> None:
        self._execute(
            "INSERT INTO favorites(user_id,kind,key,label,created_at) VALUES(?,?,?,?,?) "
            "ON CONFLICT(user_id,kind,key) DO UPDATE SET label=excluded.label",
            (str(user_id), kind, str(key), (label or str(key))[:120], iso(utc_now())),
        )

    def remove_favorite(self, user_id: str, kind: str, key: str) -> bool:
        cur = self._execute(
            "DELETE FROM favorites WHERE user_id=? AND kind=? AND key=?",
            (str(user_id), kind, str(key)),
        )
        return cur.rowcount > 0

    def is_favorite(self, user_id: str, kind: str, key: str) -> bool:
        return bool(self._fetchone(
            "SELECT 1 AS ok FROM favorites WHERE user_id=? AND kind=? AND key=?",
            (str(user_id), kind, str(key)),
        ))

    def toggle_favorite(self, user_id: str, kind: str, key: str, label: str = "") -> bool:
        if self.is_favorite(user_id, kind, key):
            self.remove_favorite(user_id, kind, key)
            return False
        self.add_favorite(user_id, kind, key, label)
        return True

    def list_favorites(self, user_id: str) -> list[dict[str, Any]]:
        return self._fetchall(
            "SELECT * FROM favorites WHERE user_id=? ORDER BY kind ASC, label ASC", (str(user_id),)
        )

    def favorite_count(self) -> int:
        row = self._fetchone("SELECT COUNT(*) AS n FROM favorites")
        return int(row["n"]) if row else 0

    # ---- analytics source rows --------------------------------------------
    def all_stats_rows(self) -> list[dict[str, Any]]:
        return self._fetchall(
            """
            SELECT m.id AS match_id, m.event_name, m.region, m.taxonomy, m.scheduled_at,
                   m.series1, m.series2, m.team1_id, m.team1_name, m.team1_short,
                   m.team2_id, m.team2_name, m.team2_short, m.winner_team_id, m.status,
                   m.series_duration_seconds,
                   g.game_number, g.map_name, g.team1_score, g.team2_score,
                   g.winner_team_id AS map_winner_team_id, g.duration_seconds AS map_duration_seconds,
                   p.player_id, p.name AS player_name, p.team_id AS player_team_id,
                   p.team_name, p.agent, p.kills, p.deaths, p.assists, p.headshots,
                   p.damage_dealt, p.damage_taken, p.first_kill, p.rounds_played, p.net_worth
            FROM player_stats p
            JOIN games g ON g.match_id = p.match_id AND g.game_number = p.game_number
            JOIN matches m ON m.id = p.match_id
            WHERE m.status = 'finished'
            ORDER BY m.scheduled_at ASC, g.game_number ASC
            """
        )

    def matches_for_event_name(self, name: str, limit: int = 100) -> list[dict[str, Any]]:
        q = f"%{name.lower()}%"
        return self._fetchall(
            "SELECT * FROM matches WHERE lower(event_name) LIKE ? OR lower(tournament_name) LIKE ? "
            "ORDER BY scheduled_at ASC LIMIT ?",
            (q, q, limit),
        )

    def query_results(
        self,
        *,
        team: str | None = None,
        event: str | None = None,
        region: str | None = None,
        days: int | None = None,
        stage: str | None = None,
        limit: int = 25,
        now: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Historical results archive query (all tiers, no live-feed filter)."""
        sql = "SELECT * FROM matches WHERE status='finished'"
        params: list[Any] = []
        if team:
            q = f"%{team.lower()}%"
            sql += " AND (lower(team1_name) LIKE ? OR lower(team2_name) LIKE ? OR lower(team1_short) LIKE ? OR lower(team2_short) LIKE ?)"
            params.extend([q, q, q, q])
        if event:
            q = f"%{event.lower()}%"
            sql += " AND (lower(event_name) LIKE ? OR lower(tournament_name) LIKE ?)"
            params.extend([q, q])
        if region:
            sql += " AND lower(region)=?"
            params.append(region.lower())
        if stage:
            sql += " AND lower(event_name) LIKE ?"
            params.append(f"%{stage.lower()}%")
        if days:
            cutoff = (now or utc_now()) - timedelta(days=int(days))
            sql += " AND scheduled_at >= ?"
            params.append(iso(cutoff))
        sql += " ORDER BY scheduled_at DESC LIMIT ?"
        params.append(max(1, int(limit)))
        return self._fetchall(sql, params)

    def distinct_team_names(self, limit: int = 5000) -> list[str]:
        rows = self._fetchall(
            "SELECT team1_name AS name FROM matches UNION SELECT team2_name FROM matches ORDER BY name LIMIT ?",
            (limit,),
        )
        return [r["name"] for r in rows if r.get("name") and r["name"] != "TBD"]

    def map_names(self, limit: int = 100) -> list[str]:
        rows = self._fetchall(
            "SELECT lower(map_name) nm, COUNT(*) n FROM games WHERE map_name<>'' GROUP BY lower(map_name) ORDER BY n DESC LIMIT ?",
            (limit,),
        )
        return [str(r["nm"]).title().replace("Kay/o", "KAY/O") for r in rows]

    def distinct_player_names(self, limit: int = 5000) -> list[str]:
        rows = self._fetchall(
            "SELECT DISTINCT name FROM player_stats WHERE name != '' ORDER BY name LIMIT ?", (limit,)
        )
        return [r["name"] for r in rows if r.get("name")]

    def distinct_event_names(self, limit: int = 100) -> list[str]:
        rows = self._fetchall(
            "SELECT DISTINCT event_name FROM matches WHERE event_name != '' ORDER BY event_name LIMIT ?", (limit,)
        )
        return [r["event_name"] for r in rows if r.get("event_name")]

    # ---- historical ingestion state (Phase 5) -----------------------------
    def upsert_series_ingest(
        self,
        series_id: str,
        state: str,
        *,
        error: str | None = None,
        data_version: str | None = None,
        next_retry_at: datetime | None = None,
        increment_attempts: bool = False,
    ) -> None:
        now = iso(utc_now())
        self._execute(
            """
            INSERT INTO series_ingest(series_id,state,attempts,last_error,next_retry_at,data_version,
              discovered_at,fetched_at,stored_at,validated_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(series_id) DO UPDATE SET
              state=excluded.state,
              attempts=series_ingest.attempts + ?,
              last_error=excluded.last_error,
              next_retry_at=excluded.next_retry_at,
              data_version=COALESCE(excluded.data_version, series_ingest.data_version),
              fetched_at=CASE WHEN ? IN ('FETCHED','STORED','VALIDATED','UNSUPPORTED') THEN excluded.fetched_at ELSE series_ingest.fetched_at END,
              stored_at=CASE WHEN ? IN ('STORED','VALIDATED') THEN excluded.stored_at ELSE series_ingest.stored_at END,
              validated_at=CASE WHEN ? = 'VALIDATED' THEN excluded.validated_at ELSE series_ingest.validated_at END,
              updated_at=excluded.updated_at
            """,
            (
                str(series_id), state,
                1 if increment_attempts else 0,
                (error or "")[:400] or None,
                iso(next_retry_at), data_version,
                now, now, now, now, now,
                1 if increment_attempts else 0,
                state, state, state,
            ),
        )

    def get_series_ingest(self, series_id: str) -> dict[str, Any] | None:
        return self._fetchone("SELECT * FROM series_ingest WHERE series_id=?", (str(series_id),))

    def list_ingest_candidates(self, *, now: datetime, limit: int = 300, states: tuple[str, ...] = ("DISCOVERED", "FAILED")) -> list[dict[str, Any]]:
        marks = ",".join("?" for _ in states)
        return self._fetchall(
            f"""
            SELECT m.*, s.state AS ingest_state, s.attempts AS ingest_attempts, s.next_retry_at
            FROM series_ingest s JOIN matches m ON m.id = s.series_id
            WHERE s.state IN ({marks})
              AND (s.state != 'FAILED' OR s.next_retry_at IS NULL OR s.next_retry_at <= ?)
            ORDER BY m.scheduled_at DESC LIMIT ?
            """,
            (*states, iso(now), limit),
        )

    def ingest_state_counts(self) -> dict[str, int]:
        rows = self._fetchall("SELECT state, COUNT(*) AS n FROM series_ingest GROUP BY state")
        return {str(r["state"]): int(r["n"]) for r in rows}

    def insert_partition_if_missing(self, partition_id: str, start_at: str, end_at: str) -> None:
        self._execute(
            "INSERT OR IGNORE INTO history_partitions(id,start_at,end_at,status,updated_at) VALUES(?,?,?,?,?)",
            (partition_id, start_at, end_at, "PENDING", iso(utc_now())),
        )

    def get_partition(self, partition_id: str) -> dict[str, Any] | None:
        return self._fetchone("SELECT * FROM history_partitions WHERE id=?", (partition_id,))

    def list_partitions(self, statuses: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
        if statuses:
            marks = ",".join("?" for _ in statuses)
            return self._fetchall(f"SELECT * FROM history_partitions WHERE status IN ({marks}) ORDER BY start_at ASC", statuses)
        return self._fetchall("SELECT * FROM history_partitions ORDER BY start_at ASC")

    def update_partition(self, partition_id: str, **fields: Any) -> None:
        allowed = {"cursor", "pages", "discovered", "total_count", "status", "last_error"}
        filtered = {k: v for k, v in fields.items() if k in allowed}
        if not filtered:
            return
        filtered["updated_at"] = iso(utc_now())
        cols = ", ".join(f"{k}=?" for k in filtered)
        self._execute(f"UPDATE history_partitions SET {cols} WHERE id=?", list(filtered.values()) + [partition_id])

    def index_match_entities(self, match_id: str) -> None:
        """Update tournaments/teams/players/history tables from a stored match."""
        row = self.get_match_row(match_id)
        if not row:
            return
        now = iso(utc_now())
        scheduled = row.get("scheduled_at") or now
        with self.batch():
            tournament_key = str(row.get("tournament_id") or row.get("event_id") or "")
            if not tournament_key:
                tournament_key = "name:" + str(row.get("tournament_name") or row.get("event_name") or "")
            stage = str(row.get("event_name") or "")
            self._execute(
                """
                INSERT INTO tournaments(id,name,short_name,category,tier,region,season,start_date,end_date,parent_id,matches,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,1,?)
                ON CONFLICT(id) DO UPDATE SET
                  name=CASE WHEN excluded.name != '' THEN excluded.name ELSE tournaments.name END,
                  short_name=CASE WHEN excluded.short_name != '' THEN excluded.short_name ELSE tournaments.short_name END,
                  category=excluded.category, tier=excluded.tier,
                  region=CASE WHEN excluded.region != 'Unknown' THEN excluded.region ELSE tournaments.region END,
                  season=excluded.season,
                  start_date=CASE WHEN tournaments.start_date IS NULL OR excluded.start_date < tournaments.start_date THEN excluded.start_date ELSE tournaments.start_date END,
                  end_date=CASE WHEN tournaments.end_date IS NULL OR excluded.end_date > tournaments.end_date THEN excluded.end_date ELSE tournaments.end_date END,
                  matches=tournaments.matches + 1, updated_at=excluded.updated_at
                """,
                (
                    tournament_key, str(row.get("tournament_name") or row.get("event_name") or ""),
                    str(row.get("event_name") or ""), str(row.get("taxonomy") or ""),
                    str(row.get("taxonomy") or "Other"), str(row.get("region") or "Unknown"),
                    str(row.get("season") or ""), str(scheduled)[:10], str(scheduled)[:10],
                    str(row.get("event_id") or "") if tournament_key != str(row.get("event_id") or tournament_key) else "",
                    now,
                ),
            )
            for side in (1, 2):
                team_id = str(row.get(f"team{side}_id") or "")
                team_name = str(row.get(f"team{side}_name") or "")
                if not team_id or not team_name or team_name == "TBD":
                    continue
                self._execute(
                    """
                    INSERT INTO teams(id,name,short_name,region,logo_url,first_seen,last_seen,updated_at)
                    VALUES(?,?,?,?,?,?,?,?)
                    ON CONFLICT(id) DO UPDATE SET
                      name=CASE WHEN excluded.last_seen >= COALESCE(teams.last_seen,'') THEN excluded.name ELSE teams.name END,
                      short_name=CASE WHEN excluded.short_name != '' THEN excluded.short_name ELSE teams.short_name END,
                      region=CASE WHEN excluded.region != 'Unknown' THEN excluded.region ELSE teams.region END,
                      logo_url=COALESCE(excluded.logo_url, teams.logo_url),
                      first_seen=CASE WHEN teams.first_seen IS NULL OR excluded.first_seen < teams.first_seen THEN excluded.first_seen ELSE teams.first_seen END,
                      last_seen=CASE WHEN teams.last_seen IS NULL OR excluded.last_seen > teams.last_seen THEN excluded.last_seen ELSE teams.last_seen END,
                      updated_at=excluded.updated_at
                    """,
                    (team_id, team_name, str(row.get(f"team{side}_short") or ""),
                     str(row.get("region") or "Unknown"), row.get(f"team{side}_logo"), scheduled, scheduled, now),
                )
            players = self._fetchall(
                "SELECT DISTINCT player_id, name, team_id, team_name FROM player_stats WHERE match_id=?",
                (str(match_id),),
            )
            for p in players:
                pid = str(p.get("player_id") or "")
                if not pid:
                    continue
                self._execute(
                    """
                    INSERT INTO players(id,nickname,current_team_id,current_team_name,first_seen,last_seen,updated_at)
                    VALUES(?,?,?,?,?,?,?)
                    ON CONFLICT(id) DO UPDATE SET
                      nickname=CASE WHEN excluded.last_seen >= COALESCE(players.last_seen,'') THEN excluded.nickname ELSE players.nickname END,
                      current_team_id=CASE WHEN excluded.last_seen >= COALESCE(players.last_seen,'') THEN excluded.current_team_id ELSE players.current_team_id END,
                      current_team_name=CASE WHEN excluded.last_seen >= COALESCE(players.last_seen,'') THEN excluded.current_team_name ELSE players.current_team_name END,
                      first_seen=CASE WHEN players.first_seen IS NULL OR excluded.first_seen < players.first_seen THEN excluded.first_seen ELSE players.first_seen END,
                      last_seen=CASE WHEN players.last_seen IS NULL OR excluded.last_seen > players.last_seen THEN excluded.last_seen ELSE players.last_seen END,
                      updated_at=excluded.updated_at
                    """,
                    (pid, str(p.get("name") or "Unknown"), str(p.get("team_id") or ""),
                     str(p.get("team_name") or ""), scheduled, scheduled, now),
                )
                tid = str(p.get("team_id") or "")
                if tid:
                    self._execute(
                        "INSERT OR IGNORE INTO player_team_appearances(player_id,team_id,match_id,team_name,scheduled_at) VALUES(?,?,?,?,?)",
                        (pid, tid, str(match_id), str(p.get("team_name") or ""), scheduled),
                    )

    # ---- analytics queries (all stored matches, no 500-row limit) --------
    def all_finished_match_rows(self) -> list[dict[str, Any]]:
        return self._fetchall("SELECT * FROM matches WHERE status='finished' ORDER BY scheduled_at ASC")

    def finished_matches_between(self, start_iso: str | None = None, end_iso: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM matches WHERE status='finished'"
        params: list[Any] = []
        if start_iso:
            sql += " AND scheduled_at >= ?"
            params.append(start_iso)
        if end_iso:
            sql += " AND scheduled_at <= ?"
            params.append(end_iso)
        sql += " ORDER BY scheduled_at DESC"
        return self._fetchall(sql, params)

    def team_matches(self, team_id: str = "", team_name: str = "") -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if team_id:
            clauses.append("(team1_id=? OR team2_id=?)")
            params.extend([str(team_id), str(team_id)])
        if team_name:
            clauses.append("(lower(team1_name)=? OR lower(team2_name)=? OR lower(team1_short)=? OR lower(team2_short)=?)")
            name = team_name.lower()
            params.extend([name, name, name, name])
        if not clauses:
            return []
        sql = "SELECT * FROM matches WHERE " + " OR ".join(clauses) + " ORDER BY scheduled_at DESC"
        return self._fetchall(sql, params)

    def team_stat_rows(self, team_id: str = "", team_name: str = "") -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if team_id:
            clauses.append("p.team_id=?")
            params.append(str(team_id))
        if team_name:
            clauses.append("lower(p.team_name)=?")
            params.append(team_name.lower())
        if not clauses:
            return []
        return self._fetchall(
            """
            SELECT m.id AS match_id, m.event_name, m.region, m.taxonomy, m.scheduled_at,
                   m.series1, m.series2, m.team1_id, m.team1_name, m.team1_short,
                   m.team2_id, m.team2_name, m.team2_short, m.winner_team_id, m.status,
                   m.series_duration_seconds,
                   g.game_number, g.map_name, g.team1_score, g.team2_score,
                   g.winner_team_id AS map_winner_team_id, g.duration_seconds AS map_duration_seconds,
                   p.player_id, p.name AS player_name, p.team_id AS player_team_id,
                   p.team_name, p.agent, p.kills, p.deaths, p.assists, p.headshots,
                   p.damage_dealt, p.damage_taken, p.first_kill, p.rounds_played, p.net_worth
            FROM player_stats p
            JOIN games g ON g.match_id = p.match_id AND g.game_number = p.game_number
            JOIN matches m ON m.id = p.match_id
            WHERE m.status = 'finished' AND (""" + " OR ".join(clauses) + ")"
            " ORDER BY m.scheduled_at ASC, g.game_number ASC",
            params,
        )

    def player_stat_rows(self, player_id: str = "", name: str = "") -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if player_id:
            clauses.append("p.player_id=?")
            params.append(str(player_id))
        if name:
            clauses.append("lower(p.name)=?")
            params.append(name.lower())
        if not clauses:
            return []
        return self._fetchall(
            """
            SELECT m.id AS match_id, m.event_name, m.region, m.taxonomy, m.scheduled_at,
                   m.series1, m.series2, m.team1_id, m.team1_name, m.team1_short,
                   m.team2_id, m.team2_name, m.team2_short, m.winner_team_id, m.status,
                   m.series_duration_seconds,
                   g.game_number, g.map_name, g.team1_score, g.team2_score,
                   g.winner_team_id AS map_winner_team_id, g.duration_seconds AS map_duration_seconds,
                   p.player_id, p.name AS player_name, p.team_id AS player_team_id,
                   p.team_name, p.agent, p.kills, p.deaths, p.assists, p.headshots,
                   p.damage_dealt, p.damage_taken, p.first_kill, p.rounds_played, p.net_worth
            FROM player_stats p
            JOIN games g ON g.match_id = p.match_id AND g.game_number = p.game_number
            JOIN matches m ON m.id = p.match_id
            WHERE m.status = 'finished' AND (""" + " OR ".join(clauses) + ")"
            " ORDER BY m.scheduled_at ASC, g.game_number ASC",
            params,
        )

    def stats_rows_for_matches(self, match_ids: list[str]) -> list[dict[str, Any]]:
        if not match_ids:
            return []
        result: list[dict[str, Any]] = []
        for i in range(0, len(match_ids), 400):
            chunk = [str(x) for x in match_ids[i:i + 400]]
            marks = ",".join("?" for _ in chunk)
            result.extend(self._fetchall(
                f"""
                SELECT m.id AS match_id, m.event_name, m.region, m.taxonomy, m.scheduled_at,
                       m.series1, m.series2, m.team1_id, m.team1_name, m.team1_short,
                       m.team2_id, m.team2_name, m.team2_short, m.winner_team_id, m.status,
                       g.game_number, g.map_name, g.team1_score, g.team2_score,
                       g.winner_team_id AS map_winner_team_id,
                       p.player_id, p.name AS player_name, p.team_id AS player_team_id,
                       p.team_name, p.agent, p.kills, p.deaths, p.assists, p.headshots,
                       p.damage_dealt, p.damage_taken, p.first_kill, p.rounds_played, p.net_worth
                FROM player_stats p
                JOIN games g ON g.match_id = p.match_id AND g.game_number = p.game_number
                JOIN matches m ON m.id = p.match_id
                WHERE m.status = 'finished' AND m.id IN ({marks})
                ORDER BY m.scheduled_at ASC, g.game_number ASC
                """,
                chunk,
            ))
        return result

    def event_matches(self, name: str, limit: int | None = None) -> list[dict[str, Any]]:
        q = f"%{(name or '').lower()}%"
        sql = (
            "SELECT * FROM matches WHERE lower(event_name) LIKE ? OR lower(tournament_name) LIKE ? "
            "ORDER BY scheduled_at DESC"
        )
        params: list[Any] = [q, q]
        if limit:
            sql += " LIMIT ?"
            params.append(limit)
        return self._fetchall(sql, params)

    def search_matches(self, query: str, limit: int = 6) -> list[dict[str, Any]]:
        q = f"%{(query or '').lower()}%"
        return self._fetchall(
            "SELECT * FROM matches WHERE lower(id) LIKE ? OR lower(team1_name) LIKE ? OR lower(team2_name) LIKE ? "
            "OR lower(event_name) LIKE ? ORDER BY scheduled_at DESC LIMIT ?",
            (q, q, q, q, limit),
        )

    def aggregate_players_sql(
        self,
        *,
        region: str | None = None,
        map_name: str | None = None,
        agent: str | None = None,
        event_like: str | None = None,
        team_like: str | None = None,
        since_iso: str | None = None,
    ) -> list[dict[str, Any]]:
        """Aggregate player statistics in SQLite (low memory for the free tier)."""
        where = ["m.status='finished'"]
        params: list[Any] = []
        if region and region not in ("All", "World"):
            where.append("m.region=?")
            params.append(region)
        if map_name and map_name != "All":
            where.append("lower(g.map_name)=?")
            params.append(map_name.lower())
        if agent and agent != "All":
            where.append("lower(COALESCE(p.agent,''))=?")
            params.append(agent.lower())
        if event_like and event_like != "All":
            where.append("lower(m.event_name) LIKE ?")
            params.append(f"%{event_like.lower()}%")
        if team_like and team_like != "All":
            where.append("lower(p.team_name) LIKE ?")
            params.append(f"%{team_like.lower()}%")
        if since_iso:
            where.append("m.scheduled_at >= ?")
            params.append(since_iso)
        sql = f"""
            SELECT p.player_id AS player_id, p.name AS player_name,
                   COUNT(DISTINCT p.team_name) AS team_count,
                   COUNT(DISTINCT p.match_id || ':' || p.game_number) AS maps,
                   COUNT(DISTINCT p.match_id) AS matches,
                   SUM(p.rounds_played) AS rounds, SUM(p.kills) AS kills,
                   SUM(p.deaths) AS deaths, SUM(p.assists) AS assists,
                   SUM(p.headshots) AS headshots, SUM(p.damage_dealt) AS damage,
                   SUM(CASE WHEN p.first_kill = 1 THEN 1 ELSE 0 END) AS first_kills,
                   (SELECT p2.name FROM player_stats p2
                      JOIN games g2 ON g2.match_id=p2.match_id AND g2.game_number=p2.game_number
                      JOIN matches m2 ON m2.id=p2.match_id
                     WHERE p2.player_id=p.player_id AND m2.status='finished'
                       AND (? IS NULL OR lower(g2.map_name)=?)
                       AND (? IS NULL OR lower(COALESCE(p2.agent,''))=?)
                     GROUP BY p2.team_name ORDER BY COUNT(*) DESC LIMIT 1) AS team
            FROM player_stats p
            JOIN games g ON g.match_id=p.match_id AND g.game_number=p.game_number
            JOIN matches m ON m.id=p.match_id
            WHERE {' AND '.join(where)}
            GROUP BY p.player_id
        """
        map_l = map_name.lower() if map_name and map_name != "All" else None
        agent_l = agent.lower() if agent and agent != "All" else None
        return self._fetchall(sql, [map_l, map_l, agent_l, agent_l, *params])

    def database_size_bytes(self) -> int:
        try:
            return int(self.path.stat().st_size)
        except OSError:
            return 0

    def db_page_stats(self) -> dict[str, Any]:
        pages = self._fetchone("PRAGMA page_count") or {}
        page_size = self._fetchone("PRAGMA page_size") or {}
        pc = int(pages.get("page_count") or list(pages.values())[0] or 0) if pages else 0
        ps = int(page_size.get("page_size") or list(page_size.values())[0] or 0) if page_size else 0
        return {"pages": pc, "page_size": ps, "bytes": pc * ps}
