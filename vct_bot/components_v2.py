"""Discord Components V2 dashboard (discord.py 2.7.1 supports LayoutView/Container).

Text-first: the dashboard is native Discord text, never an attached image.
Only the member-facing `/vct home` dashboard uses Components V2. Existing
persistent match cards/embeds stay on the classic embed path so already-posted
messages remain editable after deploy.
"""
from __future__ import annotations

from typing import Any

import discord

from .competitions import clean_event_name
from .models import parse_dt, utc_now
from .render import fmt_ist, fmt_utc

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


def _upcoming_block(row: dict[str, Any]) -> str:
    fmt = str(row.get("format_short") or row.get("format_name") or "TBD").upper()
    event = clean_event_name(row.get("event_name"), row.get("event_name"))
    when = parse_dt(row.get("scheduled_at"))
    if when:
        date_line = when.strftime("%d %B %Y")
        time_line = fmt_ist(when)
        rel = f"<t:{int(when.timestamp())}:R>"
    else:
        date_line = time_line = "Time to be confirmed"
        rel = ""
    lines = [
        f"🏆 **{event}**",
        f"**{row.get('team1_name')} vs {row.get('team2_name')}**",
        f"📅 {date_line} · 🕒 {time_line}" + (f" ({rel})" if rel else ""),
    ]
    if fmt and fmt not in ("TBD", "FORMAT UNAVAILABLE"):
        lines.append(f"🎮 Best of {fmt.replace('BO', '')}" if fmt.startswith("BO") else f"🎮 {fmt}")
    return "\n".join(lines[:4])


def _result_line(row: dict[str, Any]) -> str:
    winner_id = str(row.get("winner_team_id") or "")
    if winner_id and winner_id == str(row.get("team1_id") or ""):
        winner = row.get("team1_name")
    elif winner_id and winner_id == str(row.get("team2_id") or ""):
        winner = row.get("team2_name")
    else:
        winner = ""
    when = parse_dt(row.get("scheduled_at"))
    date_text = when.strftime("%d %b") if when else ""
    line = (
        f"⚪ **{row.get('team1_name')} {row.get('series1')} – {row.get('series2')} {row.get('team2_name')}**"
        f" · {clean_event_name(row.get('event_name'))}"
    )
    if winner:
        line += f"\n   🏅 Winner: **{winner}**"
    if date_text:
        line += f" · {date_text}"
    return line


def build_dashboard_v2(bot: Any, data: dict[str, Any], *, refresh_seconds: int = 300) -> discord.ui.LayoutView:
    now = data.get("now") or utc_now()
    live = data.get("live") or []
    upcoming = data.get("upcoming") or []
    results = data.get("results") or []
    events = data.get("events") or []
    me = data.get("me") or {}
    delay = data.get("data_delay_minutes", data.get("data_delay", 5))
    last_update = parse_dt(data.get("last_update")) if data.get("last_update") else None

    view = discord.ui.LayoutView(timeout=3600)
    container = discord.ui.Container(accent_colour=ACCENT)
    updated_line = (
        f"Last successful data update: <t:{int(last_update.timestamp())}:f> (<t:{int(last_update.timestamp())}:R>)"
        if last_update else "Last successful data update: not recorded yet"
    )
    container.add_item(discord.ui.TextDisplay(
        "# 🏆 ARROWWEE'S VCT LIVE CENTRE\n"
        "**VALORANT ESPORTS TRACKER**\n"
        f"🌍 **Source:** GRID Open Access · 🕒 **Timezone:** Asia/Kolkata (IST)\n"
        f"{updated_line} · delay about {delay} min · refresh every {max(1, refresh_seconds // 60)} min"
    ))
    container.add_item(discord.ui.Separator())

    live_blocks = ["## 🟢 LIVE NOW"]
    if live:
        for row in live[:3]:
            event = clean_event_name(row.get("event_name"), row.get("event_name"))
            block = [
                f"🔴 **LIVE · {event}**",
                f"**{row.get('team1_name')} {row.get('series1')} — {row.get('series2')} {row.get('team2_name')}**",
            ]
            if row.get("current_map"):
                block.append(
                    f"Current map: **{row.get('current_map')}** · Map score {row.get('current_map1')} — {row.get('current_map2')}"
                )
            if row.get("stale"):
                block.append("⚠ Data is delayed for this match.")
            if row.get("data_updated_at"):
                when = parse_dt(row.get("data_updated_at"))
                if when:
                    block.append(f"Updated <t:{int(when.timestamp())}:R>")
            live_blocks.append("\n".join(block))
    else:
        live_blocks.append("🟢 No major VCT matches are currently live.")
    container.add_item(discord.ui.TextDisplay("\n\n".join(live_blocks)))
    container.add_item(discord.ui.Separator())

    up_blocks = ["## 🟡 UPCOMING MATCHES"]
    if upcoming:
        for row in upcoming[:5]:
            up_blocks.append(_upcoming_block(row))
    else:
        up_blocks.append("No upcoming major matches in the current window.")
    container.add_item(discord.ui.TextDisplay("\n\n".join(up_blocks)))
    container.add_item(discord.ui.Separator())

    ev_blocks = ["## 🏆 UPCOMING EVENTS"]
    if events:
        from .panels import _type_rank
        ordered = sorted(
            events,
            key=lambda e: (_type_rank(e.get("taxonomy")), str(e.get("start_date") or "9999"), str(e.get("name") or "")),
        )
        for e in ordered[:3]:
            start = e.get("start_date") or "TBD"
            end = e.get("end_date") or ""
            dates = f"{start} → {end}" if end and end != start else str(start)
            ev_blocks.append(
                f"🏆 **{e.get('name')}**\n"
                f"🌍 {e.get('region') or 'Unknown'} · 📅 {dates} · {e.get('taxonomy') or 'Other'}"
            )
    else:
        ev_blocks.append("No upcoming events found.")
    container.add_item(discord.ui.TextDisplay("\n\n".join(ev_blocks)))
    container.add_item(discord.ui.Separator())

    res_blocks = ["## ⚪ RECENT RESULTS"]
    if results:
        for row in results[:5]:
            res_blocks.append(_result_line(row))
    else:
        res_blocks.append("No completed major matches stored yet.")
    container.add_item(discord.ui.TextDisplay("\n\n".join(res_blocks)))

    favs = me.get("favorites") or []
    if favs:
        container.add_item(discord.ui.Separator())
        fav_lines = ["## ⭐ MY FOLLOWING", "Following: " + " · ".join(f"**{f.get('label') or f.get('key')}**" for f in favs[:8])]
        for r in (me.get("upcoming_favorites") or [])[:2]:
            fav_lines.append(
                f"• Next: **{r.get('team1_name')} vs {r.get('team2_name')}** · <t:{int((parse_dt(r.get('scheduled_at')) or now).timestamp())}:R>"
            )
        for r in (me.get("recent_favorites") or [])[:1]:
            fav_lines.append(
                f"• Last: **{r.get('team1_name')} {r.get('series1')}–{r.get('series2')} {r.get('team2_name')}**"
            )
        pick = me.get("pickem") or {}
        if pick.get("predictions"):
            fav_lines.append(f"• Pick'em: {pick.get('points', 0)} pts · rank #{pick.get('rank', '—')}")
        container.add_item(discord.ui.TextDisplay("\n".join(fav_lines)))

    container.add_item(discord.ui.Separator())
    container.add_item(discord.ui.TextDisplay(
        "-# Powered by GRID Open Access. Data may be delayed according to the official provider's access conditions."
    ))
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
