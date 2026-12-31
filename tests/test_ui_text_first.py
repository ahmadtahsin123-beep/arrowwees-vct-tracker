from __future__ import annotations

import pathlib
import unittest

from vct_bot import graphics, panels
from vct_bot.models import utc_now

ROOT = pathlib.Path(__file__).resolve().parent.parent


class TextFirstUITests(unittest.TestCase):
    def test_card_kwargs_never_attaches_an_image(self):
        source = (ROOT / "vct_bot" / "views.py").read_text(encoding="utf-8")
        start = source.index("def card_kwargs(")
        end = source.index("def _style(", start)
        body = source[start:end]
        self.assertNotIn("render_card_image", body)
        self.assertNotIn("files", body)
        self.assertNotIn("attachments", body)
        self.assertIn('return {"embed": embed_from_card(card)}', body)

    def test_dashboard_has_no_image_gallery(self):
        source = (ROOT / "vct_bot" / "components_v2.py").read_text(encoding="utf-8")
        self.assertNotIn("MediaGallery", source)
        self.assertNotIn("image_url", source)
        bot_source = (ROOT / "vct_bot" / "bot.py").read_text(encoding="utf-8")
        start = bot_source.index("async def open_home(")
        end = bot_source.index("async def _deliver(", start)
        home = bot_source[start:end]
        self.assertNotIn("graphics", home)
        self.assertNotIn("render_card_image", home)
        self.assertNotIn("files=", home)

    def test_native_dashboard_layout(self):
        now = utc_now()
        data = {
            "now": now,
            "last_update": "2027-01-14T10:00:00+00:00",
            "data_delay_minutes": 5,
            "live": [{
                "event_name": "VCT Pacific Kickoff", "team1_name": "QT DIG", "team2_name": "Gen.G",
                "series1": 1, "series2": 0, "current_map": "Haven", "current_map1": 8, "current_map2": 6,
            }],
            "upcoming": [{
                "event_name": "VCT EMEA Kickoff", "team1_name": "Team Alpha", "team2_name": "Team Bravo",
                "scheduled_at": "2027-01-14T16:00:00+00:00", "format_short": "Bo3",
            }],
            "events": [{"name": "VCT Masters Seoul", "region": "International", "start_date": "2027-02-01",
                        "end_date": "2027-02-15", "taxonomy": "Masters"}],
            "results": [{
                "event_name": "VCT Americas Kickoff", "team1_name": "LOUD", "team2_name": "Sentinels",
                "team1_id": "1", "team2_id": "2", "winner_team_id": "1", "series1": 2, "series2": 1,
                "scheduled_at": "2027-01-10T12:00:00+00:00",
            }],
        }
        card = panels.render_dashboard(data, refresh_seconds=300)
        embed = card.embeds[0]
        self.assertNotIn("image", embed)
        desc = embed["description"]
        order = [desc.index(s) for s in ("LIVE NOW", "UPCOMING MATCHES", "UPCOMING EVENTS", "RECENT RESULTS")]
        self.assertEqual(order, sorted(order))
        self.assertIn("QT DIG 1 — 0 Gen.G", desc)
        self.assertIn("Team Alpha vs Team Bravo", desc)
        self.assertIn("IST", desc)
        self.assertIn("VCT Masters Seoul", desc)
        self.assertIn("Winner: **LOUD**", desc)
        footer = embed["footer"]["text"]
        self.assertIn("Powered by GRID Open Access", footer)
        self.assertIn("Asia/Kolkata", footer)
        self.assertIn("Last successful data update", footer)

    def test_graphics_module_is_export_only(self):
        self.assertTrue(callable(graphics.render_card_image))
        for name in ("bot.py", "views.py", "components_v2.py", "panels.py", "render.py", "product_ui.py"):
            source = (ROOT / "vct_bot" / name).read_text(encoding="utf-8")
            self.assertNotIn("render_card_image", source, name)


if __name__ == "__main__":
    unittest.main()
