from __future__ import annotations

import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from vct_bot import intelligence, product_panels, product_service, product_store
from vct_bot.database import Database
from vct_bot.entitlements import Entitlements
from vct_bot.models import iso, utc_now

AGENTS_A = ["Jett", "Sova", "Omen", "Killjoy", "Viper"]
AGENTS_B = ["Raze", "Skye", "Astra", "Cypher", "KAY/O"]


def seed_match(db, mid, when, t1, t2, s1, s2, winner, *, event="VCT Masters Test", region="EMEA",
               status="finished", live=1, maps=None, stats=True):
    names = {"101": "Team Alpha", "102": "Team Bravo", "103": "Team Charlie"}
    now = iso(utc_now())
    db._execute(
        "INSERT INTO matches(id,event_name,tournament_name,title_name,region,taxonomy,scheduled_at,status,"
        "format_short,team1_id,team1_name,team1_short,team2_id,team2_name,team2_short,series1,series2,"
        "winner_team_id,live_feed,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (mid, event, event, "VALORANT", region, "Masters", iso(when), status, "Bo3",
         t1, names.get(t1, t1), names.get(t1, t1)[:3].upper(),
         t2, names.get(t2, t2), names.get(t2, t2)[:3].upper(), s1, s2, winner, live, now, now),
    )
    if status != "finished":
        return
    maps = maps or [("Ascent", 13, 7, t1), ("Bind", 10, 13, t2), ("Haven", 13, 9, winner)]
    for idx, (mname, a, b, w) in enumerate(maps, start=1):
        db._execute(
            "INSERT INTO games(match_id,game_number,map_name,team1_score,team2_score,winner_team_id,updated_at) VALUES(?,?,?,?,?,?,?)",
            (mid, idx, mname, a, b, w, now),
        )
        if not stats:
            continue
        for side, agents in ((t1, AGENTS_A), (t2, AGENTS_B)):
            for slot, agent in enumerate(agents):
                pid = f"{side}p{slot}"
                won = w == side
                kills = 18 if side == t1 else 14
                deaths = 12 if side == t1 else 15
                db._execute(
                    "INSERT OR REPLACE INTO player_stats(match_id,game_number,player_id,name,team_id,team_name,agent,"
                    "kills,deaths,assists,headshots,damage_dealt,damage_taken,first_kill,rounds_played,net_worth,updated_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (mid, idx, pid, f"{names.get(side, side)} P{slot}", side, names.get(side, side), agent,
                     kills + (2 if won else -2), deaths, 4, 1, 1600 if won else 1200, 1100, 1 if slot == 0 else 0, 22, 0, now),
                )


class ProductTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.td.name) / "product.sqlite3")
        now = utc_now()
        self.now = now
        seed_match(self.db, "h1", now - timedelta(days=2), "101", "102", 2, 1, "101")
        seed_match(self.db, "h2", now - timedelta(days=400), "101", "102", 0, 2, "102",
                   event="VCT Masters Old", maps=[("Ascent", 5, 13, "102"), ("Bind", 7, 13, "102")])
        seed_match(self.db, "low1", now - timedelta(days=20), "101", "103", 2, 0, "101",
                   event="Challengers Test", status="finished", live=0,
                   maps=[("Ascent", 13, 4, "101"), ("Haven", 13, 8, "101")])
        seed_match(self.db, "up1", now + timedelta(days=3), "101", "103", 0, 0, None,
                   event="VCT Masters Test", status="upcoming", live=1)
        # Enough maps/matches for player form (>=5 matches) and consistency (>=10 maps).
        for i in range(6):
            seed_match(self.db, f"f{i}", now - timedelta(days=30 + i * 7), "101", "102", 2, 1, "101",
                       event=f"VCT Stage {i % 2 + 1}")
        for pid, name, team in (("101p0", "Team Alpha P0", "Team Alpha"), ("102p0", "Team Bravo P0", "Team Bravo")):
            self.db._execute("INSERT OR REPLACE INTO teams(id,name,short_name,region,updated_at) VALUES(?,?,?,?,?)",
                             (pid[:3], name, team[:3].upper(), "EMEA", iso(now)))
        self.db._execute("INSERT OR REPLACE INTO teams(id,name,short_name,region,updated_at) VALUES('101','Team Alpha','ALP','EMEA',?)", (iso(now),))
        self.db._execute("INSERT OR REPLACE INTO teams(id,name,short_name,region,updated_at) VALUES('102','Team Bravo','BRV','EMEA',?)", (iso(now),))
        self.db._execute("INSERT OR REPLACE INTO teams(id,name,short_name,region,updated_at) VALUES('103','Team Charlie','CHR','EMEA',?)", (iso(now),))
        self.uid = "u1"
        self.uid2 = "u2"

    def tearDown(self):
        self.db.close()
        self.td.cleanup()

    # ---- analytics ----
    def test_team_form_and_h2h(self):
        form = intelligence.team_form(self.db, "101", "Team Alpha")
        self.assertGreaterEqual(form["total"], 8)
        self.assertTrue(form["months"])
        self.assertTrue(form["recent"])
        h2h = intelligence.head_to_head(self.db, "Team Alpha", "Team Bravo")
        self.assertIsNotNone(h2h)
        self.assertEqual(h2h["meetings_total"], 8)
        self.assertEqual(sum(h2h["series"].values()), 8)
        self.assertGreater(h2h["map_wins"]["Team Alpha"], 0)
        self.assertTrue(h2h["top_players"])
        self.assertIsNone(intelligence.head_to_head(self.db, "Team Alpha", "Nobody FC"))

    def test_agent_meta_and_compositions(self):
        data = intelligence.agent_meta(self.db, min_maps=1, limit=20)
        self.assertGreater(data["total_picks"], 0)
        agents = {a["agent"] for a in data["agents"]}
        self.assertIn("Jett", agents)
        self.assertTrue(data["compositions"])
        self.assertEqual(len(data["compositions"][0]["agents"].split(" · ")), 5)
        mapped = intelligence.agent_meta(self.db, map_name="Ascent", min_maps=1)
        self.assertTrue(mapped["agents"])
        self.assertTrue(all(c["map"] == "Ascent" for c in mapped["compositions"]))

    def test_map_intelligence(self):
        overview = intelligence.map_intelligence(self.db)
        self.assertTrue(overview["maps"])
        self.assertIn("Ascent", {m["map"] for m in overview["maps"]})
        detail = intelligence.map_intelligence(self.db, map_name="Ascent")
        self.assertIsNotNone(detail["detail"])
        self.assertTrue(detail["detail"]["teams"])
        self.assertTrue(detail["detail"]["agents"])
        self.assertIsNone(detail["detail"]["attack_defence"])
        low = intelligence.map_intelligence(self.db, map_name="Ascent", region="China")
        self.assertFalse(low["maps"])

    def test_player_form_and_consistency(self):
        info = intelligence.player_form(self.db, "101p0")
        self.assertGreaterEqual(info["matches"], 5)
        self.assertIsNotNone(info["form"])
        self.assertGreaterEqual(info["form"], 0)
        self.assertLessEqual(info["form"], 100)
        self.assertIsNotNone(info["consistency"])
        self.assertEqual(intelligence.player_form(self.db, "missing")["form"], None)

    def test_digest(self):
        data = intelligence.weekly_digest(self.db, days=7)
        self.assertTrue(data["results"])
        self.assertTrue(data["upcoming"])
        self.assertTrue(data["top_agents"])

    # ---- personalization ----
    def test_follow_unfollow_me_and_prefs(self):
        self.assertTrue(product_store.follow(self.db, self.uid, "team", "101", "Team Alpha"))
        favs = self.db.list_favorites(self.uid)
        self.assertEqual(len(favs), 1)
        data = product_service.me_data(self.db, self.uid, "Tester")
        self.assertEqual(len(data["upcoming_favorites"]), 1)
        self.assertTrue(any(r["id"] == "low1" for r in data["recent_favorites"]))  # all tiers from history
        product_store.set_prefs(self.db, self.uid, notify_final=0, notify_digest=1)
        prefs = product_store.get_prefs(self.db, self.uid)
        self.assertEqual(prefs["notify_final"], 0)
        self.assertEqual(prefs["notify_digest"], 1)
        removed = product_store.unfollow(self.db, self.uid, "team", "101")
        self.assertEqual(removed, 1)
        self.assertFalse(self.db.list_favorites(self.uid))
        product_store.follow(self.db, self.uid, "player", "101p0", "Team Alpha P0")
        product_store.save_prediction(self.db, self.uid, "h1", "101", "2-1")
        counts = product_store.delete_user_data(self.db, self.uid)
        self.assertIn("favorites", counts)
        self.assertFalse(self.db.list_favorites(self.uid))
        self.assertIsNone(product_store.get_prefs(self.db, self.uid).get("user_id") and self.db._fetchone("SELECT 1 x FROM user_prefs WHERE user_id=?", (self.uid,)))

    # ---- pick'em ----
    def test_pickem_lock_scoring_and_leaderboards(self):
        ok, _ = product_store.save_prediction(self.db, self.uid, "up1", "101", "2-0")
        self.assertTrue(ok)
        ok, msg = product_store.save_prediction(self.db, "u9", "up1", "999", "2-0")
        self.assertFalse(ok)
        ok, msg = product_store.save_prediction(self.db, self.uid, "up1", "101", "5-0")
        self.assertFalse(ok)
        ok, msg = product_store.save_prediction(self.db, self.uid, "h1", "101", "2-1")
        self.assertFalse(ok)  # finished -> locked
        self.assertIn("locked", msg.lower())
        now_iso = iso(utc_now())
        self.db._execute(
            "INSERT INTO pickem_predictions(user_id,match_id,winner_id,winner_name,predicted_score,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
            (self.uid, "h1", "101", "Team Alpha", "2-1", now_iso, now_iso),
        )
        self.db._execute(
            "INSERT INTO pickem_predictions(user_id,match_id,winner_id,winner_name,predicted_score,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
            (self.uid2, "h1", "102", "Team Bravo", "2-0", now_iso, now_iso),
        )
        table = product_store.scoreboard(self.db)
        self.assertEqual(table[0]["user_id"], self.uid)
        self.assertEqual(table[0]["points"], 5)
        self.assertEqual(table[0]["exact"], 1)
        self.assertEqual(table[1]["points"], 0)
        monthly = product_store.scoreboard(self.db, period="month")
        self.assertTrue(any(e["user_id"] == self.uid for e in monthly))
        standing = product_store.user_standing(self.db, self.uid)
        self.assertEqual(standing["rank"], 1)
        preds = product_store.list_user_predictions(self.db, self.uid)
        self.assertEqual(len(preds), 2)  # up1 saved earlier + h1 inserted above

    def test_champion_picks(self):
        product_store.save_champion_pick(self.db, self.uid, "vct masters test", "Team Alpha")
        product_store.save_champion_pick(self.db, self.uid2, "vct masters test", "Team Alpha")
        picks = product_store.champion_picks(self.db, "vct masters test")
        self.assertEqual(picks[0]["team_name"], "Team Alpha")
        self.assertEqual(picks[0]["n"], 2)

    # ---- MVP ----
    def test_mvp_vote(self):
        cands = product_service.mvp_candidates(self.db, "h1")
        self.assertTrue(cands)
        product_store.save_vote(self.db, self.uid, "h1", cands[0]["player_id"], cands[0]["name"])
        product_store.save_vote(self.db, self.uid2, "h1", cands[0]["player_id"], cands[0]["name"])
        tally = product_store.vote_tally(self.db, "h1")
        self.assertEqual(tally[0]["votes"], 2)
        product_store.save_vote(self.db, self.uid, "h1", cands[1]["player_id"], cands[1]["name"])
        tally = product_store.vote_tally(self.db, "h1")
        self.assertEqual(len(tally), 2)
        self.assertEqual(self.db._fetchone("SELECT COUNT(*) n FROM match_votes WHERE match_id='h1'")["n"], 2)

    def test_analytics_counters(self):
        product_store.log_event(self.db, "team_view", "Team Alpha")
        product_store.log_event(self.db, "team_view", "Team Alpha")
        product_store.log_event(self.db, "report_view", "team:Alpha")
        summary = product_service.analytics_summary(self.db)
        kinds = {k["kind"]: k["n"] for k in summary["kinds"]}
        self.assertEqual(kinds["team_view"], 2)
        self.assertTrue(summary["top"])

    # ---- entitlements ----
    def test_entitlements_simulation(self):
        ent = Entitlements(self.db)
        self.assertTrue(ent.has(self.uid, "pickem"))
        self.assertFalse(ent.has(self.uid, "report.image"))
        ent.set_override(self.uid, "pro")
        self.assertEqual(ent.tier_for(self.uid), "pro")
        self.assertTrue(ent.has(self.uid, "report.image"))
        self.assertFalse(ent.has(self.uid, "server.branding"))
        ent.set_override(self.uid, "reset")
        self.assertEqual(ent.tier_for(self.uid), "free")
        with self.assertRaises(ValueError):
            ent.set_override(self.uid, "platinum")

    # ---- renderers ----
    def test_all_product_panels_render(self):
        meta = product_panels.render_meta_panel(intelligence.agent_meta(self.db, min_maps=1))
        maps = product_panels.render_maps_panel(intelligence.map_intelligence(self.db, map_name="Ascent"))
        h2h = product_panels.render_h2h_panel(intelligence.head_to_head(self.db, "Team Alpha", "Team Bravo"))
        report_player = product_panels.render_report_panel("player", product_service.build_report(type("B", (), {"db": self.db, "platform": type("P", (), {})()})(), "player", "Team Alpha P0"))
        self.assertTrue(meta.embeds and maps.embeds and h2h.embeds and report_player.embeds)
        for card in (meta, maps, h2h, report_player):
            desc = card.embeds[0]["description"]
            self.assertTrue(desc)
            self.assertLessEqual(len(desc), 4000)
        me = product_panels.render_me_panel(product_service.me_data(self.db, self.uid, "Tester"))
        self.assertTrue(me.buttons)
        home = product_panels.render_pickem_home(upcoming=product_service.pickem_upcoming(self.db), leaderboard=product_store.scoreboard(self.db), user_row=None)
        self.assertIn("PICK", home.embeds[0]["title"])
        match = self.db.get_match_row("up1")
        view = product_panels.render_pickem_match(match, None, locked=False)
        self.assertEqual(len(view.buttons), 2)
        self.assertTrue(view.selects)
        locked = product_panels.render_pickem_match(match, None, locked=True)
        self.assertTrue(all(b.disabled for b in locked.buttons))
        lb = product_panels.render_pickem_leaderboard(product_store.scoreboard(self.db), title="Leaderboard")
        self.assertTrue(lb.embeds)
        mp = product_panels.render_pickem_mypicks(product_store.list_user_predictions(self.db, self.uid))
        self.assertTrue(mp.embeds)
        mv = product_panels.render_mvp_panel(self.db.get_match_row("h1"), product_service.mvp_candidates(self.db, "h1"), product_store.vote_tally(self.db, "h1"))
        self.assertTrue(mv.embeds and mv.selects)
        an = product_panels.render_analytics_panel(product_service.analytics_summary(self.db))
        self.assertTrue(an.embeds)
        dg = product_panels.render_digest_panel(intelligence.weekly_digest(self.db))
        self.assertTrue(dg.embeds)
        ev = product_panels.render_report_panel("event", product_service.build_report(type("B", (), {"db": self.db, "platform": type("P", (), {})()})(), "event", "VCT Masters Test"))
        self.assertTrue(ev.embeds)


if __name__ == "__main__":
    unittest.main()
