from __future__ import annotations

import copy
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from vct_bot.competitions import CompetitionFilter, clean_event_name
from vct_bot.config import Settings
from vct_bot.database import Database
from vct_bot.grid_client import GridError, GridStatus
from vct_bot.models import MatchRecord, Team, match_from_central_node, state_from_grid
from vct_bot.render import render_alerts_panel, render_match_card, render_reminder, render_scorecard
from vct_bot.service import VCTService

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_fixture(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def utc(y, m, d, hh=0, mm=0, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=timezone.utc)


class FakeGrid:
    def __init__(self):
        self.status = GridStatus()
        self.title_id = "21"
        self.nodes = copy.deepcopy(load_fixture("central_series.json")["series"])
        self.states = {
            "9001": copy.deepcopy(load_fixture("series_state_live.json")),
        }
        self.fail_ids: set[str] = set()
        self.discovery_calls = 0

    async def find_valorant_title_id(self):
        return self.title_id

    async def discover_series(self, **kwargs):
        self.discovery_calls += 1
        matches = []
        warnings = []
        for node in self.nodes:
            try:
                matches.append(match_from_central_node(node))
            except Exception as exc:
                warnings.append(str(exc))
        return matches, warnings

    async def get_series_state(self, series_id: str):
        if series_id in self.fail_ids:
            raise GridError("simulated API outage")
        raw = self.states.get(series_id)
        if raw is None:
            raise GridError("series state unavailable in fake")
        return state_from_grid(raw, series_id)


class FakeNotifier:
    def __init__(self):
        self.published = []
        self.edits = []
        self.reminders = []
        self.message_counter = 100
        self.fail_reminders = False

    async def upsert_card(self, match: MatchRecord, card):
        if match.message_id:
            self.edits.append((match.id, match.message_id, card))
            return match.channel_id, match.message_id
        self.message_counter += 1
        self.published.append((match.id, self.message_counter, card))
        return 555, self.message_counter

    async def send_reminder(self, match: MatchRecord, card):
        if self.fail_reminders:
            raise RuntimeError("simulated Discord failure")
        self.reminders.append((match.id, card))
        return 9000 + len(self.reminders)


class CoreTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "vct.sqlite3"
        self.db = Database(self.db_path)
        self.settings = Settings(
            guild_id=1, channel_id=555, alerts_role_id=888,
            db_path=self.db_path, reminder_minutes=15, data_delay_minutes=5,
            stale_seconds=600, discovery_days=10,
        )
        self.grid = FakeGrid()
        self.notifier = FakeNotifier()
        self.service = VCTService(self.db, self.grid, CompetitionFilter(), self.settings, notifier=self.notifier)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    async def test_filter_2027_taxonomy_and_exclusions(self):
        flt = CompetitionFilter()
        cases = {
            "Valorant Champions Tour 2027: VCT Americas Kickoff": (True, "Americas", "Kickoff"),
            "VCT EMEA Cup 1 2027": (True, "EMEA", "Cup 1"),
            "Masters Seoul 2027": (True, "International", "Masters"),
            "VCT CN Kickoff 2027": (True, "China", "Kickoff"),
            "VCT Pacific Cup 2 2027": (True, "Pacific", "Cup 2"),
            "Champions Austin": (True, "International", "Champions"),
            "VCT 2026 Stage 1 Playoffs": (True, "Unknown", "Stage 1"),
            "VCT Pacific Kickoff Qualifier 2027": (True, "Pacific", "Qualifier"),
            "VCT Game Changers Championship 2027": (True, "Unknown", "Game Changers"),
            "VCT Americas Stage 1 Opens 2027": (True, "Americas", "Qualifier"),
            "VCT Challengers 2027": (True, "Unknown", "Challengers"),
            "Esports World Cup 2027": (True, "Unknown", "Other"),
            "Europe - Europe Open Qualifier 1": (True, "EMEA", "Qualifier"),
            "Korea - Korea Qualifier Playoffs (Regional Qualifier: Regional Qualifier)": (True, "Pacific", "Qualifier"),
            "Türkiye - Türkiye Qualifier Playoffs (Knockouts: Knockouts)": (True, "EMEA", "Qualifier"),
            "Latin America - LATAM South Qualifier Playoffs (Knockouts: Knockouts)": (True, "Americas", "Qualifier"),
            "Americas - Americas LCQ (Round 1: Round 1)": (True, "Americas", "Qualifier"),
            "VCT 2027: Stage 2 Cup 2": (True, "Unknown", "Cup 2"),
        }
        for name, (approved, region, taxonomy) in cases.items():
            with self.subTest(name=name):
                res = flt.classify(name, "VALORANT")
                self.assertEqual(res.approved, approved, res.reason)
                if approved:
                    self.assertEqual(res.region, region)
                    self.assertEqual(res.taxonomy, taxonomy)
        self.assertFalse(flt.classify("Masters Seoul", "League of Legends").approved)
        self.assertFalse(flt.classify("Masters Old Event 2020", "Counter-Strike").approved)
        # Editable allow/block lists work without hardcoded GRID IDs.
        allowed = flt.classify("VCT Americas Stage 1 Opens 2027", "VALORANT", extra_allow=["VCT Americas Stage 1 Opens 2027"])
        self.assertTrue(allowed.approved)
        blocked = flt.classify("Masters Seoul 2027", "VALORANT", extra_block=["Masters Seoul 2027"])
        self.assertFalse(blocked.approved)
        blocked2 = flt.classify("VCT Americas - Kickoff", "VALORANT", extra_block=["VCT Americas - Kickoff"])
        self.assertFalse(blocked2.approved)
        self.assertEqual(clean_event_name("Valorant Champions Tour 2027: VCT Americas Kickoff"), "VCT Americas Kickoff")
        self.assertEqual(clean_event_name("VCT EMEA - Kickoff (Knockouts: Knockouts)", "Knockouts"), "VCT EMEA - Kickoff")
        self.assertEqual(
            clean_event_name("Türkiye - Türkiye Qualifier Playoffs (Groups: Group A)", "Group A"),
            "Türkiye - Türkiye Qualifier Playoffs",
        )

    def test_parse_fixtures_and_render(self):
        nodes = load_fixture("central_series.json")["series"]
        match = match_from_central_node(nodes[0])
        self.assertEqual(match.id, "9001")
        self.assertEqual(match.team1.name, "Team Alpha")
        self.assertEqual(match.format_short, "Bo3")
        self.assertEqual(match.stream_url, "https://www.twitch.tv/valorant_americas")
        self.assertEqual(match_from_central_node(nodes[3]).id, "9004")

        state = state_from_grid(load_fixture("series_state_live.json"), "9001")
        self.assertTrue(state.started)
        self.assertFalse(state.finished)
        self.assertEqual(state.team1.score, 1)
        self.assertEqual(state.current_game.map_name, "Haven")
        self.assertEqual(state.current_game.team1_score, 8)
        self.assertEqual(state.duration_seconds, 3240)
        self.assertEqual(state.games[0].duration_seconds, 1920)
        p1 = next(p for p in state.games[0].players if p.name == "Player One")
        self.assertEqual(p1.agent, "Jett")
        self.assertEqual(p1.assists, 5)
        self.assertEqual(p1.damage_taken, 1700)
        self.assertTrue(p1.first_kill)
        self.assertEqual(p1.rounds_played, 22)
        self.assertAlmostEqual(p1.adr, 109.1, places=1)
        self.assertAlmostEqual(p1.hs_percent, 40.0, places=1)

        upcoming = render_match_card(match, None, self.settings, now=utc(2027, 1, 14, 10))
        desc = upcoming.embeds[0]["description"]
        self.assertIn("TEAM ALPHA", desc.upper())
        self.assertIn("UPCOMING", desc)
        self.assertIn("IST:", desc)
        self.assertIn("UTC:", desc)
        self.assertIn("about 5 min", desc)
        labels = [b.label for b in upcoming.buttons]
        self.assertIn("📊 FULL SCORECARD", labels)
        self.assertIn("📺 OFFICIAL BROADCAST", labels)
        self.assertNotIn("🔎 VLR MATCH PAGE", labels)
        self.assertNotIn("WATCH LIVE", " ".join(labels))

        live_match = match
        live_match.status = "live"
        live_match.series1, live_match.series2 = 1, 0
        live_match.current_map, live_match.current_map1, live_match.current_map2 = "Haven", 8, 6
        live_match.games = state.games
        live_match.series_duration_seconds = state.duration_seconds
        live_match.data_updated_at = state.updated_at
        live = render_match_card(live_match, state, self.settings, now=utc(2027, 1, 14, 12, 5))
        live_text = live.embeds[0]["description"]
        self.assertIn("LIVE", live.embeds[0]["title"])
        self.assertIn("MAP 2 — HAVEN", live_text.upper())
        self.assertIn("CURRENT MAP SCORE", live_text)
        self.assertIn("ASCENT", live_text.upper())
        self.assertIn("📺 WATCH LIVE", [b.label for b in live.buttons])

        # Live map scorecard uses structured embed fields (no pipe tables) with GRID fields and map duration.
        live_score = render_scorecard(live_match, game_number=1, page="map")
        ldesc = live_score.embeds[0]["description"]
        self.assertIn("32m 00s", ldesc)
        fields = live_score.embeds[0].get("fields") or []
        field_text = "\n".join(f["name"] + "\n" + f["value"] for f in fields)
        self.assertIn("1700", field_text)
        self.assertIn("★", field_text)
        self.assertIn("K/D/A", field_text)
        self.assertNotIn("| Player |", ldesc)
        self.assertNotIn("|---", ldesc)
        player_field = next(f for f in fields if "Player One" in f["name"])
        self.assertIn("Jett", player_field["name"])
        self.assertIn("ADR", player_field["value"])

        final_state = state_from_grid(load_fixture("series_state_final.json"), "9001")
        live_match.status = "finished"
        live_match.series1, live_match.series2 = 2, 1
        live_match.winner_team_id = "101"
        live_match.games = final_state.games

        final = render_match_card(live_match, final_state, self.settings, now=utc(2027, 1, 14, 13, 45))
        fdesc = final.embeds[0]["description"]
        self.assertIn("FINAL RESULT", final.embeds[0]["title"])
        self.assertIn("WINNER: Team Alpha", fdesc)
        self.assertIn("**ASCENT** — 13:9", fdesc)
        self.assertIn("**HAVEN** — 11:13", fdesc)
        self.assertIn("**BIND** — 13:7", fdesc)
        self.assertIn("📺 OFFICIAL REPLAY", [b.label for b in final.buttons])

        # Scorecard shows actual fields, map selector options and no invented ACS/KAST/rating values.
        score = render_scorecard(live_match, game_number=2, page="map")
        sdesc = score.embeds[0]["description"]
        sfields = score.embeds[0].get("fields") or []
        stext = "\n".join(f["name"] + "\n" + f["value"] for f in sfields)
        self.assertIn("Player One", stext)
        self.assertIn("Jett", stext)
        self.assertIn("PLAYER SIX", stext.upper())
        self.assertIn("K/D/A", stext)
        self.assertIn("DT", stext)
        self.assertIn("FK", stext)
        self.assertIn("HS", stext)
        self.assertNotIn("| Player |", sdesc + stext)
        self.assertIn("ACS, KAST and Rating are not provided", sdesc)
        self.assertEqual(len(score.select_options), 3)
        self.assertTrue(any(b.custom_id and "mapnav:9001:1" in b.custom_id for b in score.buttons))
        self.assertTrue(any(b.custom_id and "mapnav:9001:3" in b.custom_id for b in score.buttons))
        self.assertTrue(any(b.custom_id == "vct:view:9001:performance" for b in score.buttons))
        self.assertTrue(any(b.custom_id == "vct:view:9001:economy" for b in score.buttons))
        for page in ("overview", "performance", "economy"):
            page_card = render_scorecard(live_match, game_number=1, page=page)
            self.assertTrue(page_card.embeds)
            self.assertNotIn("| Player |", page_card.embeds[0]["description"])
        perf = render_scorecard(live_match, game_number=1, page="performance")
        perf_text = "\n".join(f["name"] + "\n" + f["value"] for f in perf.embeds[0].get("fields") or [])
        self.assertIn("Team Alpha", perf_text)
        econ = render_scorecard(live_match, game_number=1, page="economy")
        self.assertIn("Round-by-round economy", econ.embeds[0]["description"])
        summary = render_scorecard(live_match, page="summary")
        self.assertIn("SERIES SUMMARY", summary.embeds[0]["title"])
        self.assertIn("**DURATION:** 54m 00s", summary.embeds[0]["description"])
        sum_text = "\n".join(f["value"] for f in summary.embeds[0].get("fields") or [])
        self.assertIn("DT", sum_text)
        self.assertIn("FK", sum_text)
        self.assertIn("ACS, KAST and Rating are not provided", summary.embeds[0]["description"])
        fresh_match = match_from_central_node(nodes[1])
        no_stats = render_scorecard(fresh_match, page="map")
        self.assertIn("No map data is available yet", no_stats.embeds[0]["description"])

        alerts = render_alerts_panel({"all": 888, "Americas": 1, "EMEA": None, "Pacific": 2, "China": 3})
        labels = [b.label for b in alerts.buttons]
        self.assertEqual(labels[0], "🔔 VCT Match Alerts")
        self.assertIn("VCT Americas Alerts", labels)
        self.assertNotIn("VCT EMEA Alerts", labels)

    async def test_sync_discovery_filter_and_dedup(self):
        now = utc(2027, 1, 14, 10)
        report = await self.service.sync_schedule(now)
        self.assertTrue(report.ok, report.error)
        # All VALORANT series from GRID are accepted, not only major VCT events.
        self.assertEqual(report.approved, 8)
        self.assertEqual(report.new, 8)
        rows = self.db.list_match_rows(limit=20)
        self.assertEqual({r["id"] for r in rows}, {"9001", "9002", "9003", "9004", "9010", "9011", "9012", "9013"})
        by_id = {r["id"]: r for r in rows}
        self.assertEqual(by_id["9001"]["region"], "Americas")
        self.assertEqual(by_id["9002"]["region"], "EMEA")
        self.assertEqual(by_id["9003"]["region"], "International")
        self.assertEqual(by_id["9004"]["region"], "China")
        self.assertEqual(by_id["9010"]["region"], "Pacific")
        self.assertEqual(by_id["9003"]["taxonomy"], "Masters")
        self.assertEqual(by_id["9004"]["taxonomy"], "Kickoff")
        self.assertEqual(by_id["9010"]["taxonomy"], "Qualifier")
        self.assertEqual(by_id["9011"]["taxonomy"], "Game Changers")
        self.assertEqual(by_id["9012"]["taxonomy"], "Qualifier")
        self.assertEqual(by_id["9013"]["taxonomy"], "Other")
        self.assertEqual(by_id["9001"]["status"], "upcoming")
        rem = self.db.get_reminder("9001")
        self.assertEqual(rem["status"], "pending")
        self.assertEqual(rem["due_at"], "2027-01-14T17:45:00+00:00")
        # Run again at the same time: no duplicates, no extra messages.
        report2 = await self.service.sync_schedule(now)
        self.assertEqual(report2.new, 0)
        self.assertEqual(report2.updated, 8)
        self.assertEqual(len(self.db.list_match_rows(limit=20)), 8)
        self.assertEqual(len(self.notifier.published), 0)

    async def test_reminders_15_minutes_once_no_everyone(self):
        await self.service.sync_schedule(utc(2027, 1, 14, 10))
        # Too early: nothing due.
        self.assertEqual((await self.service.send_due_reminders(utc(2027, 1, 14, 17, 44)))["sent"], 0)
        result = await self.service.send_due_reminders(utc(2027, 1, 14, 17, 45))
        self.assertEqual(result["sent"], 1)
        match_id, card = self.notifier.reminders[0]
        self.assertEqual(match_id, "9001")
        self.assertIn("<@&888>", card.content)
        self.assertNotIn("@everyone", card.content)
        self.assertIn("15 MINUTES", card.embeds[0]["title"])
        # Duplicate run does not resend.
        again = await self.service.send_due_reminders(utc(2027, 1, 14, 17, 46))
        self.assertEqual(again["sent"], 0)
        self.assertEqual(len(self.notifier.reminders), 1)
        self.assertEqual(self.db.get_reminder("9001")["status"], "sent")
        # A reminder after kickoff is skipped, not sent stale.
        await self.service.sync_schedule(utc(2027, 1, 15, 10))
        stale_run = await self.service.send_due_reminders(utc(2027, 1, 16, 14, 5))
        # 9002's reminder at 2027-01-15 16:45 was never sent, but its match already started.
        self.assertNotIn("9002", [m[0] for m in self.notifier.reminders])
        self.assertEqual(self.db.get_reminder("9002")["status"], "skipped_live")

    async def test_live_to_final_persistent_message_history_and_scorecard(self):
        await self.service.sync_schedule(utc(2027, 1, 14, 10))
        res = await self.service.poll_match("9001", utc(2027, 1, 14, 12, 5))
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["status"], "live")
        self.assertEqual(len(self.notifier.published), 1)
        match_id, msg_id, card = self.notifier.published[0]
        self.assertEqual(match_id, "9001")
        self.assertIn("LIVE", card.embeds[0]["title"])
        self.assertEqual(self.db.get_match_row("9001")["message_id"], msg_id)
        self.assertEqual(self.db.get_match_row("9001")["series1"], 1)
        self.assertEqual(self.db.get_match_row("9001")["current_map"], "Haven")
        self.assertEqual(self.db.get_match_row("9001")["series_duration_seconds"], 3240)
        self.assertEqual(self.db.get_reminder("9001")["status"], "skipped_live")
        saved = self.db.load_match("9001")
        self.assertEqual(saved.games[0].duration_seconds, 1920)
        saved_p1 = next(p for p in saved.games[0].players if p.player_id == "p1")
        self.assertEqual(saved_p1.damage_taken, 1700)
        self.assertTrue(saved_p1.first_kill)
        # Same state: no repeated edit spam.
        before_edits = len(self.notifier.edits)
        await self.service.poll_match("9001", utc(2027, 1, 14, 12, 5, 30))
        self.assertEqual(len(self.notifier.edits), before_edits)
        self.assertEqual(len(self.notifier.published), 1)
        # Final result edits the same message and preserves history.
        self.grid.states["9001"] = load_fixture("series_state_final.json")
        final_res = await self.service.poll_match("9001", utc(2027, 1, 14, 13, 45))
        self.assertEqual(final_res["status"], "finished")
        self.assertEqual(len(self.notifier.published), 1)
        self.assertEqual(len(self.notifier.edits), before_edits + 1)
        edited_id, edited_msg_id, final_card = self.notifier.edits[-1]
        self.assertEqual(edited_id, "9001")
        self.assertEqual(edited_msg_id, msg_id)
        self.assertIn("FINAL RESULT", final_card.embeds[0]["title"])
        row = self.db.get_match_row("9001")
        self.assertEqual((row["status"], row["series1"], row["series2"]), ("finished", 2, 1))
        self.assertEqual(row["message_id"], msg_id)
        self.assertEqual(len(self.db.get_games("9001")), 3)
        self.assertEqual(len(self.db.get_players("9001", 1)), 3)
        historical = self.db.load_match("9001")
        self.assertIsNotNone(historical)
        self.assertEqual(historical.status, "finished")
        score = render_scorecard(historical, game_number=1)
        score_text = "\n".join(f["name"] + "\n" + f["value"] for f in score.embeds[0].get("fields") or [])
        self.assertIn("Player One", score_text)
        # Polling same final data does not rewrite the historical card.
        edits = len(self.notifier.edits)
        await self.service.poll_match("9001", utc(2027, 1, 14, 13, 50))
        self.assertEqual(len(self.notifier.edits), edits)

    async def test_schedule_change_resets_reminder_and_dedup_per_schedule(self):
        await self.service.sync_schedule(utc(2027, 1, 14, 10))
        await self.service.send_due_reminders(utc(2027, 1, 14, 17, 45))
        self.assertEqual(len(self.notifier.reminders), 1)
        # Official schedule moves the match to 19:00 UTC.
        for node in self.grid.nodes:
            if node["id"] == "9001":
                node["startTimeScheduled"] = "2027-01-14T19:00:00Z"
        await self.service.sync_schedule(utc(2027, 1, 14, 17, 50))
        row = self.db.get_match_row("9001")
        self.assertEqual(row["scheduled_at"], "2027-01-14T19:00:00+00:00")
        rem = self.db.get_reminder("9001")
        self.assertEqual(rem["status"], "pending")
        self.assertEqual(rem["due_at"], "2027-01-14T18:45:00+00:00")
        self.assertIsNone(rem["sent_at"])
        # Old reminder time does not fire another duplicate; new time fires once.
        await self.service.send_due_reminders(utc(2027, 1, 14, 18, 0))
        self.assertEqual(len(self.notifier.reminders), 1)
        res = await self.service.send_due_reminders(utc(2027, 1, 14, 18, 46))
        self.assertEqual(res["sent"], 1)
        self.assertEqual(len(self.notifier.reminders), 2)
        await self.service.send_due_reminders(utc(2027, 1, 14, 18, 47))
        self.assertEqual(len(self.notifier.reminders), 2)

    async def test_postponed_cancelled_and_api_outage_stale_recovery(self):
        now = utc(2027, 1, 14, 10)
        await self.service.sync_schedule(now)
        # Postponed: series state exists but has not started after scheduled + 2h.
        self.grid.states["9001"] = {"data": {"seriesState": {"id": "9001", "format": "Bo3", "started": False, "finished": False, "valid": True, "updatedAt": "2027-01-14T21:00:00Z", "teams": [], "games": []}}}
        res = await self.service.poll_match("9001", utc(2027, 1, 14, 21, 0))
        self.assertEqual(res["status"], "postponed")
        self.assertEqual(self.db.get_reminder("9001")["status"], "skipped_postponed")
        self.assertEqual((await self.service.send_due_reminders(utc(2027, 1, 14, 21, 1)))["sent"], 0)
        # Cancellation: absent from two complete discovery syncs.
        self.grid.nodes = [n for n in self.grid.nodes if n["id"] != "9002"]
        await self.service.sync_schedule(utc(2027, 1, 15, 10))
        self.assertEqual(self.db.get_match_row("9002")["status"], "upcoming")
        await self.service.sync_schedule(utc(2027, 1, 15, 10, 5))
        self.assertEqual(self.db.get_match_row("9002")["status"], "cancelled")
        self.assertEqual(self.db.get_reminder("9002")["status"], "cancelled")
        # API outage during live keeps last verified score and marks stale.
        await self.service.sync_schedule(utc(2027, 1, 14, 10))
        self.grid.states["9001"] = load_fixture("series_state_live.json")
        await self.service.poll_match("9001", utc(2027, 1, 14, 12, 5))
        self.grid.fail_ids.add("9001")
        fail = await self.service.poll_match("9001", utc(2027, 1, 14, 12, 20))
        self.assertFalse(fail["ok"])
        row = self.db.get_match_row("9001")
        self.assertEqual(row["status"], "live")
        self.assertEqual((row["series1"], row["series2"], row["current_map1"], row["current_map2"]), (1, 0, 8, 6))
        self.assertEqual(row["stale"], 1)
        stale_card = self.notifier.edits[-1][2]
        self.assertIn("LIVE DATA DELAYED", stale_card.embeds[0]["description"])
        # Recovery updates normally and clears stale while keeping the same message.
        self.grid.fail_ids.clear()
        recovered_raw = copy.deepcopy(load_fixture("series_state_live.json"))
        recovered_raw["data"]["seriesState"]["updatedAt"] = "2027-01-14T12:19:00Z"
        recovered_raw["data"]["seriesState"]["games"][1]["teams"][0]["score"] = 9
        self.grid.states["9001"] = recovered_raw
        msg_before = self.db.get_match_row("9001")["message_id"]
        rec = await self.service.poll_match("9001", utc(2027, 1, 14, 12, 21))
        self.assertTrue(rec["ok"])
        self.assertFalse(rec["stale"])
        row = self.db.get_match_row("9001")
        self.assertEqual(row["stale"], 0)
        self.assertEqual(row["message_id"], msg_before)
        self.assertEqual(row["current_map1"], 9)

    async def test_vlr_verification_and_alerts_and_missing_key(self):
        await self.service.sync_schedule(utc(2027, 1, 14, 10))
        ok, _ = self.service.set_vlr_url("9001", "https://example.com/match/123")
        self.assertFalse(ok)
        ok, _ = self.service.set_vlr_url("9001", "https://www.vlr.gg/not-a-number/team-a-vs-team-b")
        self.assertFalse(ok)
        ok, _ = self.service.set_vlr_url("9001", "https://www.vlr.gg/123456/team-alpha-vs-team-bravo")
        self.assertTrue(ok)
        match = self.db.load_match("9001")
        self.assertTrue(match.vlr_verified)
        card = render_match_card(match, None, self.settings, now=utc(2027, 1, 14, 10, 5))
        self.assertTrue(any(b.label == "🔎 VLR MATCH PAGE" and b.url == "https://www.vlr.gg/123456/team-alpha-vs-team-bravo" for b in card.buttons))
        # A failing Discord reminder stays retryable rather than being marked sent.
        self.notifier.fail_reminders = True
        res = await self.service.send_due_reminders(utc(2027, 1, 14, 17, 45))
        self.assertEqual(res["sent"], 0)
        self.assertEqual(self.db.get_reminder("9001")["status"], "pending")
        self.notifier.fail_reminders = False
        res2 = await self.service.send_due_reminders(utc(2027, 1, 14, 17, 46))
        self.assertEqual(res2["sent"], 1)
        # No GRID key => clear blocked status, not fabricated data.
        blocked = VCTService(self.db, None, CompetitionFilter(), self.settings, notifier=self.notifier)
        report = await blocked.sync_schedule(utc(2027, 1, 14, 10))
        self.assertFalse(report.ok)
        self.assertIn("GRID_API_KEY", report.error)
        status = await blocked.get_status()
        self.assertFalse(status["grid_configured"])

    async def test_sqlite_persistence_across_reopen(self):
        await self.service.sync_schedule(utc(2027, 1, 14, 10))
        self.grid.states["9001"] = load_fixture("series_state_final.json")
        await self.service.poll_match("9001", utc(2027, 1, 14, 13, 45))
        self.db.close()
        reopened = Database(self.db_path)
        try:
            match = reopened.load_match("9001")
            self.assertIsNotNone(match)
            self.assertEqual(match.status, "finished")
            self.assertEqual((match.series1, match.series2), (2, 1))
            self.assertEqual(len(reopened.get_games("9001")), 3)
            self.assertEqual(reopened.get_games("9001")[0]["map_name"], "Ascent")
            self.assertEqual(reopened.get_reminder("9001")["status"], "skipped_live")
        finally:
            reopened.close()


if __name__ == "__main__":
    unittest.main()
