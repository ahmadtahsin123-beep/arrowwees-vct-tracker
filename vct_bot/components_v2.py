"""Discord Components V2 dashboard (discord.py 2.7.1 supports LayoutView/Container).

Only the member-facing dashboard uses Components V2. Existing persistent match
cards/embeds stay on the classic embed path so already-posted messages remain
editable after deploy.
"""
from __future__ import annotations

from typing import Any

import discord

from .competitions import clean_event_name
from .models import parse_dt, utc_now
from .render import discord_time

ACCENT = 0xE0464B


def _btn(label: str, target: str, bot: Any, style: discord.ButtonStyle = discord.ButtonStyle.secondary) -> discord.ui.Button:
    b = discord.ui.Button(label=label[:80], style=style)

    async def cb(interaction: discord.Interaction) -> None:
        if target == "home":
            await bot.open_home(interaction)
        else:
            await bot.handle_component(interaction, f"vct:nav:{target}", [])

    b.callback = cb  # type: ignore[method-assign]
    return b


def _upcoming_line(row: dict[str, Any]) -> str:
    fmt = str(row.get("format_short") or row.get("format_name") or "TBD").upper()
    return (
        f"• **{row.get('team1_name')} vs {row.get('team2_name')}** · {clean_event_name(row.get('event_name'))} · "
        f"{discord_time(row.get('scheduled_at'), 'R')} · {fmt}"
    )


def _result_line(row: dict[str, Any]) -> str:
    return (
        f"• **{row.get('team1_name')} {row.get('series1')}–{row.get('series2')} {row.get('team2_name')}** · "
        f"{clean_event_name(row.get('event_name'))} · {str(row.get('scheduled_at') or '')[:10]}"
    )


def build_dashboard_v2(bot: Any, data: dict[str, Any], *, refresh_seconds: int = 300,
                       image_url: str | None = None) -> discord.ui.LayoutView:
    now = data.get("now") or utc_now()
    live = data.get("live") or []
    upcoming = data.get("upcoming") or []
    results = data.get("results") or []
    events = data.get("events") or []
    me = data.get("me") or {}

    view = discord.ui.LayoutView(timeout=3600)
    container = discord.ui.Container(accent_colour=ACCENT)
    if image_url:
        try:
            container.add_item(discord.ui.MediaGallery(discord.MediaGalleryItem(media=image_url)))
        except Exception:
            pass
    container.add_item(discord.ui.TextDisplay(
        "# 🏆 ARROWWEE'S VCT LIVE CENTRE\n"
        f"GRID Open Access · VALORANT esports intelligence · refreshed {now.strftime('%d %b %H:%M UTC')} · every {max(1, refresh_seconds // 60)} min"
    ))
    container.add_item(discord.ui.Separator())

    live_lines = ["## 🟢 LIVE NOW"]
    if live:
        for row in live[:4]:
            line = f"• **{row.get('team1_name')} {row.get('series1')} — {row.get('series2')} {row.get('team2_name')}** · {clean_event_name(row.get('event_name'))}"
            if row.get("current_map"):
                line += f" · Map {row.get('current_map')} ({row.get('current_map1')}-{row.get('current_map2')})"
            if row.get("stale"):
                line += " · ⚠ delayed"
            live_lines.append(line)
    else:
        live_lines.append("No live major VALORANT matches from GRID right now.")
    container.add_item(discord.ui.TextDisplay("\n".join(live_lines)))
    container.add_item(discord.ui.Separator())

    up_lines = ["## 🟡 UPCOMING"]
    if upcoming:
        for row in upcoming[:6]:
            up_lines.append(_upcoming_line(row))
    else:
        up_lines.append("No upcoming major matches in the current window.")
    container.add_item(discord.ui.TextDisplay("\n".join(up_lines)))
    container.add_item(discord.ui.Separator())

    fav_lines = ["## ⭐ MY FOLLOWING"]
    favs = me.get("favorites") or []
    if favs:
        fav_lines.append("Following: " + " · ".join(f"{f.get('kind')} **{f.get('label') or f.get('key')}**" for f in favs[:8]))
        for r in (me.get("upcoming_favorites") or [])[:3]:
            fav_lines.append(_upcoming_line(r))
        for r in (me.get("recent_favorites") or [])[:2]:
            fav_lines.append(_result_line(r))
        pick = me.get("pickem") or {}
        if pick.get("predictions"):
            fav_lines.append(f"• Pick'em: {pick.get('points', 0)} pts · rank #{pick.get('rank', '—')}")
    else:
        fav_lines.append("No favourites yet. Use `/vct follow` to follow teams, players, events, regions or maps.")
    container.add_item(discord.ui.TextDisplay("\n".join(fav_lines)))
    container.add_item(discord.ui.Separator())

    res_lines = ["## ⚪ LATEST RESULTS"]
    if results:
        for row in results[:6]:
            res_lines.append(_result_line(row))
    else:
        res_lines.append("No completed major matches stored yet.")
    container.add_item(discord.ui.TextDisplay("\n".join(res_lines)))
    container.add_item(discord.ui.Separator())

    ev_lines = ["## 🏆 UPCOMING EVENTS"]
    if events:
        for e in events[:5]:
            ev_lines.append(f"• **{e.get('name')}** · {e.get('start_date') or '—'} → {e.get('end_date') or '—'} · {e.get('region') or 'Unknown'} · {e.get('taxonomy') or 'Other'}")
    else:
        ev_lines.append("No upcoming events found.")
    container.add_item(discord.ui.TextDisplay("\n".join(ev_lines)))

    container.add_item(discord.ui.Separator())
    container.add_item(discord.ui.ActionRow(
        _btn("🟢 Live", "live", bot, discord.ButtonStyle.danger),
        _btn("🟡 Upcoming", "upcoming", bot, discord.ButtonStyle.primary),
        _btn("⚪ Results", "results", bot),
        _btn("🏆 Events", "events", bot),
        _btn("📈 Rankings", "rankings", bot),
    ))
    container.add_item(discord.ui.ActionRow(
        _btn("📊 Statistics", "stats", bot),
        _btn("🧪 Meta", "meta", bot),
        _btn("🗺 Maps", "maps", bot),
        _btn("🎯 Pick'em", "pickem", bot, discord.ButtonStyle.primary),
        _btn("⭐ My VCT", "me", bot),
    ))
    container.add_item(discord.ui.ActionRow(
        _btn("🛡 Teams", "teams", bot),
        _btn("🎯 Players", "players", bot),
        _btn("🔎 Search", "search", bot),
        _btn("📰 Digest", "digest", bot),
        _btn("🏠 Home", "home", bot),
    ))
    view.add_item(container)
    return view
