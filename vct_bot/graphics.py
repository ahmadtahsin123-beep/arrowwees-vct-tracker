"""Optional export helper: turn an embed dict into a PNG/GIF image.

Since the Phase 7 UI redesign the live bot UI is text-first and native Discord
embeds. Nothing in the bot calls this module by default. It stays as an
optional export tool for shareable report graphics (pure Pillow, no network,
no files). The explicit optional dependency is listed in requirements.txt.
"""
from __future__ import annotations

import io
import os
import re
from datetime import datetime, timezone
from typing import Any

try:  # Pillow is optional at import time so unit tests never hard-depend on it.
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    PIL_AVAILABLE = True
except Exception:  # pragma: no cover - exercised only when Pillow is absent
    Image = ImageDraw = ImageFilter = ImageFont = None  # type: ignore[assignment]
    PIL_AVAILABLE = False

WIDTH = 1200
MARGIN = 56
BRAND = "ARROWWEE'S VCT LIVE CENTRE"
DEFAULT_ACCENT = (224, 70, 75)

_BG_TOP = (9, 12, 24)
_BG_BOTTOM = (28, 12, 24)
_PANEL = (23, 27, 44)
_PANEL_EDGE = (60, 66, 96)
_TEXT = (240, 243, 250)
_MUTED = (154, 162, 184)
_CODE_BG = (42, 48, 72)
_CODE_FG = (255, 214, 130)

# Keep useful typographic symbols, drop emoji that TrueType fonts cannot draw.
_KEEP_SYMBOLS = set("•·—–…★▶◀↩→←↑↓⚠✅❌⚡🎯")
_TOKEN_RE = re.compile(
    r"\*\*(.+?)\*\*|`([^`]+)`|<t:(\d+)(?::[a-zA-Z])?>|<@&(\d+)>|<@!?(\d+)>|<#(\d+)>|https?://\S+"
)
_MD_SPLIT = re.compile(r"\*\*(.+?)\*\*|`([^`]+)`")


def _clean_char(ch: str, keep_emoji: bool = False, allowed_emoji: str = "") -> str:
    code = ord(ch)
    if code < 0x2000 or ch in _KEEP_SYMBOLS:
        return ch
    if keep_emoji and ch in allowed_emoji:
        return ch
    return ""


def _humanize(text: str) -> str:
    def _token(match: re.Match[str]) -> str:
        if match.group(3):
            try:
                when = datetime.fromtimestamp(int(match.group(3)), timezone.utc)
                return when.strftime("%d %b %Y · %H:%M UTC")
            except Exception:
                return ""
        if match.group(4):
            return "@role"
        if match.group(5):
            return "@user"
        if match.group(6):
            return "#channel"
        if match.group(0).startswith("http"):
            return match.group(0).rstrip(".,)")
        return match.group(0)

    text = _TOKEN_RE.sub(_token, text)
    return "".join(_clean_char(ch) for ch in text)


def _clean_plain(text: str) -> str:
    return "".join(_clean_char(ch) for ch in str(text or ""))


def _font_candidates(bold: bool) -> list[str]:
    if bold:
        return [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ]
    return [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]


_FONT_CACHE: dict[tuple[int, bool], Any] = {}


def _font(size: int, bold: bool = False) -> Any:
    key = (int(size), bool(bold))
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    font = None
    for path in _font_candidates(bold):
        if path and os.path.exists(path):
            try:
                font = ImageFont.truetype(path, size)
                break
            except Exception:
                font = None
    if font is None:
        try:
            font = ImageFont.load_default(size=size)
        except Exception:
            font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def _is_bold_native() -> bool:
    for path in _font_candidates(True):
        if path and os.path.exists(path):
            return True
    return True  # TrueType fallback renders bold through a small stroke


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))  # type: ignore[return-value]


def _accent_rgb(embed: dict[str, Any]) -> tuple[int, int, int]:
    color = embed.get("color")
    try:
        value = int(color)
    except (TypeError, ValueError):
        return DEFAULT_ACCENT
    return ((value >> 16) & 0xFF, (value >> 8) & 0xFF, value & 0xFF)


