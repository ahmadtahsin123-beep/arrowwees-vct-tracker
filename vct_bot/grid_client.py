from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import aiohttp

from .models import MatchRecord, SeriesState, iso, match_from_central_node, state_from_grid, utc_now
from .queries import (
    DISCOVER_SERIES_QUERY,
    PLAYER_BY_ID_QUERY,
    PLAYER_SEARCH_QUERY,
    SERIES_STATE_LEGACY_QUERY,
    SERIES_STATE_MID_QUERY,
    SERIES_STATE_QUERY,
    TEAM_BY_ID_QUERY,
    TEAM_ROSTER_QUERY,
    TEAM_SEARCH_QUERY,
    TITLES_QUERY,
    TOURNAMENT_BY_ID_QUERY,
    TOURNAMENT_DATE_QUERY,
    TOURNAMENT_SEARCH_QUERY,
    TOURNAMENT_SERIES_QUERY,
)

logger = logging.getLogger(__name__)

CENTRAL_URL = "https://api-op.grid.gg/central-data/graphql"
SERIES_URL = "https://api-op.grid.gg/live-data-feed/series-state/graphql"


class GridError(RuntimeError):
    pass


class GridAuthError(GridError):
    pass


@dataclass
class GridStatus:
    last_central_success: str | None = None
    last_series_success: str | None = None
    last_error: str | None = None
    central_requests: int = 0
    series_requests: int = 0
    last_http_status: int | None = None


class SpacingLimiter:
    """Simple spacing limiter. GRID OA allows 20 Central req/min and
    180 Series State req/min overall, 6 req/min per series."""

    def __init__(self) -> None:
        self._last: dict[str, float] = {}

    async def wait(self, bucket: str, min_interval: float) -> None:
        now = time.monotonic()
        last = self._last.get(bucket)
        if last is not None:
            wait_for = last + min_interval - now
            if wait_for > 0:
                await asyncio.sleep(wait_for)
        self._last[bucket] = time.monotonic()


