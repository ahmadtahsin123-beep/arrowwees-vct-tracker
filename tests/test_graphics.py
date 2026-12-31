from __future__ import annotations

import unittest

from vct_bot import graphics


def _embed(title: str = "🏆 VCT EMEA — TEST", description: str = "**LOUD** 2–1 **Sentinels**\n\n• Map 1 — Lotus: 13-8") -> dict:
    return {
        "title": title,
        "description": description,
        "color": 0xE0464B,
        "fields": [{"name": "⚡ Team totals", "value": "K/D/A `70 / 55 / 160` · ADR **145.2**", "inline": False}],
        "footer": {"text": "ArrowWee's VCT Live Centre · test"},
    }


class GraphicsTests(unittest.TestCase):
    def test_plain_card_renders_png(self):
        result = graphics.render_card_image(_embed())
        self.assertIsNotNone(result)
        data, filename, animated = result
        self.assertTrue(data.startswith(b"\x89PNG"))
        self.assertEqual(filename, "vct-card.png")
        self.assertFalse(animated)

    def test_live_card_renders_animated_gif(self):
        embed = _embed(title="< LIVE MATCH >\n🏆 VCT EMEA", description="🟢 **LIVE NOW** · Team Vitality 1 — 0 Fnatic")
        result = graphics.render_card_image(embed)
        self.assertIsNotNone(result)
        data, filename, animated = result
        self.assertTrue(data.startswith(b"GIF89a") or data.startswith(b"GIF87a"))
        self.assertEqual(filename, "vct-card.gif")
        self.assertTrue(animated)

    def test_dashboard_title_is_not_treated_as_live(self):
        embed = _embed(title="🏆 ARROWWEE'S VCT LIVE CENTRE", description="🟢 **LIVE NOW**\n• No live matches")
        result = graphics.render_card_image(embed)
        self.assertIsNotNone(result)
        self.assertFalse(result[2])

    def test_odd_inputs_never_crash(self):
        embed = {"title": "x" * 500, "description": "\n".join(["🎯 **bold** `code` <t:1700000000:R> " * 20] * 80)}
        result = graphics.render_card_image(embed)
        self.assertIsNotNone(result)
        self.assertTrue(result[0][:4] == b"\x89PNG" or result[0][:3] == b"GIF")

    def test_missing_pillow_falls_back_to_none(self):
        original = graphics.PIL_AVAILABLE
        try:
            graphics.PIL_AVAILABLE = False
            self.assertIsNone(graphics.render_card_image(_embed()))
        finally:
            graphics.PIL_AVAILABLE = original


if __name__ == "__main__":
    unittest.main()
