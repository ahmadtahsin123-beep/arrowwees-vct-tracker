from __future__ import annotations

import copy
import json
import tempfile
import unittest
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from vct_bot import analytics, panels
from vct_bot.competitions import CompetitionFilter
from vct_bot.config import Settings
from vct_bot.database import Database
from vct_bot.grid_client import GridStatus
from vct_bot.models import iso, match_from_central_node, state_from_grid, utc_now
from vct_bot.platform import PlatformService, base_event_name, event_match_key
from vct_bot.render import render_scorecard
from vct_bot.service import VCTService

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_fixture(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def utc(y, m, d, hh=0, mm=0, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=timezone.utc)


class FakeGrid:
    def __init__(self):
        self.status = GridStatus()
        self.calls: Counter[str] = Counter()
        self.nodes = copy.deepcopy(load_fixture("central_series.json")["series"])
        self.states = {
            "9001": copy.deepcopy(load_fixture("series_state_final.json")),
        }
        self.teams = [
            {"id": "101", "name": "Team Alpha", "nameShortened": "ALP", "logoUrl": "https://cdn.example/alpha.png",
             "colorPrimary": "#ffffff", "colorSecondary": "#000000", "updatedAt": "2027-01-01T00:00:00Z"},
        ]
        self.players = [
            {"id": "p1", "nickname": "Player One", "team_id": "101", "team_name": "Team Alpha", "team_short": "ALP", "roles": []},
        ]
        self.roster = {
            "total": 2,
            "players": [
                {"id": "p1", "nickname": "Player One", "team_id": "101", "team_name": "Team Alpha", "roles": []},
                {"id": "p2", "nickname": "Player Two", "team_id": "101", "team_name": "Team Alpha", "roles": []},
            ],
        }
        self.tournaments = [
            {"id": "838446", "name": "VCT Americas - Kickoff", "short_name": "Kickoff",
             "start_date": "2027-01-14", "end_date": "2027-02-08", "prize_pool": 0.0,
             "teams": [{"id": "101", "name": "Team Alpha", "short": "ALP"}],
             "children": [{"id": "838447", "name": "VCT Americas - Kickoff (Knockouts: Knockouts)", "short": "Knockouts"}]},
            {"id": "838447", "name": "VCT Americas - Kickoff (Knockouts: Knockouts)", "short_name": "Knockouts",
             "start_date": "2027-01-14", "end_date": "2027-02-08", "prize_pool": 0.0,
             "teams": [], "children": []},
            {"id": "900001", "name": "Europe - Europe Open Qualifier 1", "short_name": "Open Qualifier 1",
             "start_date": "2027-01-14", "end_date": "2027-01-17", "prize_pool": 0.0, "teams": [], "children": []},
            {"id": "900002", "name": "Masters Old Event 2020", "short_name": "Old",
             "start_date": "2020-01-01", "end_date": "2020-01-10", "prize_pool": 0.0, "teams": [], "children": []},
        ]
        self.tournament_series = [
            {"id": "990001", "scheduled_at": "2027-01-20T18:00:00Z", "event_name": "Knockouts",
             "tournament_name": "VCT Americas - Kickoff (Knockouts: Knockouts)", "tournament_id": "838447",
             "format_short": "Bo3", "format_name": "Best of 3",
             "team1": {"id": "101", "name": "Team Alpha", "short": "ALP", "logo": None},
             "team2": {"id": "102", "name": "Team Bravo", "short": "BRV", "logo": None}},
        ]

    async def find_valorant_title_id(self):
        return "6"

    async def discover_series(self, **kwargs):
        self.calls["discover_series"] += 1
        return [match_from_central_node(n) for n in self.nodes], []

    async def discover_series_page(self, *, start=None, end=None, title_id=None, after=None):
        self.calls["discover_series_page"] += 1
        out = []
        for n in self.nodes:
            ts = n["startTimeScheduled"]
            if start is not None and ts < start.isoformat():
                continue
            if end is not None and ts >= end.isoformat():
                continue
            out.append(match_from_central_node(n))
        return out, {"has_next": False, "end_cursor": None, "total_count": len(out)}, []

    async def get_series_state(self, series_id: str, *, scheduled_at=None):
        self.calls["get_series_state"] += 1
        raw = self.states.get(series_id)
        if raw is None:
            raise RuntimeError("series state unavailable in fake")
        return state_from_grid(raw, series_id)

    async def search_teams(self, name: str, first: int = 10):
        self.calls["search_teams"] += 1
        q = name.lower()
        return [t for t in self.teams if q in t["name"].lower() or q in t["nameShortened"].lower()][:first]

    async def get_team(self, team_id: str):
        self.calls["get_team"] += 1
        return next((t for t in self.teams if t["id"] == str(team_id)), None)

    async def get_roster(self, team_id: str, first: int = 50):
        self.calls["get_roster"] += 1
        return copy.deepcopy(self.roster) if str(team_id) == "101" else {"total": 0, "players": []}

    async def search_players(self, nickname: str, first: int = 10):
        self.calls["search_players"] += 1
        q = nickname.lower()
        return [p for p in self.players if q in p["nickname"].lower()][:first]

    async def get_player(self, player_id: str):
        self.calls["get_player"] += 1
        return next((copy.deepcopy(p) for p in self.players if p["id"] == str(player_id)), None)

    async def search_tournaments(self, name: str, first: int = 30):
        self.calls["search_tournaments"] += 1
        q = name.lower()
        return [copy.deepcopy(t) for t in self.tournaments if q in t["name"].lower()][:first]

    async def list_tournaments(self, start_gte: str, first: int = 50):
        self.calls["list_tournaments"] += 1
        return [copy.deepcopy(t) for t in self.tournaments if (t.get("start_date") or "") >= start_gte][:first]

    async def get_tournament_series(self, tournament_name: str, start_gte: str, start_lte: str, first: int = 50):
        self.calls["get_tournament_series"] += 1
        q = tournament_name.lower()
        return [copy.deepcopy(s) for s in self.tournament_series if q in s["tournament_name"].lower()][:first]


class PlatformTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "platform.sqlite3"
        self.db = Database(self.db_path)
        self.settings = Settings(
            guild_id=1, channel_id=555, alerts_role_id=888, db_path=self.db_path,
            reminder_minutes=15, data_delay_minutes=5, stale_seconds=600, discovery_days=10,
            stats_min_maps=2,
        )
        self.grid = FakeGrid()
        self.service = VCTService(self.db, self.grid, CompetitionFilter(), self.settings)
        self.platform = PlatformService(self.db, self.grid, self.settings, CompetitionFilter())
        await self.service.sync_schedule(utc(2027, 1, 14, 10))
        await self.service.poll_match("9001", utc(2027, 1, 14, 13, 45))

    async def asyncTearDown(self):
        self.db.close()
        self.tmp.cleanup()

    async def test_power_ranking_team_profile_cache_and_roster(self):
        rankings = self.platform.rankings("World")
        self.assertEqual(rankings["label"], "ARROWWEE'S POWER RANKING")
        self.assertIn("Not an official", rankings["note"])
        names = [r["name"] for r in rankings["rows"]]
        self.assertEqual(names[0], "Team Alpha")
        self.assertIn("Team Bravo", names)
        alpha = rankings["rows"][0]
        self.assertEqual(alpha["rank"], 1)
        self.assertGreater(alpha["rating"], 1000)
        self.assertEqual((alpha["wins"], alpha["losses"]), (1, 0))
        regional = self.platform.rankings("EMEA")
        self.assertEqual(regional["rows"], [])

        profile = await self.platform.get_team_data("Team Alpha")
        self.assertIsNotNone(profile)
        self.assertEqual(profile["wins"], 1)
        self.assertEqual(profile["losses"], 0)
        self.assertEqual(profile["map_stats"]["Ascent"]["wins"], 1)
        self.assertEqual(profile["map_stats"]["Haven"]["losses"], 1)
        self.assertEqual(profile["logo"], "https://cdn.example/alpha.png")
        self.assertEqual(profile["rank"], 1)
        self.assertEqual([p["name"] for p in profile["players"]], ["Player One", "Player Two"])

        # Second team search is served from the SQLite cache, not GRID.
        first = await self.platform.search_teams("Team")
        calls = self.grid.calls["search_teams"]
        second = await self.platform.search_teams("Team")
        self.assertEqual(self.grid.calls["search_teams"], calls)
        self.assertEqual(first, second)

        roster = await self.platform.get_roster(profile["id"])
        self.assertTrue(roster["available"])
        self.assertEqual(roster["total"], 2)
        roster_calls = self.grid.calls["get_roster"]
        roster2 = await self.platform.get_roster(profile["id"])
        self.assertEqual(self.grid.calls["get_roster"], roster_calls)
        self.assertEqual(roster2["players"][0]["nickname"], "Player One")

    async def test_player_profile_stats_explorer_and_comparisons(self):
        player = await self.platform.get_player_data("Player One")
        self.assertIsNotNone(player)
        self.assertEqual(player["metrics"]["maps"], 3)
        self.assertGreater(player["metrics"]["kills"], 0)
        self.assertIsNotNone(player["metrics"]["adr"])
        self.assertEqual(player["current_team"], "Team Alpha")
        self.assertIn("Jett", [a["agent"] for a in player["agents"]])
        self.assertGreaterEqual(len(player["recent"]), 1)

        result = self.platform.stats(metric="adr", min_maps=1)
        self.assertGreaterEqual(result["total_players"], 2)
        self.assertTrue(all(r["maps"] >= 1 for r in result["rows"]))
        values = [r["value"] for r in result["rows"]]
        self.assertEqual(values, sorted(values, reverse=True))

        strict = self.platform.stats(metric="kd", min_maps=10)
        self.assertEqual(strict["rows"], [])

        agents = self.platform.stats(metric="agent_usage", min_maps=1)
        self.assertTrue(agents["rows"])
        self.assertTrue(all(r["value"] == r["maps"] for r in agents["rows"]))

        players_cmp = analytics.compare_players(self.db, "Player One", "Player Six")
        self.assertIsNotNone(players_cmp["a"])
        self.assertIsNotNone(players_cmp["b"])
        self.assertEqual(players_cmp["shared_matches"], ["9001"])

        teams_cmp = analytics.compare_teams(self.db, "Team Alpha", "Team Bravo")
        self.assertIsNotNone(teams_cmp["a"])
        self.assertIsNotNone(teams_cmp["b"])
        self.assertEqual(len(teams_cmp["head_to_head"]), 1)

        local = analytics.search_local(self.db, "Alpha")
        self.assertIn("Team Alpha", local["teams"])
        local_players = analytics.search_local(self.db, "Player")
        self.assertIn("Player One", local_players["players"])

    async def test_event_data_upcoming_events_and_all_event_pages(self):
        data = await self.platform.get_event_data("Americas Kickoff")
        self.assertIsNotNone(data)
        self.assertTrue(data["stored"])
        self.assertIn("Americas Kickoff", data["name"])
        self.assertEqual(data["tournament"]["id"], "838446")
        self.assertEqual(data["standings"][0]["name"], "Team Alpha")
        self.assertEqual(data["standings"][0]["position"], 1)
        self.assertTrue(data["top_players"])
        self.assertTrue(any(e["id"] == "990001" for e in data["schedule"]))
        self.assertEqual(len(data["tournament_teams"]), 1)
        self.assertEqual(data["region"], "Americas")

        for page in panels.EVENT_PAGES:
            card = panels.render_event_panel(data, page, streams={"regions": {"Americas": {"twitch": "https://www.twitch.tv/valorant_americas", "youtube": "https://www.youtube.com/@valorant_americas"}}})
            self.assertTrue(card.embeds, page)
            self.assertRegex(card.embeds[0]["title"], r"VCT Americas|Americas Kickoff")
        bracket = panels.render_event_panel(data, "bracket")
        self.assertIn("not available", bracket.embeds[0]["description"].lower())
        overview = panels.render_event_panel(data, "overview")
        self.assertIn("EVENT", overview.embeds[0]["title"].upper())

        events = await self.platform.upcoming_events()
        names = [e["name"] for e in events]
        self.assertIn("VCT Americas - Kickoff", names)
        # Open qualifiers are VALORANT events from GRID, so they are listed too.
        self.assertIn("Europe - Europe Open Qualifier 1", names)
        self.assertNotIn("Masters Old Event 2020", names)
        self.assertEqual(names.count("VCT Americas - Kickoff"), 1)
        kickoff = next(e for e in events if e["name"] == "VCT Americas - Kickoff")
        self.assertEqual(kickoff["region"], "Americas")
        open_q = next(e for e in events if e["name"] == "Europe - Europe Open Qualifier 1")
        self.assertEqual(open_q["region"], "EMEA")
        self.assertEqual(open_q["taxonomy"], "Qualifier")

        self.assertEqual(base_event_name("VCT Americas - Kickoff (Knockouts: Knockouts)"), "VCT Americas - Kickoff")
        self.assertEqual(event_match_key("VCT Americas Kickoff"), event_match_key("VCT Americas - Kickoff"))

    async def test_dashboard_and_all_panel_renderers(self):
        data = await self.platform.dashboard_data()
        card = panels.render_dashboard(data, refresh_seconds=300)
        desc = card.embeds[0]["description"]
        for section in ("LIVE NOW", "UPCOMING MATCHES", "UPCOMING EVENTS", "RECENT RESULTS"):
            self.assertIn(section, desc)
        self.assertIn("Team Alpha", desc)
        self.assertIn("VCT Americas - Kickoff", desc)
        nav_ids = {b.custom_id for b in card.buttons}
        for target in ("live", "upcoming", "events", "rankings", "stats", "teams", "players", "search", "results"):
            self.assertIn(f"vct:nav:{target}", nav_ids)
        empty = panels.render_dashboard({"now": utc_now()})
        empty_desc = empty.embeds[0]["description"]
        self.assertIn("No live VALORANT matches from GRID right now.", empty_desc)
        self.assertIn("No completed matches stored yet.", empty_desc)

        # Grouped TBD count must cover all upcoming rows, not stop at 40.
        many = [
            {
                "event_name": "VCT EMEA - Kickoff",
                "team1_name": f"TBD-{i}",
                "team2_name": f"TBD-{i + 1}",
                "scheduled_at": "2027-01-14T12:00:00Z",
                "region": "EMEA",
                "taxonomy": "Kickoff",
            }
            for i in range(45)
        ]
        grouped_card = panels.render_dashboard({"now": utc_now(), "upcoming": many})
        self.assertIn("45 scheduled match(es)", grouped_card.embeds[0]["description"])
        grouped_list = panels.render_match_list(many, "upcoming")
        self.assertIn("45 scheduled match(es)", grouped_list.embeds[0]["description"])
        self.assertEqual(len(grouped_list.selects[0].options), 25)

        upcoming_rows = self.db.list_match_rows(statuses=("upcoming",), limit=10)
        live_list = panels.render_match_list([], "live")
        self.assertIn("No live", live_list.embeds[0]["description"])
        upcoming = panels.render_match_list(upcoming_rows, "upcoming")
        self.assertTrue(upcoming.selects)
        self.assertEqual(upcoming.selects[0].custom_id, "vct:pick:match")
        results = panels.render_match_list(self.db.recent_results(limit=5), "results")
        self.assertIn("Team Alpha", results.embeds[0]["description"])
        schedule = panels.render_match_list(upcoming_rows, "schedule")
        self.assertTrue(schedule.selects)

        events = await self.platform.upcoming_events()
        ev_panel = panels.render_events_panel(events)
        self.assertEqual(ev_panel.selects[0].custom_id, "vct:pick:event")
        self.assertIn("Kickoff", ev_panel.embeds[0]["description"])

        rankings_panel = panels.render_rankings_panel(self.platform.rankings("World"))
        self.assertIn("ARROWWEE", rankings_panel.embeds[0]["title"])
        self.assertEqual(rankings_panel.selects[0].custom_id, "vct:rank:region")

        team = await self.platform.get_team_data("Team Alpha")
        roster = await self.platform.get_roster(team["id"])
        for page in panels.TEAM_PAGES:
            team_card = panels.render_team_panel(team, page, roster=roster)
            self.assertTrue(team_card.embeds)
            labels = [b.label for b in team_card.buttons]
            self.assertTrue(any("Follow Team" in label for label in labels), labels)
            self.assertIn("Compare", labels)
            self.assertIn("Roster", labels)
            self.assertNotIn("| Player |", team_card.embeds[0]["description"])
        following = panels.render_team_panel(team, "overview", is_favorite=True)
        self.assertTrue(any("Following" in b.label for b in following.buttons))
        missing_roster = panels.render_team_panel(team, "roster", roster={"available": False, "reason": "GRID unavailable"})
        self.assertIn("GRID unavailable", missing_roster.embeds[0]["description"])

        player = await self.platform.get_player_data("Player One")
        for page in panels.PLAYER_PAGES:
            p_card = panels.render_player_panel(player, page)
            self.assertTrue(p_card.embeds)
            self.assertTrue(any("Follow Player" in b.label for b in p_card.buttons), page)
        fav_player = panels.render_player_panel(player, "overview", is_favorite=True)
        self.assertTrue(any("Following" in b.label for b in fav_player.buttons))

        stats = self.platform.stats(metric="adr", min_maps=1)
        stats_panel = panels.render_stats_panel(stats)
        self.assertIn("STATISTICS EXPLORER", stats_panel.embeds[0]["title"])
        self.assertIn("not provided by GRID", " ".join(f["value"] for f in stats_panel.embeds[0]["fields"]))

        teams_cmp = panels.render_compare_teams_panel(analytics.compare_teams(self.db, "Team Alpha", "Team Bravo"))
        self.assertIn("TEAM COMPARISON", teams_cmp.embeds[0]["title"])
        players_cmp = panels.render_compare_players_panel(analytics.compare_players(self.db, "Player One", "Player Six"))
        self.assertIn("PLAYER COMPARISON", players_cmp.embeds[0]["title"])

        favs = panels.render_favorites_panel([])
        self.assertIn("no favorites yet", favs.embeds[0]["description"].lower())
        self.db.add_favorite("u1", "team", "101", "Team Alpha")
        favs2 = panels.render_favorites_panel(self.db.list_favorites("u1"))
        self.assertIn("Team Alpha", favs2.embeds[0]["description"])
        self.assertEqual(favs2.selects[0].custom_id, "vct:fav:remove")

        search = panels.render_search_panel(await self.platform.search("Alpha"))
        self.assertIn("Team Alpha", search.embeds[0]["description"])
        self.assertTrue(any(s.custom_id == "vct:pick:team" for s in search.selects))

    async def test_lookup_query_cleanup_and_empty_cache_not_stored(self):
        from vct_bot.platform import clean_lookup_query
        self.assertEqual(clean_lookup_query("name:Jamppi"), "Jamppi")
        self.assertEqual(clean_lookup_query("  Jeff "), "Jeff")
        calls = {"n": 0}

        async def empty_loader():
            calls["n"] += 1
            return []

        self.assertEqual(await self.platform._cached("test:empty", 600, empty_loader), [])
        self.assertEqual(await self.platform._cached("test:empty", 600, empty_loader), [])
        self.assertEqual(calls["n"], 2)
        self.assertIsNone(self.db.cache_get("test:empty"))

    async def test_cache_expiry_bound_and_favorites(self):
        self.db.cache_set("k1", {"v": 1}, 60)
        self.assertEqual(self.db.cache_get("k1"), {"v": 1})
        self.db._execute("UPDATE cache_entries SET expires_at=? WHERE key=?", (iso(utc_now() - timedelta(seconds=5)), "k1"))
        self.assertIsNone(self.db.cache_get("k1"))
        self.assertEqual(self.db.cache_count(), 0)

        for i in range(Database.CACHE_MAX_ENTRIES + 12):
            self.db.cache_set(f"bulk:{i}", i, 600)
        self.assertLessEqual(self.db.cache_count(), Database.CACHE_MAX_ENTRIES)
        cleared = self.db.cache_clear()
        self.assertGreaterEqual(cleared, Database.CACHE_MAX_ENTRIES)
        self.assertEqual(self.db.cache_count(), 0)

        self.assertFalse(self.db.is_favorite("u9", "team", "101"))
        self.assertTrue(self.db.toggle_favorite("u9", "team", "101", "Team Alpha"))
        self.assertTrue(self.db.is_favorite("u9", "team", "101"))
        self.assertEqual(self.db.list_favorites("u9")[0]["label"], "Team Alpha")
        self.assertFalse(self.db.toggle_favorite("u9", "team", "101", "Team Alpha"))
        self.assertFalse(self.db.is_favorite("u9", "team", "101"))
        self.db.add_favorite("u9", "player", "p1", "Player One")
        self.assertTrue(self.db.remove_favorite("u9", "player", "p1"))
        self.assertEqual(self.db.list_favorites("u9"), [])

    async def test_economy_fields_persist_and_render(self):
        raw = copy.deepcopy(load_fixture("series_state_final.json"))
        state_raw = raw["data"]["seriesState"]
        for game in state_raw["games"]:
            game["teams"][0]["money"] = 850
            game["teams"][0]["loadoutValue"] = 4450
            game["teams"][0]["netWorth"] = 5300
            game["teams"][1]["money"] = 20650
            game["teams"][1]["loadoutValue"] = 13750
            game["teams"][1]["netWorth"] = 34400
            for t in game["teams"]:
                for idx, p in enumerate(t.get("players") or []):
                    p["netWorth"] = 1000 + idx * 100
        state = state_from_grid(raw, "9001")
        self.db.save_series_state(state)
        match = self.db.load_match("9001")
        game = match.games[0]
        self.assertEqual(game.team1_money, 850)
        self.assertEqual(game.team2_loadout, 13750)
        self.assertEqual(game.team2_networth, 34400)
        self.assertTrue(any(p.net_worth > 0 for p in game.players))
        card = render_scorecard(match, game_number=1, page="economy")
        self.assertIn("End-of-map economy snapshot", card.embeds[0]["description"])
        econ_text = "\n".join(f["name"] + "\n" + f["value"] for f in card.embeds[0].get("fields") or [])
        self.assertIn("Money 850", econ_text)
        self.assertIn("Net worth 34400", econ_text)
        self.assertIn("Player One", econ_text)
        card2 = render_scorecard(match, game_number=1, page="overview")
        self.assertIn("MATCH OVERVIEW", card2.embeds[0]["title"])

    async def test_platform_without_grid_degrades_gracefully(self):
        offline = PlatformService(self.db, None, self.settings, CompetitionFilter())
        team = await offline.get_team_data("Team Alpha")
        self.assertIsNotNone(team)
        self.assertEqual(team["wins"], 1)
        roster = await offline.get_roster("101")
        self.assertFalse(roster["available"])
        self.assertIn("GRID", roster["reason"])
        events = await offline.upcoming_events()
        self.assertTrue(events)  # falls back to stored upcoming matches
        player = await offline.get_player_data("Player One")
        self.assertEqual(player["metrics"]["maps"], 3)
        self.assertIsNone(player.get("grid"))


class HistoryBackfillTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "history.sqlite3"
        self.db = Database(self.db_path)
        self.settings = Settings(
            guild_id=1, channel_id=555, alerts_role_id=888, db_path=self.db_path,
            reminder_minutes=15, data_delay_minutes=5, stale_seconds=600,
            discovery_days=60, discovery_back_days=45, history_start="2024-06-01",
        )
        self.grid = FakeGrid()
        template = copy.deepcopy(self.grid.nodes[0])
        template["id"] = "8001"
        template["startTimeScheduled"] = "2024-06-10T12:00:00Z"
        template["updatedAt"] = "2024-06-10T15:00:00Z"
        self.grid.nodes.append(template)
        self.grid.states["8001"] = copy.deepcopy(load_fixture("series_state_final.json"))
        self.service = VCTService(self.db, self.grid, CompetitionFilter(), self.settings)

    async def asyncTearDown(self):
        self.db.close()
        self.tmp.cleanup()

    async def test_history_engine_discovers_fetches_and_resumes(self):
        now = utc(2026, 12, 29, 22, 0)
        report = await self.service.sync_schedule(now)
        self.assertTrue(report.ok, report.error)
        row = self.db.get_match_row("8001")
        self.assertIsNotNone(row)
        self.assertEqual(row["status"], "finished")
        ingest = self.db.get_series_ingest("8001")
        self.assertEqual(ingest["state"], "VALIDATED")
        self.assertGreater(len(self.db.get_games("8001")), 0)
        self.assertEqual(self.db.get_partition("2024-06")["status"], "DISCOVERED")
        # 36 discovery pages per cycle finish every test month; cursor returns to the start.
        self.assertTrue(str(self.db.get_setting("history_cursor")).startswith("2024-06-01"))

        games_before = len(self.db.get_games("8001"))
        stats_before = len(self.db.all_stats_rows())
        attempts_before = int(self.db.get_series_ingest("8001")["attempts"])
        # A second cycle must not create duplicate maps, player rows or refetch.
        await self.service.backfill.run_cycle(now)
        self.assertEqual(len(self.db.get_games("8001")), games_before)
        self.assertEqual(len(self.db.all_stats_rows()), stats_before)
        self.assertEqual(int(self.db.get_series_ingest("8001")["attempts"]), attempts_before)

        # Entity tables are indexed from the stored match.
        self.assertIsNotNone(self.db._fetchone("SELECT * FROM teams WHERE id=?", ("101",)))
        self.assertIsNotNone(self.db._fetchone("SELECT * FROM tournaments LIMIT 1"))
        self.assertGreater(len(self.db._fetchall("SELECT * FROM player_team_history")), 0)

        cov = self.service.backfill.coverage_summary()
        self.assertGreaterEqual(cov["done"], 1)
        self.assertGreaterEqual(cov["maps"], 1)
        self.assertGreaterEqual(cov["player_appearances"], 1)
        by_year = {r["year"]: r for r in self.service.backfill.coverage_by_year()}
        self.assertGreaterEqual(by_year["2024"]["fetched"], 1)
        self.assertGreaterEqual(by_year["2024"]["maps"], 1)

        # One pending partition is enough to show the incomplete label.
        self.db.update_partition("2024-06", status="PENDING")
        self.assertFalse(self.service.backfill.coverage_summary()["complete"])
        platform = PlatformService(self.db, None, self.settings, CompetitionFilter())
        note = platform.sample_note()
        self.assertIn("INCOMPLETE", note)
        self.assertIn("Series State coverage", note)
        self.assertIn("Historical data currently incomplete", note)
        for part in self.db.list_partitions():
            self.db.update_partition(part["id"], status="DISCOVERED")
        done = platform.sample_note()
        self.assertIn("CAREER DATA COVERAGE", done)
        self.assertNotIn("currently incomplete", done.lower())

    async def test_pause_resume_retry_and_status(self):
        now = utc(2026, 12, 29, 22, 0)
        self.service.backfill.pause()
        report = await self.service.sync_schedule(now)
        self.assertTrue(report.ok, report.error)
        self.assertEqual(report.history, "paused")
        self.assertIsNone(self.db.get_series_ingest("8001"))
        self.assertEqual(self.db.get_partition("2024-06")["status"], "PENDING")
        self.service.backfill.resume()
        self.service.backfill.retry_failed("8001")
        status = self.service.backfill.status()
        self.assertIn("partitions", status)
        self.assertIn("estimated_cycles_remaining", status)
        self.assertIn("rate_limits", status)
        self.assertFalse(status["paused"])

    async def test_legacy_state_parsing_accepts_missing_newer_fields(self):
        payload = {"data": {"seriesState": {
            "id": "562389", "version": "1.7",
            "teams": [
                {"id": "1", "name": "Angry Titans", "won": False, "score": 1},
                {"id": "2", "name": "ALTERNATE aTTaX", "won": False, "score": 1},
            ],
            "games": [
                {"id": "g1", "sequenceNumber": 1, "map": {"name": "pearl"}, "teams": [
                    {"id": "1", "name": "Angry Titans", "won": True, "score": 13, "players": [
                        {"id": "p1", "name": "Lime", "character": {"name": "jett"}, "kills": 20, "deaths": 10, "killAssistsGiven": 5},
                    ]},
                    {"id": "2", "name": "ALTERNATE aTTaX", "won": False, "score": 7, "players": []},
                ]},
                {"id": "g2", "sequenceNumber": 2, "map": {"name": "split"}, "teams": [
                    {"id": "1", "name": "Angry Titans", "won": False, "score": 7, "players": [
                        {"id": "p1", "name": "Lime", "character": {"name": "jett"}, "kills": 15, "deaths": 12, "killAssistsGiven": 2},
                    ]},
                    {"id": "2", "name": "ALTERNATE aTTaX", "won": True, "score": 13, "players": []},
                ]},
            ],
        }}}
        state = state_from_grid(payload, "562389")
        self.assertEqual(state.data_version, "1.7")
        self.assertTrue(state.finished)
        self.assertEqual(len(state.games), 2)
        p = state.games[0].players[0]
        self.assertEqual(p.kills, 20)
        self.assertEqual(p.headshots, 0)
        self.assertIsNone(p.first_kill)
        self.assertEqual(p.rounds_played, 20)

    async def test_grid_client_uses_legacy_query_and_falls_back(self):
        from vct_bot.grid_client import GridClient, GridError
        from vct_bot.queries import SERIES_STATE_LEGACY_QUERY, SERIES_STATE_MID_QUERY, SERIES_STATE_QUERY

        calls: list[str] = []

        class Probe(GridClient):
            async def _post(self, url, query, variables, *, bucket, min_interval):
                calls.append(query)
                if query in (SERIES_STATE_QUERY, SERIES_STATE_MID_QUERY):
                    raise GridError("GRID GraphQL error: Requested field is only available from version 3.48")
                return {"data": {"seriesState": {"id": "1", "version": "1.7", "teams": [], "games": []}}}

        grid = Probe("test-key")
        try:
            await grid.get_series_state("1", scheduled_at=utc(2023, 5, 1))
            self.assertEqual(calls, [SERIES_STATE_LEGACY_QUERY])
            calls.clear()
            await grid.get_series_state("2", scheduled_at=utc(2026, 5, 1))
            self.assertEqual(calls[0], SERIES_STATE_QUERY)
            self.assertEqual(len(calls), 3)
        finally:
            await grid.close()

    async def test_profiles_use_all_history_beyond_500_rows(self):
        now_iso = iso(utc_now())
        rows_m = []
        rows_g = []
        rows_p = []
        base = utc(2024, 1, 1)
        for i in range(520):
            mid = f"bulk{i}"
            when = iso(base + timedelta(hours=10 * i))
            rows_m.append((mid, "Bulk Cup", "Bulk Cup", "EMEA", when, "finished", "T1", "Team Alpha", "ALP", "T2", "Team Bravo", "BRV", 2, 0, "T1", "2024", now_iso, now_iso))
            rows_g.append((mid, 1, "ascent", 13, 7, "T1", now_iso))
            rows_p.append((mid, 1, "pbulk", "BulkPlayer", "T1", "Team Alpha", "jett", 10, 5, 3, 0, 1000, 500, None, 20, 0, now_iso))
        with self.db.batch():
            self.db.conn.executemany(
                "INSERT INTO matches(id,event_name,tournament_name,region,scheduled_at,status,team1_id,team1_name,team1_short,team2_id,team2_name,team2_short,series1,series2,winner_team_id,season,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                rows_m,
            )
            self.db.conn.executemany(
                "INSERT INTO games(match_id,game_number,map_name,team1_score,team2_score,winner_team_id,updated_at) VALUES(?,?,?,?,?,?,?)",
                rows_g,
            )
            self.db.conn.executemany(
                "INSERT INTO player_stats(match_id,game_number,player_id,name,team_id,team_name,agent,kills,deaths,assists,headshots,damage_dealt,damage_taken,first_kill,rounds_played,net_worth,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                rows_p,
            )
        team = analytics.team_profile(self.db, "Team Alpha")
        self.assertEqual(team["played"], 520)
        self.assertEqual(team["wins"], 520)
        self.assertEqual(team["map_stats"]["ascent"]["played"], 520)
        player = analytics.player_profile(self.db, "BulkPlayer")
        self.assertEqual(player["metrics"]["matches"], 520)
        self.assertEqual(player["metrics"]["maps"], 520)
        self.assertEqual(player["record"]["wins"], 520)
        self.assertEqual(player["agents"][0]["usage"], 100.0)
        self.assertEqual(player["agents"][0]["win_rate"], 100.0)
        filtered = analytics.player_profile(self.db, "BulkPlayer", period="previous_season", now=utc(2024, 9, 1))
        self.assertIsNone(filtered)
        current = analytics.team_profile(self.db, "Team Alpha", period="current_season", now=utc(2024, 9, 1))
        self.assertEqual(current["played"], 520)
        self.assertEqual(current["all_time_played"], 520)
        recent10 = analytics.player_profile(self.db, "BulkPlayer", recent_limit=10)
        self.assertEqual(len(recent10["recent"]), 10)
        every = analytics.player_profile(self.db, "BulkPlayer", recent_limit=None)
        self.assertEqual(len(every["recent"]), 520)


if __name__ == "__main__":
    unittest.main()


class BackupAndArchiveTests(unittest.TestCase):
    def test_results_filter_query(self):
        from vct_bot.database import Database
        with tempfile.TemporaryDirectory() as td:
            db = Database(Path(td) / "archive.sqlite3")
            now = utc(2026, 12, 31, 12, 0)
            rows = [
                ("a1", "2026-12-20T12:00:00+00:00", "Masters Bangkok", "VCT Masters Bangkok", "EMEA", 1),
                ("a2", "2026-10-31T12:00:00+00:00", "Challengers EMEA", "Valorant Challengers EMEA", "EMEA", 0),
                ("a3", "2025-03-05T12:00:00+00:00", "Kickoff", "VCT Americas Kickoff", "Americas", 1),
            ]
            for mid, when, ev, tour, region, live in rows:
                db._execute(
                    "INSERT INTO matches(id,event_id,tournament_name,event_name,title_name,region,taxonomy,scheduled_at,status,team1_id,team1_name,team1_short,team2_id,team2_name,team2_short,series1,series2,winner_team_id,live_feed,created_at,updated_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (mid, mid, tour, ev, "VALORANT", region, "Other" if not live else "Stage 1", when, "finished",
                     "1", "Team Alpha", "ALP", "2", "Team Bravo", "BRV", 2, 0, "1", live, when, when),
                )
            self.assertEqual([r["id"] for r in db.query_results(team="alpha")], ["a1", "a2", "a3"])
            self.assertEqual([r["id"] for r in db.query_results(team="alpha", days=60, now=now)], ["a1"])
            self.assertEqual([r["id"] for r in db.query_results(event="challengers")], ["a2"])
            self.assertEqual([r["id"] for r in db.query_results(region="Americas")], ["a3"])
            self.assertEqual(len(db.recent_results(10)), 2)  # live feed only
            self.assertEqual(len(db.recent_results(10, include_all=True)), 3)
            db.close()

    def test_backup_and_restore_roundtrip(self):
        from vct_bot import backup
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            live = td_path / "live" / "vct.sqlite3"
            db = Database(live)
            db.set_setting("probe", "value-1")
            db.close()
            out = td_path / "backups"
            first = backup.create_backup(live, out, keep=2)
            second = backup.create_backup(live, out, keep=2)
            self.assertTrue(first.exists() and second.exists())
            self.assertLess(first.stat().st_size, 100_000)
            restored = td_path / "restore" / "restored.sqlite3"
            result = backup.restore_backup(second, restored)
            self.assertTrue(result["ok"])
            check = Database(restored)
            self.assertEqual(check.get_setting("probe"), "value-1")
            check.close()
