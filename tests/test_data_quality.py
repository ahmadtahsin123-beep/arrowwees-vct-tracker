from __future__ import annotations

import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from vct_bot import analytics, data_quality, intelligence
from vct_bot.database import Database
from vct_bot.models import GameState, PlayerStat, SeriesState, Team, iso, utc_now

AGENTS_A = ["Jett", "Sova", "Omen", "Killjoy", "Viper"]
AGENTS_B = ["Raze", "Skye", "Astra", "Cypher", "KAY/O"]


def add_players(db, mid, game_no, teams):
    now = iso(utc_now())
    for team_id, team_name, agents in teams:
        for slot, agent in enumerate(agents):
            db._execute(
                "INSERT OR REPLACE INTO player_stats(match_id,game_number,player_id,name,team_id,team_name,agent,"
                "kills,deaths,assists,headshots,damage_dealt,damage_taken,first_kill,rounds_played,net_worth,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (mid, game_no, f"{team_id}p{slot}", f"{team_name} P{slot}", team_id, team_name, agent,
                 15, 12, 3, 1, 1500, 1200, 1 if slot == 0 else 0, 22, 0, now),
            )


def seed_legacy_match(db, mid, row_teams, state_teams, series, winner, maps):
    """Insert a match row with old Central Data IDs plus Series State maps/players."""
    t1_id, t1_name, t2_id, t2_name = row_teams
    now = iso(utc_now())
    db._execute(
        "INSERT INTO matches(id,event_name,tournament_name,title_name,region,taxonomy,scheduled_at,status,"
        "format_short,team1_id,team1_name,team1_short,team2_id,team2_name,team2_short,series1,series2,"
        "winner_team_id,live_feed,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (mid, "Legacy Event", "Legacy Event", "VALORANT", "EMEA", "Masters", iso(utc_now() - timedelta(days=500)),
         "finished", "Bo3", t1_id, t1_name, t1_name[:3].upper(), t2_id, t2_name, t2_name[:3].upper(),
         series[0], series[1], winner, 0, now, now),
    )
    players = [(tid, name, AGENTS_A if idx == 0 else AGENTS_B) for idx, (tid, name) in enumerate(state_teams)]
    for number, (mname, a, b, map_winner) in enumerate(maps, start=1):
        db._execute(
            "INSERT INTO games(match_id,game_number,map_name,team1_score,team2_score,winner_team_id,started,finished,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (mid, number, mname, a, b, map_winner, 1, 1, now),
        )
        add_players(db, mid, number, players)


class DataQualityTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.path = Path(self.td.name) / "quality.sqlite3"
        self.db = Database(self.path)

    def tearDown(self):
        self.db.close()
        self.td.cleanup()

    def _seed_legacy_rows(self, suffix=""):
        # Raw state: 101 Alpha (2) beat 102 Bravo (1). Old match row has names
        # in the right order but the two team IDs swapped (like GRID 899137).
        seed_legacy_match(
            self.db, f"legacy1{suffix}",
            ("102", "Alpha", "101", "Bravo"),
            [("101", "Alpha"), ("102", "Bravo")],
            (2, 1), "101",
            [("Ascent", 13, 7, "101"), ("Bind", 8, 13, "102"), ("Haven", 13, 9, "101")],
        )
        # Old Central Data used completely different IDs (like GRID 609953):
        # row 999 Charlie / 201 Delta, state 201 Charlie / 202 Delta.
        seed_legacy_match(
            self.db, f"legacy2{suffix}",
            ("999", "Charlie", "201", "Delta"),
            [("201", "Charlie"), ("202", "Delta")],
            (1, 0), "201",
            [("Lotus", 13, 10, "201")],
        )
        # Duplicate team name in the old match row (like GRID 2554301).
        seed_legacy_match(
            self.db, f"legacy3{suffix}",
            ("302", "Echo", "301", "Echo"),
            [("301", "Echo"), ("302", "TBD")],
            (1, 1), None,
            [("Sunset", 13, 6, "301"), ("Pearl", 6, 13, "302")],
        )

    def test_repair_swapped_ids_and_quality_check(self):
        self._seed_legacy_rows()
        bad = data_quality.check(self.db)
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["team_identity_mismatches"], 3)
        self.assertGreaterEqual(bad["series_winner_fewer_points"], 1)

        result = data_quality.repair_all(self.db)
        self.assertEqual(result["repaired"], 3)
        self.assertEqual(result["unresolved"], 0)

        row = self.db.get_match_row("legacy1")
        self.assertEqual((row["team1_id"], row["team1_name"]), ("101", "Alpha"))
        self.assertEqual((row["team2_id"], row["team2_name"]), ("102", "Bravo"))
        row = self.db.get_match_row("legacy2")
        self.assertEqual((row["team1_id"], row["team1_name"]), ("201", "Charlie"))
        self.assertEqual((row["team2_id"], row["team2_name"]), ("202", "Delta"))
        row = self.db.get_match_row("legacy3")
        self.assertEqual((row["team1_id"], row["team1_name"]), ("301", "Echo"))
        self.assertEqual((row["team2_id"], row["team2_name"]), ("302", "TBD"))

        # Newly referenced Series State teams are added to the teams index.
        self.assertIsNotNone(self.db._fetchone("SELECT id FROM teams WHERE id='202'"))
        self.assertIsNotNone(self.db._fetchone("SELECT id FROM teams WHERE id='302'"))

        good = data_quality.check(self.db)
        self.assertTrue(good["ok"], good)
        for key in ("team_identity_mismatches", "player_team_unknown", "game_winner_unknown",
                    "series_winner_unknown", "series_winner_fewer_points",
                    "map_agent_rows_with_winner_mismatch"):
            self.assertEqual(good[key], 0, key)

        # Team and map stats use the repaired identity.
        profile = analytics.team_profile(self.db, "Alpha")
        self.assertIsNotNone(profile)
        self.assertEqual((profile["wins"], profile["losses"]), (1, 0))
        self.assertEqual(profile["map_stats"]["Ascent"]["wins"], 1)
        self.assertEqual(profile["map_stats"]["Bind"]["losses"], 1)
        form = intelligence.team_form(self.db, "101", "Alpha")
        self.assertEqual(form["total"], 1)
        meta = intelligence.agent_meta(self.db, min_maps=1)
        self.assertGreater(meta["total_picks"], 0)

        # A broken map winner is detected by the quality check.
        self.db._execute("UPDATE games SET winner_team_id='999' WHERE match_id='legacy1' AND game_number=1")
        broken = data_quality.check(self.db)
        self.assertFalse(broken["ok"])
        self.assertEqual(broken["game_winner_unknown"], 1)
        self.assertGreaterEqual(broken["map_agent_rows_with_winner_mismatch"], 10)
        self.db._execute("UPDATE games SET winner_team_id='101' WHERE match_id='legacy1' AND game_number=1")
        self.assertTrue(data_quality.check(self.db)["ok"])

    def test_startup_repair_runs_once_and_is_idempotent(self):
        self._seed_legacy_rows("_startup")
        # Simulate an existing production database (repair flag not set yet).
        self.db._execute("DELETE FROM settings WHERE key=?", (data_quality.REPAIR_SETTING,))
        self.db.close()
        self.db = Database(self.path)
        row = self.db.get_match_row("legacy1_startup")
        self.assertEqual((row["team1_id"], row["team1_name"]), ("101", "Alpha"))
        self.assertEqual((row["team2_id"], row["team2_name"]), ("102", "Bravo"))
        self.assertTrue(data_quality.check(self.db)["ok"])
        # Second run has nothing left to repair.
        self.assertEqual(data_quality.repair_all(self.db)["repaired"], 0)

    def test_save_series_state_aligns_match_team_ids(self):
        now = utc_now()
        self.db._execute(
            "INSERT INTO matches(id,event_name,tournament_name,title_name,region,taxonomy,scheduled_at,status,"
            "format_short,team1_id,team1_name,team1_short,team2_id,team2_name,team2_short,series1,series2,"
            "winner_team_id,live_feed,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("live_legacy", "Event", "Event", "VALORANT", "EMEA", "Masters", iso(now - timedelta(days=10)),
             "finished", "Bo3", "502", "Foxtrot", "FOX", "501", "Golf", "GOL", 2, 0, "501", 0, iso(now), iso(now)),
        )
        state = SeriesState(
            match_id="live_legacy", started=True, finished=True,
            teams=[Team("501", "Foxtrot", score=2, won=True), Team("502", "Golf", score=0)],
            games=[GameState(
                number=1, map_name="Ascent", team1_score=13, team2_score=5, winner_team_id="501",
                started=True, finished=True,
                players=[
                    PlayerStat(player_id="501p0", name="F P0", team_id="501", team_name="Foxtrot",
                               agent="Jett", kills=20, deaths=10, assists=4, rounds_played=18),
                    PlayerStat(player_id="502p0", name="G P0", team_id="502", team_name="Golf",
                               agent="Raze", kills=10, deaths=18, assists=2, rounds_played=18),
                ],
            )],
        )
        self.db.save_series_state(state)
        self.db.update_match("live_legacy", series1=2, series2=0, winner_team_id="501", status="finished")
        row = self.db.get_match_row("live_legacy")
        self.assertEqual((row["team1_id"], row["team1_name"]), ("501", "Foxtrot"))
        self.assertEqual((row["team2_id"], row["team2_name"]), ("502", "Golf"))
        self.assertTrue(data_quality.check(self.db)["ok"])


if __name__ == "__main__":
    unittest.main()