class GridClient:
    def __init__(
        self,
        api_key: str,
        *,
        session: aiohttp.ClientSession | None = None,
        central_url: str = CENTRAL_URL,
        series_url: str = SERIES_URL,
        timeout_seconds: int = 25,
    ):
        if not api_key:
            raise ValueError("GRID_API_KEY is required")
        self._api_key = api_key
        self._session = session
        self._owns_session = session is None
        self.central_url = central_url
        self.series_url = series_url
        self.timeout = aiohttp.ClientTimeout(total=timeout_seconds)
        self.limiter = SpacingLimiter()
        self.status = GridStatus()
        self._title_cache: tuple[str, float] | None = None

    async def __aenter__(self) -> "GridClient":
        await self._ensure_session()
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.close()

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self.timeout)
            self._owns_session = True
        return self._session

    async def close(self) -> None:
        if self._session and self._owns_session and not self._session.closed:
            await self._session.close()

    async def _post(
        self,
        url: str,
        query: str,
        variables: dict[str, Any],
        *,
        bucket: str,
        min_interval: float,
    ) -> dict[str, Any]:
        session = await self._ensure_session()
        headers = {"x-api-key": self._api_key, "content-type": "application/json"}
        attempts = 4
        last_error: Exception | None = None
        for attempt in range(attempts):
            await self.limiter.wait(bucket, min_interval)
            try:
                async with session.post(url, json={"query": query, "variables": variables}, headers=headers, timeout=self.timeout) as resp:
                    self.status.last_http_status = resp.status
                    if resp.status in (401, 403):
                        self.status.last_error = f"GRID authentication failed (HTTP {resp.status})"
                        raise GridAuthError(self.status.last_error)
                    if resp.status == 429:
                        retry_after = resp.headers.get("Retry-After")
                        delay = 20.0
                        if retry_after:
                            try:
                                delay = max(float(retry_after), 2.0)
                            except ValueError:
                                pass
                        self.status.last_error = "GRID rate limit (HTTP 429); backing off"
                        logger.warning("GRID 429; sleeping %.1fs", delay)
                        await asyncio.sleep(min(delay, 60.0))
                        continue
                    if resp.status >= 500:
                        text = await resp.text()
                        last_error = GridError(f"GRID server error HTTP {resp.status}")
                        self.status.last_error = str(last_error)
                        logger.warning("GRID HTTP %s; retry %s", resp.status, attempt + 1)
                        await asyncio.sleep(min(2 ** attempt, 15))
                        continue
                    if resp.status >= 400:
                        text = await resp.text()
                        message = text[:400]
                        self.status.last_error = f"GRID HTTP {resp.status}: {message}"
                        raise GridError(self.status.last_error)
                    payload = await resp.json()
                    if payload.get("errors"):
                        errors = payload["errors"]
                        message = "; ".join(str(e.get("message", "GraphQL error")) for e in errors[:3])
                        self.status.last_error = f"GRID GraphQL error: {message}"
                        if "rate limit" in message.lower() and attempt < attempts - 1:
                            # GRID sometimes returns its rate limit as a GraphQL
                            # error (HTTP 200). Back off like a 429 and retry.
                            delay = min(15.0 * (attempt + 1), 45.0)
                            logger.warning("GRID GraphQL rate limit; sleeping %.1fs", delay)
                            await asyncio.sleep(delay)
                            continue
                        raise GridError(self.status.last_error)
            except GridAuthError:
                raise
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                last_error = GridError(f"GRID connection error: {type(exc).__name__}")
                self.status.last_error = str(last_error)
                logger.warning("GRID connection error (%s); retry %s", type(exc).__name__, attempt + 1)
                await asyncio.sleep(min(2 ** attempt, 15))
                continue
            if bucket == "central":
                self.status.central_requests += 1
                self.status.last_central_success = iso(utc_now())
            else:
                self.status.series_requests += 1
                self.status.last_series_success = iso(utc_now())
            self.status.last_error = None
            return payload
        raise last_error or GridError("GRID request failed after retries")

    async def get_titles(self) -> list[dict[str, Any]]:
        payload = await self._post(CENTRAL_URL, TITLES_QUERY, {}, bucket="central", min_interval=3.1)
        return list((payload.get("data") or {}).get("titles") or [])

    async def find_valorant_title_id(self) -> str:
        if self._title_cache and time.monotonic() - self._title_cache[1] < 86400:
            return self._title_cache[0]
        titles = await self.get_titles()
        for title in titles:
            combined = f"{title.get('name', '')} {title.get('nameShortened', '')}".lower()
            if "valorant" in combined:
                title_id = str(title["id"])
                self._title_cache = (title_id, time.monotonic())
                return title_id
        raise GridError("VALORANT title was not found in GRID titles response")

    async def discover_series_page(
        self,
        *,
        start: datetime,
        end: datetime,
        title_id: str,
        after: str | None = None,
    ) -> tuple[list[MatchRecord], dict[str, Any], list[str]]:
        """Fetch one page of series for a date range. Used by the history engine
        so it can save the cursor and resume after a restart."""
        payload = await self._post(
            CENTRAL_URL,
            DISCOVER_SERIES_QUERY,
            {
                "startGte": iso(start),
                "startLte": iso(end),
                "titleId": title_id,
                "after": after,
            },
            bucket="central",
            min_interval=3.1,
        )
        data = (payload.get("data") or {}).get("allSeries") or {}
        page_matches: list[MatchRecord] = []
        warnings: list[str] = []
        for edge in data.get("edges") or []:
            node = edge.get("node") or {}
            try:
                page_matches.append(match_from_central_node(node))
            except Exception as exc:
                warnings.append(f"series {node.get('id')}: {exc}")
        page_info = data.get("pageInfo") or {}
        return page_matches, {
            "has_next": bool(page_info.get("hasNextPage")),
            "end_cursor": page_info.get("endCursor"),
            "total_count": data.get("totalCount"),
        }, warnings

    async def discover_series(
        self,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        title_id: str | None = None,
        days: int = 60,
        max_pages: int = 60,
    ) -> tuple[list[MatchRecord], list[str]]:
        """Return VALORANT series candidates and non-fatal page warnings.

        Classification happens in the service so the allow/block lists stay
        editable without changing the query.
        """
        now = utc_now()
        start = start or now - timedelta(days=21)
        end = end or now + timedelta(days=days)
        title_id = title_id or await self.find_valorant_title_id()
        matches: list[MatchRecord] = []
        warnings: list[str] = []
        after: str | None = None
        for _ in range(max_pages):
            page, info, page_warnings = await self.discover_series_page(
                start=start, end=end, title_id=title_id, after=after
            )
            matches.extend(page)
            warnings.extend(page_warnings)
            if not info.get("has_next"):
                break
            after = info.get("end_cursor")
            if not after:
                break
        else:
            warnings.append("Central Data pagination stopped at max_pages")
        return matches, warnings

    # ---- on-demand profiles (cached by PlatformService) ------------------
    @staticmethod
    def _tournament_node(node: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": str(node.get("id") or ""),
            "name": str(node.get("name") or ""),
            "short_name": str(node.get("nameShortened") or ""),
            "start_date": node.get("startDate"),
            "end_date": node.get("endDate"),
            "prize_pool": (node.get("prizePool") or {}).get("amount"),
            "teams": [
                {"id": str(t.get("id") or ""), "name": str(t.get("name") or ""), "short": str(t.get("nameShortened") or "")}
                for t in (node.get("teams") or [])
            ],
            "children": [
                {"id": str(c.get("id") or ""), "name": str(c.get("name") or ""), "short": str(c.get("nameShortened") or "")}
                for c in (node.get("children") or [])
            ],
        }

    @staticmethod
    def _series_node(node: dict[str, Any]) -> dict[str, Any]:
        raw_teams = node.get("teams") or []

        def _team(entry: dict[str, Any] | None) -> dict[str, Any]:
            base = (entry or {}).get("baseInfo") or {}
            return {
                "id": str(base.get("id") or ""),
                "name": str(base.get("name") or "TBD"),
                "short": str(base.get("nameShortened") or ""),
                "logo": base.get("logoUrl"),
            }

        tournament = node.get("tournament") or {}
        fmt = node.get("format") or {}
        return {
            "id": str(node.get("id") or ""),
            "scheduled_at": node.get("startTimeScheduled"),
            "event_name": str(tournament.get("nameShortened") or tournament.get("name") or "VCT Event"),
            "tournament_name": str(tournament.get("name") or ""),
            "tournament_id": str(tournament.get("id") or ""),
            "format_short": str(fmt.get("nameShortened") or ""),
            "format_name": str(fmt.get("name") or ""),
            "team1": _team(raw_teams[0]) if len(raw_teams) > 0 else _team(None),
            "team2": _team(raw_teams[1]) if len(raw_teams) > 1 else _team(None),
        }

    async def search_teams(self, name: str, first: int = 10) -> list[dict[str, Any]]:
        title_id = await self.find_valorant_title_id()
        payload = await self._post(
            CENTRAL_URL, TEAM_SEARCH_QUERY,
            {"titleId": title_id, "name": name, "first": max(1, min(first, 50))},
            bucket="central", min_interval=3.1,
        )
        edges = (((payload.get("data") or {}).get("teams") or {}).get("edges") or [])
        return [dict(edge.get("node") or {}) for edge in edges]

    async def get_team(self, team_id: str) -> dict[str, Any] | None:
        payload = await self._post(
            CENTRAL_URL, TEAM_BY_ID_QUERY, {"id": str(team_id)}, bucket="central", min_interval=3.1
        )
        node = (payload.get("data") or {}).get("team")
        return dict(node) if node else None

    async def get_roster(self, team_id: str, first: int = 50) -> dict[str, Any]:
        title_id = await self.find_valorant_title_id()
        payload = await self._post(
            CENTRAL_URL, TEAM_ROSTER_QUERY,
            {"titleId": title_id, "teamId": str(team_id), "first": max(1, min(first, 50))},
            bucket="central", min_interval=3.1,
        )
        players = ((payload.get("data") or {}).get("players") or {})
        result = []
        for edge in players.get("edges") or []:
            node = edge.get("node") or {}
            team = node.get("team") or {}
            result.append({
                "id": str(node.get("id") or ""),
                "nickname": str(node.get("nickname") or "Unknown"),
                "team_id": str(team.get("id") or ""),
                "team_name": str(team.get("name") or ""),
                "roles": [str(r.get("name")) for r in (node.get("roles") or []) if r.get("name")],
            })
        return {"total": int(players.get("totalCount") or len(result)), "players": result}

    async def search_players(self, nickname: str, first: int = 10) -> list[dict[str, Any]]:
        title_id = await self.find_valorant_title_id()
        payload = await self._post(
            CENTRAL_URL, PLAYER_SEARCH_QUERY,
            {"titleId": title_id, "nickname": nickname, "first": max(1, min(first, 50))},
            bucket="central", min_interval=3.1,
        )
        edges = (((payload.get("data") or {}).get("players") or {}).get("edges") or [])
        result = []
        for edge in edges:
            node = edge.get("node") or {}
            team = node.get("team") or {}
            result.append({
                "id": str(node.get("id") or ""),
                "nickname": str(node.get("nickname") or "Unknown"),
                "team_id": str(team.get("id") or ""),
                "team_name": str(team.get("name") or ""),
                "team_short": str(team.get("nameShortened") or ""),
                "roles": [str(r.get("name")) for r in (node.get("roles") or []) if r.get("name")],
            })
        return result

    async def get_player(self, player_id: str) -> dict[str, Any] | None:
        payload = await self._post(
            CENTRAL_URL, PLAYER_BY_ID_QUERY, {"id": str(player_id)}, bucket="central", min_interval=3.1
        )
        node = (payload.get("data") or {}).get("player")
        if not node:
            return None
        team = node.get("team") or {}
        return {
            "id": str(node.get("id") or ""),
            "nickname": str(node.get("nickname") or "Unknown"),
            "team_id": str(team.get("id") or ""),
            "team_name": str(team.get("name") or ""),
            "team_short": str(team.get("nameShortened") or ""),
            "roles": [str(r.get("name")) for r in (node.get("roles") or []) if r.get("name")],
            "updated_at": node.get("updatedAt"),
        }

    async def search_tournaments(self, name: str, first: int = 30) -> list[dict[str, Any]]:
        title_id = await self.find_valorant_title_id()
        payload = await self._post(
            CENTRAL_URL, TOURNAMENT_SEARCH_QUERY,
            {"titleId": title_id, "name": name, "first": max(1, min(first, 50))},
            bucket="central", min_interval=3.1,
        )
        edges = (((payload.get("data") or {}).get("tournaments") or {}).get("edges") or [])
        return [self._tournament_node(edge.get("node") or {}) for edge in edges]

    async def list_tournaments(self, start_gte: str, first: int = 50) -> list[dict[str, Any]]:
        """List VALORANT tournaments starting on/after a date (YYYY-MM-DD)."""
        title_id = await self.find_valorant_title_id()
        payload = await self._post(
            CENTRAL_URL, TOURNAMENT_DATE_QUERY,
            {"titleId": title_id, "startGte": start_gte, "first": max(1, min(first, 50))},
            bucket="central", min_interval=3.1,
        )
        edges = (((payload.get("data") or {}).get("tournaments") or {}).get("edges") or [])
        return [self._tournament_node(edge.get("node") or {}) for edge in edges]

    async def get_tournament(self, tournament_id: str) -> dict[str, Any] | None:
        payload = await self._post(
            CENTRAL_URL, TOURNAMENT_BY_ID_QUERY, {"id": str(tournament_id)}, bucket="central", min_interval=3.1
        )
        node = (payload.get("data") or {}).get("tournament")
        return self._tournament_node(node) if node else None

    async def get_tournament_series(
        self,
        tournament_name: str,
        start_gte: str,
        start_lte: str,
        first: int = 50,
    ) -> list[dict[str, Any]]:
        """List series for tournaments whose name contains `tournament_name`."""
        title_id = await self.find_valorant_title_id()
        if not tournament_name:
            return []
        payload = await self._post(
            CENTRAL_URL, TOURNAMENT_SERIES_QUERY,
            {
                "titleId": title_id, "name": tournament_name,
                "startGte": start_gte, "startLte": start_lte,
                "first": max(1, min(first, 50)),
            },
            bucket="central", min_interval=3.1,
        )
        edges = (((payload.get("data") or {}).get("allSeries") or {}).get("edges") or [])
        return [self._series_node(edge.get("node") or {}) for edge in edges]

    async def get_series_state(
        self,
        series_id: str,
        *,
        scheduled_at: datetime | None = None,
    ) -> SeriesState:
        """Fetch Series State with fallbacks for older GRID data versions.

        GRID keeps old series on the data version of their time. Fields added
        later (for example forfeited/duration in 3.48 or headshots in 3.29)
        return "Requested field is only available from version X". We pick a
        query by the series date first (one request in normal cases) and fall
        back to smaller queries when GRID still reports a version error.
        """
        year = scheduled_at.year if scheduled_at else utc_now().year
        if year <= 2024:
            variants = [("legacy", SERIES_STATE_LEGACY_QUERY), ("mid", SERIES_STATE_MID_QUERY), ("full", SERIES_STATE_QUERY)]
        elif year == 2025:
            variants = [("mid", SERIES_STATE_MID_QUERY), ("legacy", SERIES_STATE_LEGACY_QUERY), ("full", SERIES_STATE_QUERY)]
        else:
            variants = [("full", SERIES_STATE_QUERY), ("mid", SERIES_STATE_MID_QUERY), ("legacy", SERIES_STATE_LEGACY_QUERY)]
        last_error: Exception | None = None
        for _name, query in variants:
            try:
                payload = await self._post(
                    SERIES_URL,
                    query,
                    {"id": str(series_id)},
                    bucket=f"series:{series_id}",
                    min_interval=10.1,
                )
                await self.limiter.wait("series-all", 0.4)
                return state_from_grid(payload, str(series_id))
            except GridAuthError:
                raise
            except GridError as exc:
                last_error = exc
                if "only available from version" in str(exc).lower():
                    continue
                raise
        raise last_error or GridError("GRID Series State unavailable")