# ---------------------------------------------------------------------------
# rich text wrapping
# ---------------------------------------------------------------------------
def _spans(text: str) -> list[tuple[str, bool, bool]]:
    """Split markdown into (text, bold, code) spans."""
    out: list[tuple[str, bool, bool]] = []
    pos = 0
    for m in _MD_SPLIT.finditer(text):
        if m.start() > pos:
            out.append((text[pos:m.start()], False, False))
        if m.group(1) is not None:
            out.append((m.group(1), True, False))
        else:
            out.append((m.group(2), False, True))
        pos = m.end()
    if pos < len(text):
        out.append((text[pos:], False, False))
    return out or [(text, False, False)]


def _wrap_spans(text: str, size: int, width: int, bold_all: bool = False) -> list[list[tuple[str, bool, bool]]]:
    lines: list[list[tuple[str, bool, bool]]] = [[]]
    cur_w = 0.0
    for span_text, bold, code in _spans(text):
        bold = bold or bold_all
        font = _font(size, bold)
        for token in re.split(r"(\s+)", span_text):
            if not token:
                continue
            if token.isspace():
                if lines[-1]:
                    lines[-1].append((" ", bold, False))
                    cur_w += font.getlength(" ")
                continue
            w = font.getlength(token)
            if cur_w + w > width and lines[-1]:
                while lines[-1] and lines[-1][-1][0] == " ":
                    lines[-1].pop()
                lines.append([])
                cur_w = 0.0
            while w > width:
                part = ""
                for ch in token:
                    if font.getlength(part + ch) > width and part:
                        break
                    part += ch
                if not part:
                    part = token[0]
                token = token[len(part):]
                lines[-1].append((part, bold, code))
                if token:
                    lines.append([])
                    cur_w = 0.0
                    w = font.getlength(token)
                else:
                    cur_w = font.getlength(part)
                    w = 0.0
            if token:
                lines[-1].append((token, bold, code))
                cur_w += w
    cleaned: list[list[tuple[str, bool, bool]]] = []
    for line in lines:
        while line and line[-1][0] == " ":
            line.pop()
        cleaned.append(line)
    return cleaned or [[]]


def _line_height(size: int) -> int:
    return int(size * 1.42)


# ---------------------------------------------------------------------------
# block layout
# ---------------------------------------------------------------------------
def _build_blocks(embed: dict[str, Any], inner_width: int) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    title = _humanize(str(embed.get("title") or "")).strip()
    if title:
        for raw in title.split("\n"):
            raw = raw.strip()
            if not raw:
                continue
            lines = _wrap_spans(raw, 36, inner_width, bold_all=True)
            blocks.append({"kind": "title", "lines": lines, "size": 36, "height": len(lines) * _line_height(36) + 6})

    desc = str(embed.get("description") or "")
    if desc:
        blocks.append({"kind": "spacer", "height": 14})
        for raw in _humanize(desc).split("\n"):
            raw = raw.rstrip()
            if not raw.strip():
                blocks.append({"kind": "spacer", "height": 14})
                continue
            if raw.startswith("### "):
                size, indent, text = 24, 0, raw[4:]
            elif raw.startswith("## "):
                size, indent, text = 28, 0, raw[3:]
            elif raw.startswith("# "):
                size, indent, text = 32, 0, raw[2:]
            elif raw.startswith("• ") or raw.startswith("- "):
                size, indent, text = 23, 26, raw[2:]
                blocks.append({"kind": "bullet", "height": _line_height(size)})
            else:
                size, indent, text = 23, 0, raw
            lines = _wrap_spans(text, size, inner_width - indent, bold_all=(indent == 0 and size >= 28))
            blocks.append({
                "kind": "text", "lines": lines, "size": size, "indent": indent,
                "bold_all": size >= 28, "height": len(lines) * _line_height(size) + 4,
            })

    fields = embed.get("fields") or []
    for field in fields:
        name = _humanize(str(field.get("name") or "")).strip()
        value = str(field.get("value") or "")
        name_lines = _wrap_spans(name, 23, inner_width - 44, bold_all=True) if name else []
        value_lines: list[list[tuple[str, bool, bool]]] = []
        for raw in _humanize(value).split("\n"):
            value_lines.extend(_wrap_spans(raw, 21, inner_width - 44))
        height = 30 + len(name_lines) * _line_height(23) + len(value_lines) * _line_height(21)
        blocks.append({
            "kind": "field", "name": name_lines, "value": value_lines,
            "height": height + 28, "gap": 14,
        })
    footer = embed.get("footer")
    if isinstance(footer, dict) and footer.get("text"):
        blocks.append({"kind": "spacer", "height": 18})
        blocks.append({
            "kind": "footer",
            "lines": _wrap_spans(_humanize(str(footer["text"])), 17, inner_width),
            "height": len(_wrap_spans(_humanize(str(footer["text"])), 17, inner_width)) * _line_height(17) + 18,
        })
    return blocks


