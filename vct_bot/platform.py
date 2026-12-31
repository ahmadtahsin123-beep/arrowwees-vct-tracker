"""Platform data layer: shared cache, on-demand GRID profiles and dashboard data.

All GRID requests made here are cached in the SQLite `cache_entries` table
with bounded TTLs so that Discord button clicks do not cause repeated API
calls. Every panel falls back to stored data when GRID is unavailable.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable

from . import analytics, intelligence
from .competitions import CompetitionFilter, clean_event_name
from .config import Settings
from .database import Database
from .ingestion import HistoryBackfill
from .models import parse_dt, utc_now

logger = logging.getLogger(__name__)

TEAM_SEARCH_TTL = 3600
PLAYER_SEARCH_TTL = 3600
PROFILE_TTL = 3600
EVENT_SEARCH_TTL = 3600
EVENT_SERIES_TTL = 600
UPCOMING_EVENTS_TTL = 900
ROSTER_TTL = 3600


def base_event_name(name: str | None) -> str:
    text = clean_event_name(name, name)
    text = re.sub(r"\s*\([^)]*\)\s*$", "", text).strip()
    return text or "VCT Event"


def clean_lookup_query(query: str | None) -> str:
    """Strip accidental slash-command option prefixes like 'name:Jamppi'."""
    text = (query or "").strip()
    return re.sub(r"^(?:name|team|player|event)\s*:\s*", "", text, flags=re.IGNORECASE).strip()


def _parse_iso_day(value: str | None) -> datetime | None:
    raw = (value or "").strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def event_match_key(name: str | None) -> str:
    """Normalise an event name for matching: punctuation-insensitive base name."""
    return re.sub(r"[^a-z0-9]+", " ", base_event_name(name).lower()).strip()


_EVENT_GENERIC_WORDS = {
    "vct", "valorant", "champions", "tour", "kickoff", "cup", "masters", "stage",
    "season", "open", "qualifier", "playoffs", "groups", "the", "and", "2026", "2027", "2028",
}


class PlatformService:
    def __init__(self, db: Database, grid: Any, settings: Settings, competition_filter: CompetitionFilter):
        self.db = db
        self.grid = grid
        self.settings = settings
        self.filter = competition_filter
        self.backfill = HistoryBackfill(db, grid, settings, competition_filter)

    # ---- cache helper -----------------------------------------------------
    def _bump(self, counter: str) -> None:
        try:
            value = int(self.db.get_setting(f"counter_{counter}") or 0) + 1
            self.db.set_setting(f"counter_{counter}", value)
        except Exception:
            pass

    async def _cached(self, key: str, ttl: int, loader: Callable[[], Awaitable[Any]]) -> Any | None:
        cached = self.db.cache_get(key)
        if cached is not None:
            self._bump("cache_hits")
            return cached
        self._bump("cache_misses")
        if self.grid is None:
            return None
        try:
            value = await loader()
        except Exception as exc:  # never crash a panel on a GRID error
            logger.warning("GRID profile fetch failed for %s: %s", key, exc)
            return None
        if value is not None and value != [] and value != {}:
            self.db.cache_set(key, value, ttl)
        return value

    # ---- teams ------------------------------------------------------------
    async def search_teams(self, query: str) -> list[dict[str, Any]]:
        q = clean_lookup_query(query)
        if not q:
            return []
        local_names = [n for n in self.db.distinct_team_names() if q.lower() in n.lower()][:8]
        results: dict[str, dict[str, Any]] = {}
        for name in local_names:
            results[name.lower()] = {"id": "", "name": name, "short": "", "logo": None, "source": "stored"}
        remote = None
        if self.grid is not None:
            remote = await self._cached(
                f"grid:teams:search:{q.lower()}", TEAM_SEARCH_TTL,
                lambda: self.grid.search_teams(q, 10),
            )
        for item in remote or []:
            name = str(item.get("name") or "")
            if not name:
                continue
            key = name.lower()
            results[key] = {
                "id": str(item.get("id") or ""),
                "name": name,
                "short": str(item.get("nameShortened") or ""),
                "logo": item.get("logoUrl"),
                "source": "GRID",
            }
        # Prefer exact/prefix matches first.
        ql = q.lower()
        return sorted(
            results.values(),
            key=lambda t: (0 if t["name"].lower() == ql else (1 if t["name"].lower().startswith(ql) else 2), t["name"].lower()),
        )[:10]

    async def _resolve_grid_team(self, query: str, team_id: str | None = None) -> dict[str, Any] | None:
        if self.grid is None:
            return None
        if team_id:
            return await self._cached(
                f"grid:team:{team_id}", PROFILE_TTL, lambda: self.grid.get_team(team_id)
            )
        candidates = await self._cached(
            f"grid:teams:search:{query.lower()}", TEAM_SEARCH_TTL,
            lambda: self.grid.search_teams(query, 10),
        )
        if not candidates:
            return None
        ql = query.lower()
        exact = next(
            (c for c in candidates if ql in (str(c.get("name") or "").lower(), str(c.get("nameShortened") or "").lower())),
            None,
        )
        return exact or candidates[0]

    async def get_team_data(
        self, query: str, team_id: str | None = None, *,
        period: str = "all", event: str | None = None, region: str | None = None, opponent: str | None = None,
    ) -> dict[str, Any] | None:
        query = clean_lookup_query(query)
        grid_team = await self._resolve_grid_team(query, team_id) if self.grid is not None else None
        resolved_id = team_id or (str(grid_team.get("id")) if grid_team and grid_team.get("id") else None)
        profile = analytics.team_profile(
            self.db, query, resolved_id, period=period, event=event, region=region, opponent=opponent
        )
        if profile is None and grid_team:
            name = str(grid_team.get("name") or query)
            profile = {
                "id": str(grid_team.get("id") or ""),
                "name": name,
                "short": str(grid_team.get("nameShortened") or ""),
                "logo": grid_team.get("logoUrl"),
                "region": "Unknown",
                "played": 0, "wins": 0, "losses": 0, "win_rate": None,
                "form": [], "map_stats": {}, "events": {}, "players": [],
                "recent": [], "upcoming": [], "rank": None, "rating": None,
                "rating_total_teams": 0,
                "no_stored_matches": True,
            }
        elif profile is not None and grid_team:
            if not profile.get("logo"):
                profile["logo"] = grid_team.get("logoUrl")
            if not profile.get("short"):
                profile["short"] = str(grid_team.get("nameShortened") or "")
            if not profile.get("id"):
                profile["id"] = str(grid_team.get("id") or "")
        if profile is None:
            return None
        profile["form_timeline"] = intelligence.team_form(
            self.db, str(profile.get("id") or ""), str(profile.get("name") or query)
        )
        profile["sample_note"] = self.sample_note()
        return profile

    def sample_note(self) -> str:
        """Compact historical data coverage label built from real DB values."""
        c = self.backfill.coverage_summary()
        start = c.get("period_start") or "—"
        end = c.get("period_end") or "—"
        last = c.get("last_sync")
        last_txt = str(last)[:16].replace("T", " ") if last else "not yet"
        complete = bool(c.get("complete"))
        title = "CAREER DATA COVERAGE" if complete and c.get("done") else "HISTORICAL DATA COVERAGE (INCOMPLETE)"
        base = (
            f"**{title}** — GRID VALORANT HISTORY\n"
            f"Period: {start} → {end} · Matches: {c['matches']} · Maps: {c['maps']} · "
            f"Player appearances: {c['player_appearances']} · Series State coverage: {c['coverage_percent']}% · "
            f"All series processed: {c.get('processed_percent', c['coverage_percent'])}% · "
            f"Last synchronized: {last_txt} UTC"
        )
        if not complete:
            base += (
                f"\nHistorical data currently incomplete — {c['coverage_percent']}% stored; "
                f"{c.get('queued', 0)} queued, {c.get('failed', 0)} to retry."
            )
        elif c.get("unsupported"):
            base += (
                f"\nEvery discovered series is processed. GRID Open Access has no usable "
                f"series state for {c['unsupported']} series, so their maps and player rows are not in the totals."
            )
        return base

    async def get_roster(self, team_id: str | None) -> dict[str, Any]:
        if self.grid is None:
            return {"available": False, "reason": "GRID is not configured.", "players": []}
        if not team_id:
            return {"available": False, "reason": "The GRID team ID is not known for this team.", "players": []}
        data = await self._cached(
            f"grid:roster:{team_id}", ROSTER_TTL, lambda: self.grid.get_roster(team_id, 50)
        )
        if data is None:
            return {"available": False, "reason": "GRID roster data is unavailable right now.", "players": []}
        return {
            "available": True,
            "total": data.get("total", len(data.get("players") or [])),
            "players": data.get("players") or [],
            "source": "GRID Central Data player-team links",
        }

    # ---- players ----------------------------------------------------------
    async def search_players(self, query: str) -> list[dict[str, Any]]:
        q = clean_lookup_query(query)
        if not q:
            return []
        results: dict[str, dict[str, Any]] = {}
        for name in [n for n in self.db.distinct_player_names() if q.lower() in n.lower()][:8]:
            results[name.lower()] = {"id": "", "name": name, "team": "", "source": "stored"}
        if self.grid is not None:
            remote = await self._cached(
                f"grid:players:search:v2:{q.lower()}", PLAYER_SEARCH_TTL,
                lambda: self.grid.search_players(q, 10),
            )
            for item in remote or []:
                name = str(item.get("nickname") or "")
                if not name:
                    continue
                results[name.lower()] = {
                    "id": str(item.get("id") or ""),
                    "name": name,
                    "team": str(item.get("team_name") or ""),
                    "source": "GRID",
                }
        ql = q.lower()
        return sorted(
            results.values(),
            key=lambda p: (0 if p["name"].lower() == ql else (1 if p["name"].lower().startswith(ql) else 2), p["name"].lower()),
        )[:10]

    async def get_player_data(
        self, query: str, player_id: str | None = None, *,
        period: str = "all", event: str | None = None, region: str | None = None,
        team: str | None = None, agent: str | None = None, recent_limit: int | None = 10,
    ) -> dict[str, Any] | None:
        query = clean_lookup_query(query)
        profile = analytics.player_profile(
            self.db, query, player_id, period=period, event=event, region=region,
            team=team, agent=agent, recent_limit=recent_limit,
        )
        resolved_id = player_id or (profile.get("id") if profile else None)
        grid_player = None
        if self.grid is not None:
            if resolved_id:
                grid_player = await self._cached(
                    f"grid:player:{resolved_id}", PROFILE_TTL, lambda: self.grid.get_player(str(resolved_id))
                )
            if grid_player is None and query:
                candidates = await self._cached(
                    f"grid:players:search:v2:{query.lower()}", PLAYER_SEARCH_TTL,
                    lambda: self.grid.search_players(query, 10),
                )
                if candidates:
                    ql = query.lower()
                    pick = next((c for c in candidates if str(c.get("nickname") or "").lower() == ql), candidates[0])
                    if pick.get("id"):
                        resolved_id = str(pick.get("id"))
                        grid_player = await self._cached(
                            f"grid:player:{resolved_id}", PROFILE_TTL,
                            lambda pid=str(resolved_id): self.grid.get_player(pid),
                        )
                        if grid_player is None:
                            grid_player = pick
        if profile is None and grid_player:
            profile = {
                "id": str(grid_player.get("id") or resolved_id or ""),
                "name": str(grid_player.get("nickname") or query),
                "team": str(grid_player.get("team_name") or "Unknown"),
                "metrics": {
                    "maps": 0, "matches": 0, "rounds": 0, "kills": 0, "deaths": 0, "assists": 0,
                    "headshots": 0, "damage": 0, "damage_taken": 0, "first_kills": 0,
                    "kd": None, "adr": None, "kpr": None, "apr": None, "fk_per_map": None,
                    "hs_per_map": None, "top_agent": "—", "team": str(grid_player.get("team_name") or "Unknown"),
                },
                "metrics_by_agent": {}, "recent": [], "maps": [], "agents": [],
                "career_teams": [], "events": [], "events_unique": [], "agent_rows": [],
                "no_stored_matches": True,
            }
        if profile is None:
            return None
        profile["grid"] = grid_player
        if grid_player and not profile.get("id"):
            profile["id"] = str(grid_player.get("id") or "")
        if grid_player and grid_player.get("team_name"):
            profile["current_team"] = str(grid_player.get("team_name"))
            profile["current_team_id"] = str(grid_player.get("team_id") or "")
        else:
            profile["current_team"] = profile.get("team") or "Unknown"
            profile["current_team_id"] = ""
        profile["insights"] = intelligence.player_form(self.db, str(profile.get("id") or "")) if profile.get("id") else None
        profile["sample_note"] = self.sample_note()
        return profile

    # ---- events -----------------------------------------------------------
    def _pick_tournament(self, candidates: list[dict[str, Any]], wanted: str) -> dict[str, Any] | None:
        if not candidates:
            return None
        wanted_key = event_match_key(wanted)
        wanted_raw = (wanted or "").lower()

        def score(node: dict[str, Any]) -> tuple[int, int, int]:
            raw = str(node.get("name") or "").lower()
            key = event_match_key(node.get("name"))
            exact_base = 0 if key == wanted_key else (1 if wanted_key and (wanted_key in key or key in wanted_key) else 2)
            has_paren = 0 if "(" not in raw else 1
            exact_raw = 0 if raw == wanted_raw else 1
            return (exact_base, has_paren, exact_raw)

        ranked = sorted(candidates, key=score)
        best = ranked[0]
        return best if score(best)[0] < 2 else None

    async def _recent_future_tournaments(self) -> list[dict[str, Any]]:
        if self.grid is None:
            return []
        start_gte = (utc_now() - timedelta(days=90)).date().isoformat()
        data = await self._cached(
            "grid:events:list:v2", UPCOMING_EVENTS_TTL,
            lambda: self.grid.list_tournaments(start_gte, 50),
        )
        return list(data or [])

    async def _search_event_candidates(self, name: str) -> list[dict[str, Any]]:
        if self.grid is None:
            return []
        key = event_match_key(name)
        # Recent and future events from the date-filtered tournament list (reliable order).
        recent = [
            t for t in await self._recent_future_tournaments()
            if key and (event_match_key(t.get("name")) == key
                        or key in event_match_key(t.get("name"))
                        or event_match_key(t.get("name")) in key)
        ]
        if recent:
            return recent
        term = base_event_name(name)
        candidates = await self._cached(
            f"grid:events:search:{term.lower()}", EVENT_SEARCH_TTL,
            lambda: self.grid.search_tournaments(term, 30),
        )
        if candidates:
            return list(candidates)
        # GRID names often contain punctuation not present in stored short names
        # (for example "VCT Americas - Kickoff" vs "VCT Americas Kickoff").
        tokens = [w for w in event_match_key(name).split() if len(w) > 2 and w not in _EVENT_GENERIC_WORDS]
        for token in sorted(tokens, key=len, reverse=True)[:2]:
            found = await self._cached(
                f"grid:events:search:{token}", EVENT_SEARCH_TTL,
                lambda token=token: self.grid.search_tournaments(token, 30),
            )
            if found:
                return list(found)
        return []

    async def _event_series(self, tournament: dict[str, Any], base: dict[str, Any]) -> list[dict[str, Any]]:
        if self.grid is None or not tournament.get("name"):
            return []
        name = str(tournament.get("name") or "")
        start_raw = tournament.get("start_date") or base.get("start")
        end_raw = tournament.get("end_date") or base.get("end")
        now = utc_now()
        start_dt = parse_dt(start_raw) if start_raw else None
        end_dt = parse_dt(end_raw) if end_raw else None
        start_gte = ((start_dt or (now - timedelta(days=45))) - timedelta(days=1)).isoformat()
        start_lte = ((end_dt or (now + timedelta(days=120))) + timedelta(days=2)).isoformat()
        data = await self._cached(
            f"grid:event:series:{event_match_key(name)}:{start_gte[:10]}:{start_lte[:10]}", EVENT_SERIES_TTL,
            lambda: self.grid.get_tournament_series(name, start_gte, start_lte, 50),
        )
        return list(data or [])

    async def get_event_data(self, query: str) -> dict[str, Any] | None:
        query = clean_lookup_query(query)
        if not query:
            return None
        overview = analytics.event_overview(self.db, query)
        search_name = overview["name"] if overview and overview.get("stored") else query
        candidates = await self._search_event_candidates(search_name)
        tournament = self._pick_tournament(candidates, search_name)
        if tournament is None and query.lower() != search_name.lower():
            tournament = self._pick_tournament(await self._search_event_candidates(query), query)

        if overview is None and tournament is None:
            return None

        base = overview or {
            "name": base_event_name(tournament.get("name")) if tournament else query,
            "query": query, "rows": [], "upcoming": [], "live": [], "finished": [],
            "standings": [], "teams": [], "top_players": [], "regions": {},
            "start": None, "end": None, "status": "Scheduled", "stored": False,
        }
        if tournament:
            if tournament.get("start_date") and not base.get("start"):
                base["start"] = tournament["start_date"]
            if tournament.get("end_date") and not base.get("end"):
                base["end"] = tournament["end_date"]
            base["prize_pool"] = tournament.get("prize_pool")
            region_cls = self.filter.classify(tournament.get("name") or base["name"], "VALORANT")
            base["region"] = region_cls.region if region_cls.approved and region_cls.region != "Unknown" else (
                next(iter(base.get("regions", {})), "Unknown")
            )
            base["taxonomy"] = region_cls.taxonomy if region_cls.approved else "VCT"
            if tournament.get("teams"):
                base["tournament_teams"] = tournament.get("teams")
        base["tournament"] = tournament
        base["tournament_base_name"] = base_event_name(tournament.get("name")) if tournament else base["name"]

        series = await self._event_series(tournament, base) if tournament else []
        stored_ids = {str(r["id"]) for r in base.get("rows", [])}
        grid_schedule = []
        now = utc_now()
        for item in series:
            if str(item.get("id") or "") in stored_ids:
                continue
            scheduled = parse_dt(item.get("scheduled_at"))
            if scheduled and scheduled < now - timedelta(hours=6):
                continue
            grid_schedule.append(item)
        base["grid_schedule"] = grid_schedule
        base["schedule"] = sorted(
            [
                {
                    "id": r["id"], "scheduled_at": r.get("scheduled_at"),
                    "team1_name": r.get("team1_name"), "team2_name": r.get("team2_name"),
                    "format_short": r.get("format_short"), "status": r.get("status"),
                    "event_name": r.get("event_name"),
                }
                for r in base.get("upcoming", []) + base.get("live", [])
            ] + [
                {
                    "id": g.get("id"), "scheduled_at": g.get("scheduled_at"),
                    "team1_name": (g.get("team1") or {}).get("name"),
                    "team2_name": (g.get("team2") or {}).get("name"),
                    "format_short": g.get("format_short"), "status": "upcoming",
                    "event_name": g.get("event_name"),
                }
                for g in grid_schedule
            ],
            key=lambda e: str(e.get("scheduled_at") or ""),
        )
        region = base.get("region") or "Unknown"
        base["region"] = region
        return base

    async def upcoming_events(self) -> list[dict[str, Any]]:
        now = utc_now()
        stored: dict[str, dict[str, Any]] = {}
        stored_rows = self.db.list_match_rows(statuses=("live",), limit=100) + self.db.list_upcoming_rows(
            since=now - timedelta(hours=2), limit=400
        )
        for row in stored_rows:
            key = event_match_key(row.get("event_name"))
            entry = stored.get(key)
            if entry is None:
                stored[key] = {
                    "name": base_event_name(row.get("event_name")),
                    "start_date": str(row.get("scheduled_at") or "")[:10],
                    "end_date": str(row.get("scheduled_at") or "")[:10],
                    "region": row.get("region") or "Unknown",
                    "taxonomy": row.get("taxonomy") or "Other",
                    "status": "Live now" if row.get("status") == "live" else "Upcoming",
                    "matches": 1,
                    "source": "stored",
                }
            else:
                entry["matches"] += 1
                when = str(row.get("scheduled_at") or "")[:10]
                if when:
                    entry["start_date"] = min(filter(None, [entry.get("start_date"), when]))
                    entry["end_date"] = max(filter(None, [entry.get("end_date"), when]))
                if row.get("status") == "live":
                    entry["status"] = "Live now"

        remote = await self._recent_future_tournaments()

        today = now.date().isoformat()
        merged: dict[str, dict[str, Any]] = dict(stored)
        for node in remote or []:
            name = str(node.get("name") or "")
            if not name:
                continue
            cls = self.filter.classify(name, "VALORANT")
            if not cls.approved:
                continue
            base_name = base_event_name(name)
            key = event_match_key(name)
            start = node.get("start_date")
            end = node.get("end_date")
            if end and str(end) < today:
                continue
            if not start and not end:
                continue
            # Prefer the parent tournament row (no stage parentheses) for metadata.
            existing = merged.get(key)
            candidate = {
                "name": base_name,
                "start_date": start,
                "end_date": end,
                "region": cls.region if cls.region != "Unknown" else (existing or {}).get("region", "Unknown"),
                "taxonomy": cls.taxonomy,
                "status": "Ongoing" if (start and str(start) <= today and (not end or str(end) >= today)) else "Upcoming",
                "matches": (existing or {}).get("matches", 0),
                "source": "GRID",
                "tournament_id": node.get("id"),
                "prize_pool": node.get("prize_pool"),
            }
            if existing is None or ("(" not in name and "(" in str(existing.get("raw_name") or "")):
                merged[key] = candidate
        today = now.date().isoformat()
        events = [
            e for e in merged.values()
            if not (e.get("end_date") and str(e.get("end_date")) < today)
        ]
        for event in events:
            start = str(event.get("start_date") or "")
            end = str(event.get("end_date") or "")
            if start and start <= today and (not end or end >= today):
                if event.get("status") not in ("Live now",):
                    event["status"] = "Ongoing"
        events.sort(key=lambda e: (str(e.get("start_date") or "9999"), str(e.get("name") or "")))
        return events[:24]

    # ---- rankings / stats / search ---------------------------------------
    def rankings(self, region: str = "World", limit: int = 15) -> dict[str, Any]:
        return analytics.compute_power_rankings(self.db, region, limit)

    def stats(self, **filters: Any) -> dict[str, Any]:
        filters.setdefault("min_maps", self.settings.stats_min_maps)
        result = analytics.stats_explorer(self.db, **filters)
        result["sample_note"] = self.sample_note()
        return result

    def filter_options(self) -> dict[str, list[str]]:
        return analytics.filter_options(self.db)

    async def search(self, query: str) -> dict[str, Any]:
        local = analytics.search_local(self.db, query, 6)
        merged_teams = {name.lower(): {"name": name, "id": "", "source": "stored"} for name in local["teams"]}
        merged_players = {name.lower(): {"name": name, "id": "", "team": "", "source": "stored"} for name in local["players"]}
        for item in await self.search_teams(query):
            merged_teams.setdefault(item["name"].lower(), item)
        for item in await self.search_players(query):
            merged_players.setdefault(item["name"].lower(), item)
        return {
            "query": query,
            "teams": list(merged_teams.values())[:8],
            "players": list(merged_players.values())[:8],
            "events": [{"name": name, "id": "", "source": "stored"} for name in local["events"]],
            "matches": local["matches"],
            "maps": local.get("maps") or [],
            "regions": local.get("regions") or [],
        }

    # ---- dashboard --------------------------------------------------------
    async def dashboard_data(self) -> dict[str, Any]:
        events = await self.upcoming_events()
        last_update = None
        try:
            run = self.db.last_ingest_run("discovery")
            if run and run.get("ok"):
                last_update = run.get("finished_at")
            if not last_update:
                row = self.db._fetchone(
                    "SELECT MAX(data_updated_at) AS t FROM matches WHERE data_updated_at IS NOT NULL"
                )
                last_update = row.get("t") if row else None
        except Exception:
            last_update = None
        return {
            "live": self.db.list_match_rows(statuses=("live",), limit=5),
            "upcoming": self.db.list_upcoming_rows(limit=200),
            "results": self.db.recent_results(limit=8),
            "events": events,
            "now": utc_now(),
            "last_update": last_update,
            "data_delay_minutes": self.settings.data_delay_minutes,
        }