# ---------------------------------------------------------------------------
# drawing
# ---------------------------------------------------------------------------
def _background(width: int, height: int, accent: tuple[int, int, int]) -> Any:
    base = Image.new("RGB", (width, height), _BG_TOP)
    draw = ImageDraw.Draw(base)
    for y in range(height):
        t = y / max(1, height - 1)
        draw.line([(0, y), (width, y)], fill=_mix(_BG_TOP, _BG_BOTTOM, t))
    # Soft glowing accent orbs.
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    r1 = int(width * 0.42)
    od.ellipse([width - r1, -r1, width + r1, r1], fill=(*accent, 68))
    r2 = int(width * 0.34)
    od.ellipse([-r2, height - r2 // 2, r2, height + r2], fill=(70, 70, 220, 46))
    overlay = overlay.filter(ImageFilter.GaussianBlur(120))
    base = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")
    # Thin top accent bar.
    draw = ImageDraw.Draw(base)
    draw.rectangle([0, 0, width, 7], fill=accent)
    draw.rectangle([0, 7, width, 8], fill=_mix(accent, (20, 20, 30), 0.55))
    return base


def _draw_lines(draw: Any, lines: list[list[tuple[str, bool, bool]]], x: int, y: int, size: int,
                fill: tuple[int, int, int], bold_all: bool = False) -> int:
    lh = _line_height(size)
    for line in lines:
        cx = x
        for text, bold, code in line:
            bold = bold or bold_all
            if code:
                font = _font(size - 1, bold)
                w = font.getlength(text)
                draw.rounded_rectangle(
                    [cx - 5, y + 1, cx + w + 5, y + lh - 3], radius=6, fill=_CODE_BG
                )
                draw.text((cx, y), text, font=font, fill=_CODE_FG)
                cx += w
            else:
                font = _font(size, bold)
                stroke = 1 if (bold and not _is_bold_native()) else 0
                draw.text((cx, y), text, font=font, fill=fill, stroke_width=stroke, stroke_fill=fill)
                cx += font.getlength(text)
        y += lh
    return y


def _render_base(embed: dict[str, Any], width: int = WIDTH, *, live: bool = False) -> Any:
    accent = _accent_rgb(embed)
    inner = width - MARGIN * 2
    blocks = _build_blocks(embed, inner)
    # Cap total height so a giant panel still produces a valid image.
    max_content = 3900
    used = 110
    kept: list[dict[str, Any]] = []
    for block in blocks:
        extra = block.get("gap", 0) if block["kind"] == "field" else 0
        if used + block["height"] + extra > max_content:
            kept.append({"kind": "text", "lines": [[("… more in the interactive view below", False, False)]],
                         "size": 21, "indent": 0, "bold_all": False, "height": 40})
            break
        kept.append(block)
        used += block["height"] + extra
    height = max(240, used + 44)
    img = _background(width, height, accent)
    draw = ImageDraw.Draw(img)

    # Brand header strip.
    y = 34
    brand_font = _font(15, True)
    brand_text = BRAND
    # Manual letter spacing for the small uppercase brand line.
    bx = MARGIN
    brand_color = _mix(accent, (255, 255, 255), 0.35)
    for ch in brand_text:
        draw.text((bx, y), ch, font=brand_font, fill=brand_color)
        bx += brand_font.getlength(ch) + 1.6
    if not live:
        draw.text((width - MARGIN - brand_font.getlength("POWERED BY GRID"), y), "POWERED BY GRID",
                  font=brand_font, fill=_MUTED)
    y += 30
    draw.rounded_rectangle([MARGIN, y, MARGIN + 74, y + 5], radius=3, fill=accent)
    y += 24

    for block in kept:
        kind = block["kind"]
        if kind == "spacer":
            y += block["height"]
        elif kind == "title":
            y = _draw_lines(draw, block["lines"], MARGIN, y, block["size"], _TEXT, bold_all=True)
            y += 6
        elif kind == "bullet":
            # Draw a small accent dot on the bullet's text line.
            pass
        elif kind == "text":
            indent = block.get("indent", 0)
            if indent:
                draw.ellipse([MARGIN + 4, y + 11, MARGIN + 14, y + 21], fill=accent)
            y = _draw_lines(draw, block["lines"], MARGIN + indent, y, block["size"], _TEXT,
                            bold_all=block.get("bold_all", False))
            y += 4
        elif kind == "field":
            top = y
            panel_h = block["height"]
            draw.rounded_rectangle(
                [MARGIN, top, width - MARGIN, top + panel_h], radius=18,
                fill=_PANEL, outline=_PANEL_EDGE, width=1,
            )
            # Accent tick on the left edge.
            draw.rounded_rectangle([MARGIN, top + 16, MARGIN + 5, top + panel_h - 16], radius=3, fill=accent)
            fy = top + 16
            if block["name"]:
                fy = _draw_lines(draw, block["name"], MARGIN + 24, fy, 23,
                                 _mix(accent, (255, 255, 255), 0.6), bold_all=True)
            if block["value"]:
                fy = _draw_lines(draw, block["value"], MARGIN + 24, fy, 21, _TEXT)
            y = top + panel_h + block.get("gap", 14)
        elif kind == "footer":
            draw.line([(MARGIN, y), (width - MARGIN, y)], fill=(52, 58, 86), width=1)
            y += 12
            _draw_lines(draw, block["lines"], MARGIN, y, 17, _MUTED)
            y += block["height"]
    return img, accent


def _is_live(embed: dict[str, Any]) -> bool:
    title = str(embed.get("title") or "").upper()
    desc = str(embed.get("description") or "").upper()
    if "LIVE CENTRE" in title or "HISTORICAL" in title:
        return False
    if "LIVE MATCH" in title or title.startswith("LIVE NOW") or "LIVE NOW" in title:
        return True
    if "LIVE MATCH" in desc[:60] and "FINAL" not in title:
        return True
    return False


def _encode_png(img: Any) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _encode_gif(img: Any, accent: tuple[int, int, int]) -> bytes:
    base = img.convert("RGB")
    width, height = base.size
    frames = []
    steps = 8
    for i in range(steps):
        phase = (i / steps) * 2 * 3.14159
        strength = (0.35 + 0.65 * (0.5 + 0.5 * __import__("math").sin(phase)))
        frame = base.copy()
        draw = ImageDraw.Draw(frame)
        # Pulsing border glow around the card + live pill in the top right.
        border = _mix((40, 20, 26), accent, strength)
        draw.rectangle([0, 0, width - 1, height - 1], outline=border, width=5)
        pill_left = width - MARGIN - 118
        draw.rounded_rectangle([pill_left, 27, width - MARGIN, 53], radius=12,
                               fill=_mix((70, 30, 36), accent, strength))
        dot_r = int(3 + 3 * strength)
        cx, cy = pill_left + 20, 40
        draw.ellipse([cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r], fill=(255, 255, 255))
        f = _font(15, True)
        draw.text((pill_left + 34, 30), "LIVE", font=f, fill=(255, 255, 255))
        frames.append(frame.convert("P", palette=Image.ADAPTIVE, colors=128))
    buf = io.BytesIO()
    frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:],
                   duration=130, loop=0, optimize=True, disposal=2)
    return buf.getvalue()


def render_card_image(embed: dict[str, Any], *, width: int = WIDTH) -> tuple[bytes, str, bool] | None:
    """Render one embed dict to image bytes.

    Returns (bytes, filename, animated) or None when Pillow is unavailable.
    Live match cards become an animated GIF; all other cards are PNG.
    """
    if not PIL_AVAILABLE:
        return None
    live = _is_live(embed)
    img, accent = _render_base(embed, width=width, live=live)
    if live:
        try:
            return _encode_gif(img, accent), "vct-card.gif", True
        except Exception:
            pass
    return _encode_png(img), "vct-card.png", False
