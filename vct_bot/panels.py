"""Pure Discord panel renderers (no discord.py import, easy to unit test)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from . import analytics
from .competitions import clean_event_name
from .models import MatchRecord, parse_dt, utc_now
from .render import (
    ACCENT_PURPLE,
    DISCORD_DESC_LIMIT,
    FINAL_GOLD,
    LIVE_RED,
    STALE_AMBER,
    UPCOMING_BLUE,
    VCT_RED,
    ButtonSpec,
    RenderedCard,
    SelectMenuSpec,
    clean_format,
    discord_time,
    fmt_duration,
    fmt_ist,
    fmt_utc,
    format_status,
    status_indicator,
)

DASHBOARD_COLOR = 0xE0464B

EVENT_TYPE_ORDER = (
    "Kickoff", "Masters", "Champions", "Cup 1", "Cup 2", "Stage 1", "Stage 2", "VCT",
    "Challengers", "Game Changers", "Qualifier", "Premier", "Collegiate", "Other",
)


def _type_rank(taxonomy: str | None) -> tuple[int, str]:
    value = taxonomy or "Other"
    order = EVENT_TYPE_ORDER.index(value) if value in EVENT_TYPE_ORDER else len(EVENT_TYPE_ORDER)
    return (order, value)


def _is_tbd_name(name: Any) -> bool:
    text = str(name or "").strip().upper()
    return not text or text in {"TBD", "TBD-1", "TBD-2", "TBD 1", "TBD 2"} or text.startswith("TBD")


def _truncate(text: str, limit: int) -> str:
    text = text or ""
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _opt(label: str, value: str, description: str | None = None) -> dict[str, str]:
    option = {"label": _truncate(label, 100), "value": _truncate(str(value), 100)}
    if description:
        option["description"] = _truncate(description, 100)
    return option


def _home_button() -> ButtonSpec:
    return ButtonSpec("🏠 HOME", custom_id="vct:nav:home", style="secondary")


# ---------------------------------------------------------------------------
# dashboard
# ---------------------------------------------------------------------------
def render_dashboard(data: dict[str, Any], *, refresh_seconds: int = 300) -> RenderedCard:
    now: datetime = data.get("now") or utc_now()
    live = data.get("live") or []
    upcoming = data.get("upcoming") or []
    results = data.get("results") or []
    events = data.get("events") or []
    delay = data.get("data_delay_minutes", 5)
    last_update = parse_dt(data.get("last_update")) if data.get("last_update") else None

    parts: list[str] = []
    parts.append("🟢 **LIVE NOW**")
    if live:
        for row in live[:3]:
            event = clean_event_name(row.get("event_name"), row.get("event_name"))
            block = [
                f"🔴 **LIVE · {event}**",
                f"**{row.get('team1_name')} {row.get('series1')} — {row.get('series2')} {row.get('team2_name')}**",
            ]
            if row.get("current_map"):
                block.append(f"Current map: **{row.get('current_map')}** · map score {row.get('current_map1')} — {row.get('current_map2')}")
            if row.get("stale"):
                block.append("⚠ Data delayed for this match.")
            parts.append("\n".join(block))
    else:
        parts.append("No live VALORANT matches from GRID right now.")

    parts.append("\n🟡 **UPCOMING MATCHES**")
    if upcoming:
        entries: list[dict[str, Any]] = []
        tbd_groups: dict[str, dict[str, Any]] = {}
        for row in upcoming[:500]:
            event = clean_event_name(row.get("event_name"), row.get("event_name"))
            if _is_tbd_name(row.get("team1_name")) or _is_tbd_name(row.get("team2_name")):
                group = tbd_groups.get(event)
                if group is not None:
                    group["count"] += 1
                    continue
                group = {"kind": "group", "event": event, "count": 1, "row": row}
                tbd_groups[event] = group
                entries.append(group)
            else:
                entries.append({"kind": "match", "event": event, "row": row})
        for entry in entries[:5]:
            row = entry["row"]
            taxonomy = row.get("taxonomy") or "Other"
            if entry["kind"] == "group":
                region = row.get("region") or "Unknown"
                parts.append(
                    f"🏆 **{entry['event']}**\n"
                    f"{entry['count']} scheduled match(es) · next {discord_time(row.get('scheduled_at'), 'F')}"
                    + (f" · {region}" if region != "Unknown" else "")
                    + f" · {taxonomy}"
                )
            else:
                fmt = str(row.get("format_short") or row.get("format_name") or "TBD").upper()
                when = parse_dt(row.get("scheduled_at"))
                date_line = when.strftime("%d %B %Y") if when else "Date TBD"
                time_line = fmt_ist(when) if when else "Time TBD"
                parts.append(
                    f"🏆 **{entry['event']}**\n"
                    f"**{row.get('team1_name')} vs {row.get('team2_name')}**\n"
                    f"📅 {date_line} · 🕒 {time_line} · 🎮 {fmt}"
                )
    else:
        parts.append("No upcoming VALORANT matches in the current discovery window. Check **Upcoming Events** for the next tournaments.")

    parts.append("\n🏆 **UPCOMING EVENTS**")
    if events:
        ordered_events = sorted(
            events,
            key=lambda e: (_type_rank(e.get("taxonomy")), str(e.get("start_date") or "9999"), str(e.get("name") or "")),
        )
        for event in ordered_events[:3]:
            start = event.get("start_date") or "TBD"
            end = event.get("end_date") or ""
            dates = f"{start} → {end}" if end and end != start else str(start)
            parts.append(
                f"🏆 **{event.get('name')}**\n"
                f"🌍 {event.get('region') or 'Unknown'} · 📅 {dates} · {event.get('taxonomy') or 'Other'}"
                + (f" · {event.get('status')}" if event.get("status") else "")
            )
    else:
        parts.append("No upcoming VALORANT events found.")

    parts.append("\n⚪ **RECENT RESULTS**")
    if results:
        for row in results[:5]:
            event = clean_event_name(row.get("event_name"), row.get("event_name"))
            when = parse_dt(row.get("scheduled_at"))
            date_text = when.strftime("%d %b") if when else ""
            winner_id = str(row.get("winner_team_id") or "")
            if winner_id and winner_id == str(row.get("team1_id") or ""):
                winner = row.get("team1_name")
            elif winner_id and winner_id == str(row.get("team2_id") or ""):
                winner = row.get("team2_name")
            else:
                winner = ""
            line = f"⚪ **{row.get('team1_name')} {row.get('series1')}–{row.get('series2')} {row.get('team2_name')}** · {event}"
            if winner:
                line += f"\n🏅 Winner: **{winner}**"
            if date_text:
                line += f" · {date_text}"
            parts.append(line)
    else:
        parts.append("No completed matches stored yet.")

    me = data.get("me")
    if me:
        parts.append("\n⭐ **MY FOLLOWING**")
        favs = me.get("favorites") or []
        if favs:
            names = [f"**{f.get('label') or f.get('key')}**" for f in favs[:6]]
            parts.append("• " + " · ".join(names))
            my_up = me.get("upcoming_favorites") or []
            if my_up:
                r = my_up[0]
                parts.append(f"• Next: **{r.get('team1_name')} vs {r.get('team2_name')}** · {discord_time(r.get('scheduled_at'), 'R')}")
            my_res = me.get("recent_favorites") or []
            if my_res:
                r = my_res[0]
                parts.append(f"• Last result: **{r.get('team1_name')} {r.get('series1')}–{r.get('series2')} {r.get('team2_name')}**")
            pick = me.get("pickem") or {}
            if pick.get("predictions"):
                parts.append(f"• Pick'em: {pick.get('points', 0)} pts · rank #{pick.get('rank', '—')}")
        else:
            parts.append("No favourites yet. Follow teams, players or events with `/vct follow`.")

    description = "\n\n".join(parts)[:DISCORD_DESC_LIMIT]
    update_text = (
        f"Last successful data update: {fmt_ist(last_update)}"
        if last_update else "Last successful data update: not recorded yet"
    )
    embed = {
        "color": DASHBOARD_COLOR,
        "title": "🏆 ARROWWEE'S VCT LIVE CENTRE",
        "description": description,
        "footer": {
            "text": (
                f"Powered by GRID Open Access · delay about {delay} min · refresh every {max(1, refresh_seconds // 60)} min · "
                f"{update_text} · Timezone: Asia/Kolkata (IST)"
            )[:2048]
        },
        "timestamp": now.isoformat(),
    }
    buttons = [
        ButtonSpec("🟢 Live", custom_id="vct:nav:live", style="danger"),
        ButtonSpec("🟡 Upcoming", custom_id="vct:nav:upcoming", style="primary"),
        ButtonSpec("⚪ Results", custom_id="vct:nav:results", style="secondary"),
        ButtonSpec("🏆 Events", custom_id="vct:nav:events", style="secondary"),
        ButtonSpec("📈 Rankings", custom_id="vct:nav:rankings", style="secondary"),
        ButtonSpec("📊 Statistics", custom_id="vct:nav:stats", style="secondary"),
        ButtonSpec("🧪 Meta", custom_id="vct:nav:meta", style="secondary"),
        ButtonSpec("🗺 Maps", custom_id="vct:nav:maps", style="secondary"),
        ButtonSpec("🎯 Pick'em", custom_id="vct:nav:pickem", style="primary"),
        ButtonSpec("⭐ My VCT", custom_id="vct:nav:me", style="secondary"),
        ButtonSpec("🛡 Teams", custom_id="vct:nav:teams", style="secondary"),
        ButtonSpec("🎯 Players", custom_id="vct:nav:players", style="secondary"),
        ButtonSpec("🔎 Search", custom_id="vct:nav:search", style="secondary"),
    ]
    card = RenderedCard(embeds=[embed], buttons=buttons)
    import hashlib
    import json
    card.hash = hashlib.sha256(
        json.dumps({"embed": embed, "buttons": [b.label + str(b.custom_id) for b in buttons]}, sort_keys=True, default=str).encode()
    ).hexdigest()
    return card


# ---------------------------------------------------------------------------
# match lists
# ---------------------------------------------------------------------------
def _match_option(row: dict[str, Any]) -> dict[str, str]:
    title = f"{row.get('team1_name')} vs {row.get('team2_name')}"
    if row.get("status") == "finished":
        title = f"{row.get('team1_name')} {row.get('series1')}-{row.get('series2')} {row.get('team2_name')}"
    return _opt(title, str(row.get("id")), clean_event_name(row.get("event_name"), row.get("event_name")))


def render_match_list(rows: list[dict[str, Any]], kind: str) -> RenderedCard:
    titles = {
        "live": ("🟢 LIVE MATCHES", LIVE_RED),
        "upcoming": ("🟡 UPCOMING MATCHES", UPCOMING_BLUE),
        "results": ("⚪ RECENT RESULTS", FINAL_GOLD),
        "schedule": ("🗓 VALORANT SCHEDULE", UPCOMING_BLUE),
    }
    title, color = titles.get(kind, ("VALORANT MATCHES", VCT_RED))
    empty = {
        "live": "No live VALORANT matches from GRID Open Access right now.",
        "upcoming": "No upcoming VALORANT matches are stored in the current discovery window. New matches appear automatically when GRID publishes them.",
        "results": "No completed matches are stored yet.",
        "schedule": "No upcoming VALORANT fixtures are stored in the current discovery window. GRID discovery runs automatically every 15 minutes.",
    }.get(kind, "No matches found.")
    if not rows:
        embed = {"color": color, "title": title, "description": empty}
        return RenderedCard(embeds=[embed], buttons=[_home_button()])

    lines: list[str] = []
    display: list[dict[str, Any]] = []
    tbd_groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        if kind in ("upcoming", "schedule") and (
            _is_tbd_name(row.get("team1_name")) or _is_tbd_name(row.get("team2_name"))
        ):
            event_name = clean_event_name(row.get("event_name"), row.get("event_name"))
            group = tbd_groups.get(event_name)
            if group is not None:
                group["count"] += 1
                continue
            group = {"kind": "group", "event": event_name, "count": 1, "row": row}
            tbd_groups[event_name] = group
            display.append(group)
        else:
            display.append({"kind": "row", "row": row})
    for entry in display[:12]:
        row = entry["row"]
        event = clean_event_name(row.get("event_name"), row.get("event_name"))
        taxonomy = row.get("taxonomy") or "Other"
        if entry["kind"] == "group":
            region = row.get("region") or "Unknown"
            lines.append(
                f"🟡 **{entry['event']}** · {entry['count']} scheduled match(es)\n"
                f"   next {discord_time(row.get('scheduled_at'), 'F')} · {region} · {taxonomy}"
            )
            continue
        if kind == "live":
            line = f"🟢 **{row.get('team1_name')} {row.get('series1')}–{row.get('series2')} {row.get('team2_name')}** · {event} · {taxonomy}"
            if row.get("current_map"):
                line += f" · Map {row.get('current_map')} ({row.get('current_map1')}–{row.get('current_map2')})"
            if row.get("stale"):
                line += " · ⚠ delayed"
        elif kind == "results":
            line = (
                f"⚪ **{row.get('team1_name')} {row.get('series1')}–{row.get('series2')} {row.get('team2_name')}** · {event}"
                f" · {taxonomy} · {str(row.get('scheduled_at') or '')[:10]}"
            )
        else:
            fmt = str(row.get("format_short") or row.get("format_name") or "Format TBD").upper()
            line = (
                f"🟡 **{row.get('team1_name')} vs {row.get('team2_name')}** · {event}\n"
                f"   {discord_time(row.get('scheduled_at'), 'F')} · {fmt} · {row.get('region')} · {taxonomy}"
            )
        lines.append(line)
    embed = {
        "color": color,
        "title": title,
        "description": _truncate("\n\n".join(lines), DISCORD_DESC_LIMIT),
        "footer": {"text": f"{len(rows)} match(es) · pick one below to open its interactive scorecard · Data: GRID Open Access"},
    }
    selects = [SelectMenuSpec("vct:pick:match", "Open a match scorecard", [_match_option(r) for r in rows[:25]])]
    buttons = [_home_button()]
    card = RenderedCard(embeds=[embed], buttons=buttons, selects=selects)
    return card


# ---------------------------------------------------------------------------
# events list
# ---------------------------------------------------------------------------
def render_events_panel(events: list[dict[str, Any]]) -> RenderedCard:
    if not events:
        embed = {
            "color": UPCOMING_BLUE,
            "title": "🏆 UPCOMING EVENTS",
            "description": "No upcoming VALORANT events found in GRID right now. Try `/vct event name:` with an event name.",
        }
        return RenderedCard(embeds=[embed], buttons=[_home_button()])
    ordered = sorted(events[:24], key=lambda e: (_type_rank(e.get("taxonomy")), str(e.get("start_date") or "9999"), str(e.get("name") or "")))
    lines = []
    options = []
    current_type = None
    for event in ordered:
        start = event.get("start_date") or "TBD"
        end = event.get("end_date") or ""
        dates = f"{start} → {end}" if end and end != start else str(start)
        region = event.get("region") or "Unknown"
        status = event.get("status") or "Scheduled"
        taxonomy = event.get("taxonomy") or "Other"
        if taxonomy != current_type:
            current_type = taxonomy
            lines.append(f"**{taxonomy.upper()}**")
        lines.append(
            f"🏆 **{event.get('name')}**\n   {dates} · 🌍 {region} · {status}"
            + (f" · {event.get('matches')} stored matches" if event.get("matches") else "")
        )
        options.append(_opt(str(event.get("name")), str(event.get("name")), f"{taxonomy} · {dates} · {region}"))
    embed = {
        "color": UPCOMING_BLUE,
        "title": "🏆 UPCOMING EVENTS",
        "description": _truncate("\n".join(lines), DISCORD_DESC_LIMIT),
        "footer": {"text": "All VALORANT events from GRID Central Data tournaments · grouped by type and region"},
    }
    card = RenderedCard(
        embeds=[embed],
        buttons=[_home_button()],
        selects=[SelectMenuSpec("vct:pick:event", "Open an event", options)],
    )
    return card


# ---------------------------------------------------------------------------
# rankings
# ---------------------------------------------------------------------------
def render_rankings_panel(rankings: dict[str, Any]) -> RenderedCard:
    region = rankings.get("region") or "World"
    rows = rankings.get("rows") or []
    lines = []
    for entry in rows:
        lines.append(
            f"**#{entry['rank']} {entry['name']}**"
            + (f" ({entry['short']})" if entry.get("short") and entry.get("short") != entry.get("name") else "")
            + f" · 🌍 {entry.get('region', 'Unknown')}\n"
            f"   Rating **{entry['rating']}** · {entry['wins']}W–{entry['losses']}L ({entry['played']} matches)"
        )
    if not lines:
        lines.append("Not enough stored finished matches for this region yet. Rankings build automatically as results are stored.")
    embed = {
        "color": ACCENT_PURPLE,
        "title": f"📈 {rankings.get('label') or 'ARROWWEE POWER RANKING'} — {region.upper()}",
        "description": _truncate("\n".join(lines), 2600),
        "fields": [
            {"name": "How this rating works", "value": _truncate(rankings.get("formula", ""), 1024), "inline": False},
            {"name": "Source note", "value": _truncate(rankings.get("note", ""), 1024), "inline": False},
        ],
        "footer": {"text": f"{rankings.get('total_teams', 0)} ranked teams · sample: stored VALORANT match results"},
    }
    options = [_opt(r, r, "Regional ranking" if r != "World" else "All stored regions") for r in analytics.REGIONS]
    card = RenderedCard(
        embeds=[embed],
        buttons=[_home_button()],
        selects=[SelectMenuSpec("vct:rank:region", "Select ranking region", options)],
    )
    return card


# ---------------------------------------------------------------------------
# team panel
# ---------------------------------------------------------------------------
TEAM_PAGES = ("overview", "upcoming", "recent", "roster", "performance", "maps", "players", "events")


def _match_line_for_team(row: dict[str, Any], team_name: str) -> str:
    event = clean_event_name(row.get("event_name"), row.get("event_name"))
    when = parse_dt(row.get("scheduled_at"))
    date_text = when.strftime("%d %b %Y") if when else "date unknown"
    status = row.get("status")
    if status == "finished":
        won = row.get("winner_team_id") and (
            (row.get("winner_team_id") == row.get("team1_id") and team_name.lower() in str(row.get("team1_name")).lower())
            or (row.get("winner_team_id") == row.get("team2_id") and team_name.lower() in str(row.get("team2_name")).lower())
        )
        mark = "✅ W" if won else "❌ L"
        return (
            f"{mark} · **{row.get('team1_name')} {row.get('series1')}–{row.get('series2')} {row.get('team2_name')}**\n"
            f"   {event} · {date_text} · ID `{row.get('id')}`"
        )
    return (
        f"{status_indicator(str(status))} **{row.get('team1_name')} vs {row.get('team2_name')}** · {format_status(str(status))}\n"
        f"   {event} · {discord_time(row.get('scheduled_at'), 'F')} · {fmt_utc(row.get('scheduled_at'))}"
    )


def render_team_panel(profile: dict[str, Any], page: str = "overview", *, roster: dict[str, Any] | None = None, is_favorite: bool = False) -> RenderedCard:
    name = str(profile.get("name") or "Team")
    color = VCT_RED
    base_desc = f"🏆 **{name}**"
    if profile.get("short"):
        base_desc += f" ({profile['short']})"
    if profile.get("region") and profile.get("region") != "Unknown":
        base_desc += f" · 🌍 {profile['region']}"

    if page == "upcoming":
        rows = profile.get("upcoming") or []
        body = "\n\n".join(_match_line_for_team(r, name) for r in rows[:10]) if rows else (
            "No upcoming VALORANT matches are stored for this team in the current discovery window.\n"
            "GRID may list future fixtures with TBD teams before qualification is complete."
        )
        embed = {"color": color, "title": f"🛡 {name} — UPCOMING MATCHES", "description": _truncate(body, DISCORD_DESC_LIMIT)}
    elif page == "recent":
        rows = profile.get("recent") or []
        body = "\n\n".join(_match_line_for_team(r, name) for r in rows[:10]) if rows else "No completed matches are stored for this team yet."
        embed = {"color": color, "title": f"🛡 {name} — RECENT MATCHES", "description": _truncate(body, DISCORD_DESC_LIMIT),
                 "footer": {"text": "Stored VALORANT results from GRID · button IDs open each match in /vct match"}}
    elif page == "roster":
        block = [f"**{name} — ROSTER**", ""]
        if roster and roster.get("available"):
            block.append(f"GRID lists **{roster.get('total', len(roster.get('players') or []))}** players linked to this team:")
            block.append("")
            for p in roster.get("players") or []:
                roles = f" · {', '.join(p['roles'])}" if p.get("roles") else ""
                block.append(f"• **{p.get('nickname')}**{roles}")
            block.append("")
            block.append("Source: GRID Central Data player-team links. GRID Open Access does not provide starter, substitute or coaching status, so this is a linked roster, not a confirmed starting five.")
        else:
            block.append((roster or {}).get("reason") or "Roster data is unavailable right now.")
            block.append("ArrowWee's does not invent rosters from old match data.")
        embed = {"color": color, "title": f"🛡 {name} — ROSTER", "description": _truncate("\n".join(block), DISCORD_DESC_LIMIT)}
    elif page == "performance":
        lines = [
            base_desc,
            f"**Record (stored matches):** {profile.get('wins', 0)}W–{profile.get('losses', 0)}L"
            + (f" ({profile.get('win_rate')}%)" if profile.get("win_rate") is not None else ""),
            f"**Recent form:** {' '.join(profile.get('form') or []) or '—'}",
        ]
        ft = profile.get("form_timeline") or {}
        if ft.get("streak") and ft["streak"] != "—":
            lines.append(f"**Current streak:** {ft['streak']} · **Stored series:** {ft.get('total', '—')}")
        months = ft.get("months") or []
        if months:
            lines.append("**Monthly form (last 12 months with matches):** " + " · ".join(f"{m['month']}: {m['wins']}W–{m['losses']}L" for m in months[-6:]))
        if profile.get("rank"):
            lines.append(f"**ArrowWee's Power Ranking:** #{profile['rank']} · {profile['rating']} rating ({profile.get('rating_total_teams', 0)} teams)")
        map_stats = profile.get("map_stats") or {}
        if map_stats:
            lines.append("\n**Map performance:**")
            for map_name, stats in sorted(map_stats.items(), key=lambda kv: -kv[1]["played"]):
                diff = stats["rounds_won"] - stats["rounds_lost"]
                lines.append(f"• **{map_name}**: {stats['wins']}W–{stats['losses']}L · rounds {stats['rounds_won']}–{stats['rounds_lost']} ({diff:+d})")
        rated = [(k, v) for k, v in map_stats.items() if v.get("played", 0) >= 3]
        if rated:
            best = sorted(rated, key=lambda kv: -(kv[1]["wins"] / kv[1]["played"]))[:3]
            worst = sorted(rated, key=lambda kv: (kv[1]["wins"] / kv[1]["played"]))[:3]
            lines.append("**Best maps (min 3 maps):** " + ", ".join(f"{k} {round(v['wins']/v['played']*100,1)}%" for k, v in best))
            lines.append("**Weakest maps (min 3 maps):** " + ", ".join(f"{k} {round(v['wins']/v['played']*100,1)}%" for k, v in worst))
        events = profile.get("events") or {}
        if events:
            lines.append("\n**Events:** " + ", ".join(f"{clean_event_name(k)} ({v})" for k, v in sorted(events.items(), key=lambda kv: -kv[1])[:6]))
        embed = {"color": color, "title": f"🛡 {name} — PERFORMANCE", "description": _truncate("\n".join(lines), DISCORD_DESC_LIMIT),
                 "footer": {"text": "Calculated from stored GRID results · Power Ranking is proprietary, not official"}}
    elif page == "maps":
        map_stats = profile.get("map_stats") or {}
        if map_stats:
            lines = ["**Map statistics (stored finished matches)**", ""]
            for map_name, stats in sorted(map_stats.items(), key=lambda kv: (-kv[1]["played"], kv[0])):
                win_rate = round(stats["wins"] / stats["played"] * 100, 1) if stats["played"] else 0
                lines.append(
                    f"• **{map_name}** — {stats['played']} maps · {stats['wins']}W–{stats['losses']}L ({win_rate}%) · "
                    f"rounds {stats['rounds_won']}–{stats['rounds_lost']}"
                )
            body = "\n".join(lines)
        else:
            body = "No stored map results for this team yet."
        embed = {"color": color, "title": f"🛡 {name} — MAP STATS", "description": _truncate(body, DISCORD_DESC_LIMIT)}
    elif page == "players":
        players = profile.get("players") or []
        if players:
            lines = ["**Player statistics from stored matches**", ""]
            for p in players[:12]:
                lines.append(
                    f"• **{p['name']}** — {p['maps']} maps · K/D {p['kd'] if p['kd'] is not None else '—'} · "
                    f"ADR {p['adr'] if p['adr'] is not None else '—'} · K/D/A {p['kills']}/{p['deaths']}/{p['assists']} · "
                    f"top agent {p['top_agent']}"
                )
            body = "\n".join(lines)
        else:
            body = "No stored player statistics for this team yet."
        embed = {"color": color, "title": f"🛡 {name} — PLAYER STATISTICS", "description": _truncate(body, DISCORD_DESC_LIMIT),
                 "footer": {"text": "Calculated from stored GRID Series State player rows · ADR = damage / rounds"}}
    elif page == "events":
        events = profile.get("events") or {}
        if events:
            body = "\n".join(
                f"🏆 **{clean_event_name(event)}** — {count} stored match(es)"
                for event, count in sorted(events.items(), key=lambda kv: -kv[1])
            )
        else:
            body = "No stored events for this team yet."
        embed = {"color": color, "title": f"🛡 {name} — EVENTS", "description": _truncate(body, DISCORD_DESC_LIMIT)}
    else:  # overview
        lines = [base_desc]
        if profile.get("no_stored_matches"):
            lines.append("\nNo stored VALORANT matches for this team yet. Basic identity comes from GRID Central Data; statistics will fill in as matches are stored.")
        else:
            lines.append(
                f"\n**Record:** {profile.get('wins', 0)}W–{profile.get('losses', 0)}L"
                + (f" ({profile.get('win_rate')}% win rate)" if profile.get("win_rate") is not None else "")
                + f" · **Recent form:** {' '.join(profile.get('form') or []) or '—'}"
            )
            played = int(profile.get("played") or 0)
            maps_total = sum(int(v.get("played") or 0) for v in (profile.get("map_stats") or {}).values())
            map_wins = sum(int(v.get("wins") or 0) for v in (profile.get("map_stats") or {}).values())
            lines.append(
                f"**All stored matches:** {played} series · {maps_total} maps"
                + (f" · map win rate {round(map_wins / maps_total * 100, 1)}%" if maps_total else "")
            )
            if profile.get("all_time_played") and profile.get("all_time_played") != played:
                lines.append(f"**All-time stored series:** {profile['all_time_played']} (a filter is active)")
            flt = profile.get("filters") or {}
            active = [f"{k}={v}" for k, v in flt.items() if v and v != "all"]
            if active:
                lines.append("**Filter:** " + ", ".join(active))
            if profile.get("rank"):
                lines.append(f"**ArrowWee's Power Ranking:** #{profile['rank']} ({profile['rating']} rating) — proprietary, not official")
            upcoming = profile.get("upcoming") or []
            recent = profile.get("recent") or []
            if upcoming:
                r = upcoming[0]
                lines.append(f"**Next match:** {r.get('team1_name')} vs {r.get('team2_name')} · {discord_time(r.get('scheduled_at'), 'F')}")
            if recent:
                r = recent[0]
                lines.append(f"**Last result:** {r.get('team1_name')} {r.get('series1')}–{r.get('series2')} {r.get('team2_name')} · {clean_event_name(r.get('event_name'))} · {str(r.get('scheduled_at') or '')[:10]}")
            lines.append("\nUse the buttons below for upcoming matches, results, roster, performance, map stats and comparison. The Roster button fetches GRID player-team links on demand.")
        body = "\n".join(lines)
        embed = {"color": color, "title": f"🛡 {name} — TEAM PROFILE", "description": _truncate(body, DISCORD_DESC_LIMIT),
                 "footer": {"text": "Data: GRID Open Access · stored VALORANT matches"}}
    if profile.get("logo"):
        embed["thumbnail"] = {"url": profile["logo"]}
    sample_note = profile.get("sample_note") or "Historical data coverage is loading."
    embed["fields"] = [
        {"name": "Data coverage", "value": _truncate(sample_note + " Team statistics are not official league tables.", 1024), "inline": False}
    ] if page in ("overview", "performance", "maps", "players") else []

    buttons = [
        ButtonSpec("Overview", custom_id="vct:teamnav:overview", style="primary" if page == "overview" else "secondary"),
        ButtonSpec("Upcoming", custom_id="vct:teamnav:upcoming", style="primary" if page == "upcoming" else "secondary"),
        ButtonSpec("Previous", custom_id="vct:teamnav:recent", style="primary" if page == "recent" else "secondary"),
        ButtonSpec("Roster", custom_id="vct:teamnav:roster", style="primary" if page == "roster" else "secondary"),
        ButtonSpec("Performance", custom_id="vct:teamnav:performance", style="primary" if page == "performance" else "secondary"),
        ButtonSpec("Map Stats", custom_id="vct:teamnav:maps", style="primary" if page == "maps" else "secondary"),
        ButtonSpec("Player Stats", custom_id="vct:teamnav:players", style="primary" if page == "players" else "secondary"),
        ButtonSpec("Compare", custom_id="vct:teamnav:compare", style="secondary"),
        ButtonSpec("✅ Following" if is_favorite else "➕ Follow Team", custom_id="vct:teamnav:follow", style="success" if not is_favorite else "secondary"),
    ]
    card = RenderedCard(embeds=[embed], buttons=buttons)
    import hashlib
    card.hash = hashlib.sha256(f"team:{name}:{page}".encode()).hexdigest()
    return card


# ---------------------------------------------------------------------------
# player panel
# ---------------------------------------------------------------------------
PLAYER_PAGES = ("overview", "recent", "performance", "agents", "maps", "teams", "events")


def _metric_text(m: dict[str, Any]) -> str:
    def val(key: str, suffix: str = "") -> str:
        v = m.get(key)
        return "—" if v is None else f"{v}{suffix}"
    return (
        f"**Maps:** {m.get('maps', 0)} · **Matches:** {m.get('matches', 0)} · **Rounds:** {m.get('rounds', 0)}\n"
        f"**K/D/A:** {m.get('kills', 0)} / {m.get('deaths', 0)} / {m.get('assists', 0)}\n"
        f"**K/D:** {val('kd')} · **ADR:** {val('adr')} · **KPR:** {val('kpr')} · **APR:** {val('apr')}\n"
        f"**FK maps:** {m.get('first_kills', 0)} ({val('fk_per_map')} per map) · **HS count:** {m.get('headshots', 0)} (raw) · **Top agent:** {m.get('top_agent', '—')}"
    )


def render_player_panel(profile: dict[str, Any], page: str = "overview", *, is_favorite: bool = False) -> RenderedCard:
    name = str(profile.get("name") or "Player")
    color = ACCENT_PURPLE
    metrics = profile.get("metrics") or {}
    header = f"🎯 **{name}**"
    current_team = profile.get("current_team") or profile.get("team") or "Unknown"
    if current_team and current_team != "Unknown":
        header += f" · **{current_team}**"

    if page == "recent":
        recent = profile.get("recent") or []
        if recent:
            shown = recent[:25]
            lines = [f"**Recent stored match appearances** ({len(shown)} of {profile.get('total_matches', len(recent))} stored matches)", ""]
            for r in shown:
                adr = "—" if r.get("adr") is None else f"{r['adr']:.1f}"
                kd = "—" if r.get("kd") is None else f"{r['kd']:.2f}"
                mark = f"{r['result']} · " if r.get("result") else ""
                lines.append(
                    f"• `{r.get('match_id')}` · {str(r.get('scheduled_at') or '')[:10]} · {mark}"
                    f"**{r.get('team1_name')} {r.get('series1')}–{r.get('series2')} {r.get('team2_name')}**\n"
                    f"   K/D/A {r.get('kills')}/{r.get('deaths')}/{r.get('assists')} · ADR {adr} · K/D {kd} · {r.get('maps')} map(s)"
                )
            if len(recent) > len(shown):
                lines.append(f"\nShowing {len(shown)} most recent. Use `/vct player name: recent: All` for the full list.")
            body = "\n".join(lines)
        else:
            body = "No stored match statistics for this player yet. Use `/vct match <id>` to view a match scorecard."
        embed = {"color": color, "title": f"🎯 {name} — RECENT MATCHES", "description": _truncate(body, DISCORD_DESC_LIMIT)}
    elif page == "performance":
        ins = profile.get("insights") or {}
        insight_text = ""
        if ins:
            form = ins.get("form")
            cons = ins.get("consistency")
            fd = ins.get("form_detail") or {}
            insight_text = (
                f"\n\n**ARROWWEE'S PLAYER FORM:** {form if form is not None else 'not enough sample (needs 5 matches)'}"
                f" · last {fd.get('matches', 0)} matches · K/D {fd.get('kd', '—')} · ADR {fd.get('adr', '—')} · win rate {fd.get('win_rate', '—')}%"
                f"\n**Consistency Index:** {cons if cons is not None else 'not enough sample (needs 10 maps)'} · last 50 maps"
                "\nForm = 100 x (0.35 x min(KD/2,1) + 0.35 x min(ADR/200,1) + 0.30 x win rate); without ADR data: 0.55 KD + 0.45 win rate."
                "\nConsistency = 100 x (1 - min(1, std/mean)) of per-map impact (kills + 0.5 assists - deaths). Both are proprietary ArrowWee's metrics, not official."
            )
        body = (
            f"{header}\n\n{_metric_text(metrics)}{insight_text}\n\n"
            "K/D = kills / deaths · ADR = damage dealt / rounds · KPR = kills / rounds · APR = assists / rounds.\n"
            "HS is the raw GRID headshot count, not a headshot-kill percentage.\n"
            "ACS, KAST, Rating, first deaths and clutches are not provided by GRID Open Access, so they are not shown.\n"
            f"This profile: {metrics.get('matches', 0)} stored finished match(es), {metrics.get('maps', 0)} map(s), {metrics.get('rounds', 0)} rounds.\n"
            f"{profile.get('sample_note') or 'Historical data coverage is loading.'}"
        )
        embed = {"color": color, "title": f"🎯 {name} — PERFORMANCE", "description": _truncate(body, DISCORD_DESC_LIMIT),
                 "footer": {"text": "Calculated from stored GRID Series State player rows"}}
    elif page == "agents":
        agents = profile.get("agents") or []
        if agents:
            lines = ["**Agent pool (stored matches)**", ""]
            for a in agents[:12]:
                adr = "—" if a.get("adr") is None else f"{a['adr']:.1f}"
                kd = "—" if a.get("kd") is None else f"{a['kd']:.2f}"
                usage = f" · {a.get('usage')}% of maps" if a.get("usage") is not None else ""
                wr = f" · win rate {a.get('win_rate')}%" if a.get("win_rate") is not None else ""
                lines.append(
                    f"• **{a['agent']}** — {a['maps']} map(s){usage}{wr} · ADR {adr} · K/D {kd} · "
                    f"K/D/A {a['kills']}/{a['deaths']}/{a['assists']}"
                )
            body = "\n".join(lines)
        else:
            body = "No stored agent data for this player yet."
        embed = {"color": color, "title": f"🎯 {name} — AGENT POOL", "description": _truncate(body, DISCORD_DESC_LIMIT)}
    elif page == "maps":
        maps = profile.get("maps") or []
        if maps:
            lines = ["**Map performance (stored matches)**", ""]
            for m in maps[:16]:
                adr = "—" if m.get("adr") is None else f"{m['adr']:.1f}"
                kd = "—" if m.get("kd") is None else f"{m['kd']:.2f}"
                wr = f" · win rate {m.get('win_rate')}%" if m.get("win_rate") is not None else ""
                lines.append(
                    f"• **{m['map_name']}** — {m['maps']} map(s){wr} · ADR {adr} · K/D {kd} · "
                    f"K/D/A {m['kills']}/{m['deaths']}/{m['assists']}"
                )
            body = "\n".join(lines)
        else:
            body = "No stored map data for this player yet."
        embed = {"color": color, "title": f"🎯 {name} — MAP PERFORMANCE", "description": _truncate(body, DISCORD_DESC_LIMIT)}
    elif page == "teams":
        lines = [f"**Current team (GRID):** {current_team or 'Unknown'}", ""]
        career = profile.get("career_teams") or []
        if career:
            lines.append("**Teams seen in stored GRID matches**")
            for t in career[:12]:
                lines.append(f"• **{t['team']}** — {t['matches']} stored match(es) · {t['first_seen']} → {t['last_seen']}")
            lines.append("\nThis is a match-history list, not a complete transfer history. GRID Open Access does not provide a verified full career list.")
        else:
            lines.append("No stored team history for this player yet.")
        embed = {"color": color, "title": f"🎯 {name} — TEAMS", "description": _truncate("\n".join(lines), DISCORD_DESC_LIMIT)}
    elif page == "events":
        events = profile.get("events") or []
        if events:
            body = "\n".join(f"🏆 **{clean_event_name(e['event'])}** — {e['matches']} stored match(es)" for e in events[:12])
            body += "\n\nEvent placements and trophies are not provided by GRID Open Access; only appearances in stored matches are listed."
        else:
            body = "No stored event appearances for this player yet. Placements are not provided by GRID Open Access."
        embed = {"color": color, "title": f"🎯 {name} — EVENT HISTORY", "description": _truncate(body, DISCORD_DESC_LIMIT)}
    else:  # overview
        lines = [header, ""]
        if profile.get("no_stored_matches"):
            lines.append("No stored match statistics for this player yet. Basic identity comes from GRID Central Data; statistics will appear as matches are stored.")
        else:
            lines.append(_metric_text(metrics))
            rec = profile.get("record") or {}
            lines.append(
                f"**Record:** {rec.get('wins', 0)}W–{rec.get('losses', 0)}L"
                + (f" ({rec.get('win_rate')}% win rate)" if rec.get("win_rate") is not None else "")
                + f" · **First seen:** {profile.get('first_seen') or '—'} · **Last seen:** {profile.get('last_seen') or '—'}"
            )
            flt = profile.get("filters") or {}
            active = [f"{k}={v}" for k, v in flt.items() if v and v != "all"]
            if active:
                lines.append("**Filter:** " + ", ".join(active))
            lines.append("")
            lines.append(profile.get("sample_note") or "Historical data coverage is loading.")
        lines.append("")
        lines.append("GRID Open Access does not provide real name, country, age or profile photo; those fields are not shown.")
        lines.append("Use the buttons below for recent matches, performance, agent pool, map performance, teams, events and comparison.")
        embed = {"color": color, "title": f"🎯 {name} — PLAYER PROFILE", "description": _truncate("\n".join(lines), DISCORD_DESC_LIMIT),
                 "footer": {"text": "Data: GRID Open Access · stored VALORANT matches"}}
    embed["fields"] = []
    buttons = [
        ButtonSpec("Overview", custom_id="vct:playernav:overview", style="primary" if page == "overview" else "secondary"),
        ButtonSpec("Recent", custom_id="vct:playernav:recent", style="primary" if page == "recent" else "secondary"),
        ButtonSpec("Performance", custom_id="vct:playernav:performance", style="primary" if page == "performance" else "secondary"),
        ButtonSpec("Agent Pool", custom_id="vct:playernav:agents", style="primary" if page == "agents" else "secondary"),
        ButtonSpec("Maps", custom_id="vct:playernav:maps", style="primary" if page == "maps" else "secondary"),
        ButtonSpec("Teams", custom_id="vct:playernav:teams", style="primary" if page == "teams" else "secondary"),
        ButtonSpec("Events", custom_id="vct:playernav:events", style="primary" if page == "events" else "secondary"),
        ButtonSpec("Compare", custom_id="vct:playernav:compare", style="secondary"),
        ButtonSpec("✅ Following" if is_favorite else "➕ Follow Player", custom_id="vct:playernav:follow", style="success" if not is_favorite else "secondary"),
    ]
    card = RenderedCard(embeds=[embed], buttons=buttons)
    import hashlib
    card.hash = hashlib.sha256(f"player:{name}:{page}".encode()).hexdigest()
    return card


# ---------------------------------------------------------------------------
# event panel
# ---------------------------------------------------------------------------
EVENT_PAGES = ("overview", "schedule", "bracket", "standings", "teams", "results", "statistics", "broadcasts")


def render_event_panel(data: dict[str, Any], page: str = "overview", *, streams: dict[str, Any] | None = None) -> RenderedCard:
    name = str(data.get("name") or "VCT Event")
    color = UPCOMING_BLUE
    region = data.get("region") or "Unknown"

    if page == "schedule":
        schedule = data.get("schedule") or []
        if schedule:
            lines = []
            for item in schedule[:18]:
                when = parse_dt(item.get("scheduled_at"))
                date_text = discord_time(when, "F") if when else "time TBD"
                fmt = str(item.get("format_short") or item.get("format_name") or "").upper()
                lines.append(
                    f"• **{item.get('team1_name')} vs {item.get('team2_name')}** · {date_text}"
                    + (f" · {fmt}" if fmt else "")
                    + (f" · `{item.get('id')}`" if item.get("id") else "")
                )
            body = "\n".join(lines)
            body += "\n\nSchedule comes from stored GRID series and GRID Central Data tournament series. Times are official scheduled start times."
        else:
            body = "No schedule entries found yet for this event. GRID may not have published fixtures, or they are outside the stored window."
        embed = {"color": color, "title": f"🏆 {name} — SCHEDULE", "description": _truncate(body, DISCORD_DESC_LIMIT)}
    elif page == "bracket":
        body = (
            "**Bracket data is not available.**\n\n"
            "GRID Open Access does not provide a tournament bracket graph (round paths, seeds or advancement links). "
            "ArrowWee's does not draw a guessed bracket because fake paths would be misleading.\n\n"
            "Use **Schedule**, **Results** and **Standings** for verified event information."
        )
        embed = {"color": color, "title": f"🏆 {name} — BRACKET", "description": body}
    elif page == "standings":
        standings = data.get("standings") or []
        if standings:
            lines = ["**Derived event standings (stored finished matches)**", ""]
            for s in standings[:20]:
                lines.append(
                    f"**#{s['position']} {s['name']}** — {s['wins']}W–{s['losses']}L · "
                    f"map diff {s['map_diff']:+d} ({s['map_wins']}–{s['map_losses']}) · {s['played']} match(es)"
                )
            body = "\n".join(lines) + "\n\nCalculated from stored finished GRID match results in this event. This is not an official standings table and does not apply tiebreakers."
        else:
            body = "No stored finished results for this event yet, so no standings can be derived."
        embed = {"color": color, "title": f"🏆 {name} — STANDINGS", "description": _truncate(body, DISCORD_DESC_LIMIT),
                 "footer": {"text": "Derived table · GRID Open Access does not provide official tournament standings"}}
    elif page == "teams":
        teams = data.get("tournament_teams") or []
        if teams:
            names = [f"• **{t.get('name')}**" + (f" ({t.get('short')})" if t.get("short") and t.get("short") != t.get("name") else "") for t in teams]
            body = f"**Participating teams (GRID tournament data) — {len(teams)}**\n\n" + "\n".join(names)
        else:
            stored_teams = data.get("teams") or []
            if stored_teams:
                body = "**Teams seen in stored event matches**\n\n" + "\n".join(f"• **{t['name']}** ({t['played']} stored matches)" for t in stored_teams)
            else:
                body = "No participating teams are available for this event yet."
        embed = {"color": color, "title": f"🏆 {name} — TEAMS", "description": _truncate(body, DISCORD_DESC_LIMIT)}
    elif page == "results":
        finished = data.get("finished") or []
        if finished:
            lines = []
            for row in finished[:18]:
                lines.append(
                    f"⚪ **{row.get('team1_name')} {row.get('series1')}–{row.get('series2')} {row.get('team2_name')}** · "
                    f"{str(row.get('scheduled_at') or '')[:10]} · `{row.get('id')}`"
                )
            body = "\n".join(lines)
        else:
            body = "No stored finished results for this event yet. Completed matches are stored automatically when GRID publishes them."
        embed = {"color": color, "title": f"🏆 {name} — RESULTS", "description": _truncate(body, DISCORD_DESC_LIMIT)}
    elif page == "statistics":
        players = data.get("top_players") or []
        if players:
            lines = ["**Top stored performers in this event (by ADR)**", ""]
            for p in players[:12]:
                adr = "—" if p.get("adr") is None else f"{p['adr']:.1f}"
                kd = "—" if p.get("kd") is None else f"{p['kd']:.2f}"
                lines.append(
                    f"• **{p['name']}** ({p.get('team', '—')}) — {p.get('maps', 0)} map(s) · ADR {adr} · K/D {kd} · K/D/A {p.get('kills')}/{p.get('deaths')}/{p.get('assists')}"
                )
            body = "\n".join(lines) + "\n\nCalculated from stored GRID Series State maps in this event. Minimum map sample is not enforced on this short list."
        else:
            body = "No stored player statistics for this event yet."
        embed = {"color": color, "title": f"🏆 {name} — STATISTICS", "description": _truncate(body, DISCORD_DESC_LIMIT)}
    elif page == "broadcasts":
        streams = streams or {}
        regions = streams.get("regions") or {}
        region_cfg = regions.get(region) or {}
        if not region_cfg and region not in regions:
            region_cfg = regions.get("International") or {}
        lines = ["**Official broadcast destinations**", ""]
        if region_cfg.get("twitch"):
            lines.append(f"• Twitch: {region_cfg['twitch']}")
        if region_cfg.get("youtube"):
            lines.append(f"• YouTube: {region_cfg['youtube']}")
        if not region_cfg:
            lines.append("No verified official broadcast link is configured for this region.")
        lines.append("")
        lines.append("Only official VALORANT Esports channels from the bot's verified stream list are shown. Match-specific streams supplied by GRID are used when present. No stream URL is guessed.")
        embed = {"color": color, "title": f"🏆 {name} — BROADCASTS", "description": _truncate("\n".join(lines), DISCORD_DESC_LIMIT)}
        links = []
        if region_cfg.get("twitch"):
            links.append(ButtonSpec("📺 WATCH ON TWITCH", url=region_cfg["twitch"], style="link"))
        if region_cfg.get("youtube"):
            links.append(ButtonSpec("▶ WATCH ON YOUTUBE", url=region_cfg["youtube"], style="link"))
        return _event_card(embed, name, page, extra_buttons=links)
    else:  # overview
        lines = [f"🏆 **{name}**"]
        if data.get("start") or data.get("end"):
            lines.append(f"📅 **Dates:** {data.get('start') or 'TBD'} → {data.get('end') or 'TBD'}")
        lines.append(f"🌍 **Region:** {region} · **Type:** {data.get('taxonomy') or 'VCT'}")
        lines.append(f"📍 **Status:** {data.get('status') or 'Scheduled'}")
        if data.get("prize_pool") is not None:
            try:
                lines.append(f"💰 **Prize pool (GRID):** ${float(data['prize_pool']):,.0f}")
            except (TypeError, ValueError):
                pass
        tournament_teams = data.get("tournament_teams") or []
        if tournament_teams:
            lines.append(f"🛡 **Teams:** {len(tournament_teams)}")
        stored_rows = data.get("rows") or []
        if stored_rows:
            lines.append(f"📊 **Stored matches:** {len(stored_rows)} ({len(data.get('finished') or [])} finished, {len(data.get('upcoming') or [])} upcoming, {len(data.get('live') or [])} live)")
        else:
            lines.append("📊 **Stored matches:** none yet for this event.")
        lines.append("")
        lines.append("Use the buttons below for schedule, bracket status, standings, teams, results, statistics and broadcasts.")
        embed = {"color": color, "title": f"🏆 {name} — EVENT", "description": _truncate("\n".join(lines), DISCORD_DESC_LIMIT),
                 "footer": {"text": "Data: GRID Open Access · bracket paths and official standings are not provided by GRID"}}
    return _event_card(embed, name, page)


def _event_card(embed: dict[str, Any], name: str, page: str, *, extra_buttons: list[ButtonSpec] | None = None) -> RenderedCard:
    labels = [
        ("overview", "Overview"), ("schedule", "Schedule"), ("bracket", "Bracket"), ("standings", "Standings"),
        ("teams", "Teams"), ("results", "Results"), ("statistics", "Statistics"), ("broadcasts", "Broadcasts"),
    ]
    buttons = [
        ButtonSpec(label, custom_id=f"vct:eventnav:{key}", style="primary" if page == key else "secondary")
        for key, label in labels
    ]
    if extra_buttons:
        buttons.extend(extra_buttons)
    card = RenderedCard(embeds=[embed], buttons=buttons)
    import hashlib
    card.hash = hashlib.sha256(f"event:{name}:{page}".encode()).hexdigest()
    return card


# ---------------------------------------------------------------------------
# stats panel
# ---------------------------------------------------------------------------
def render_stats_panel(result: dict[str, Any]) -> RenderedCard:
    filters = result.get("filters") or {}
    rows = result.get("rows") or []
    lines = []
    if rows:
        for idx, row in enumerate(rows[:15], start=1):
            value = row.get("value")
            value_text = f"{value:.2f}" if isinstance(value, float) else str(value)
            extra = ""
            if result.get("metric") == "agent_usage":
                extra = f" · {row.get('maps')} maps · ADR {row.get('adr') if row.get('adr') is not None else '—'} · K/D {row.get('kd') if row.get('kd') is not None else '—'}"
            else:
                extra = f" · {row.get('maps')} maps · {row.get('team')} · agent {row.get('agents')}"
            lines.append(f"**#{idx} {row.get('name')}** — {result.get('metric_label')}: **{value_text}**{extra}")
    else:
        lines.append(
            "No players meet the sample requirement for these filters yet. "
            f"Minimum sample: {result.get('min_maps', 2)} maps. Try widening the filters or lowering `VCT_STATS_MIN_MAPS`."
        )
    filter_line = (
        f"Region: {filters.get('region', 'All')} · Map: {filters.get('map', 'All')} · Agent: {filters.get('agent', 'All')} · "
        f"Period: {'All stored' if not filters.get('days') else str(filters.get('days')) + ' days'}"
    )
    embed = {
        "color": ACCENT_PURPLE,
        "title": f"📊 STATISTICS EXPLORER — {result.get('metric_label')}",
        "description": _truncate("\n".join(lines), 2600),
        "fields": [
            {"name": "Filters", "value": filter_line[:1024] or "All", "inline": False},
            {"name": "Formula and sample", "value": _truncate(
                f"{result.get('formula', '')}\nSample: {result.get('total_players', 0)} player(s) from {result.get('matches', 0)} stored finished match(es), minimum {result.get('min_maps', 2)} maps per player.",
                1024,
            ), "inline": False},
            {"name": "Data coverage", "value": _truncate(result.get("sample_note") or "Historical data coverage is loading.", 1024), "inline": False},
            {"name": "Data limits", "value": "ACS, KAST, Rating, headshot-kill % and clutch stats are not provided by GRID Open Access and are not calculated. HS counts are raw GRID headshot counts.", "inline": False},
        ],
        "footer": {"text": "Calculated from stored GRID Series State player rows"},
    }
    return RenderedCard(embeds=[embed])


# ---------------------------------------------------------------------------
# comparisons
# ---------------------------------------------------------------------------
def render_compare_teams_panel(data: dict[str, Any]) -> RenderedCard:
    a, b = data.get("a"), data.get("b")
    if not a and not b:
        embed = {"color": VCT_RED, "title": "⚔ TEAM COMPARISON", "description": "Neither team was found in stored matches or GRID."}
        return RenderedCard(embeds=[embed], buttons=[_home_button()])
    fields = []
    for team in (a, b):
        if not team:
            fields.append({"name": "Team not found", "value": "No stored matches or GRID team found for this name.", "inline": False})
            continue
        lines = [
            f"Record: **{team['wins']}W–{team['losses']}L**" + (f" ({team['win_rate']}%)" if team.get("win_rate") is not None else ""),
            f"Power Ranking: #{team['rank']} ({team['rating']})" if team.get("rank") else "Power Ranking: unranked",
            f"Form: {' '.join(team.get('form') or []) or '—'}",
        ]
        map_stats = team.get("map_stats") or {}
        if map_stats:
            best = sorted(map_stats.items(), key=lambda kv: (-(kv[1]["played"]), kv[0]))[:4]
            lines.append("Maps: " + " · ".join(f"{m} {s['wins']}W–{s['losses']}L" for m, s in best))
        fields.append({
            "name": f"🛡 {team['name']}",
            "value": _truncate("\n".join(lines), 1024),
            "inline": True,
        })
    h2h = data.get("head_to_head") or []
    h2h_text = "\n".join(
        f"• {str(r.get('scheduled_at') or '')[:10]} · {r.get('team1_name')} {r.get('series1')}–{r.get('series2')} {r.get('team2_name')} · {clean_event_name(r.get('event_name'))}"
        for r in h2h
    ) or "No stored head-to-head matches between these teams."
    fields.append({"name": "Head-to-head (stored matches)", "value": _truncate(h2h_text, 1024), "inline": False})
    embed = {
        "color": VCT_RED,
        "title": "⚔ TEAM COMPARISON",
        "description": "Side-by-side comparison from stored GRID results. No predictions are made; sample sizes differ by team.",
        "fields": fields[:25],
        "footer": {"text": "Calculated from stored VALORANT matches · Power Ranking is proprietary, not official"},
    }
    return RenderedCard(embeds=[embed], buttons=[_home_button()])


def render_compare_players_panel(data: dict[str, Any]) -> RenderedCard:
    a, b = data.get("a"), data.get("b")
    if not a and not b:
        embed = {"color": ACCENT_PURPLE, "title": "🎯 PLAYER COMPARISON", "description": "Neither player was found in stored match statistics or GRID."}
        return RenderedCard(embeds=[embed], buttons=[_home_button()])
    fields = []
    for player in (a, b):
        if not player:
            fields.append({"name": "Player not found", "value": "No stored player statistics or GRID player found for this name.", "inline": False})
            continue
        m = player.get("metrics") or {}
        lines = [
            f"Team: **{m.get('team', 'Unknown')}** · Maps: {m.get('maps', 0)} · Rounds: {m.get('rounds', 0)}",
            f"K/D/A: {m.get('kills', 0)} / {m.get('deaths', 0)} / {m.get('assists', 0)}",
            f"K/D: **{m.get('kd') if m.get('kd') is not None else '—'}** · ADR: **{m.get('adr') if m.get('adr') is not None else '—'}**",
            f"KPR: {m.get('kpr') if m.get('kpr') is not None else '—'} · APR: {m.get('apr') if m.get('apr') is not None else '—'}",
            f"FK maps: {m.get('first_kills', 0)} · HS count: {m.get('headshots', 0)} (raw) · Top agent: {m.get('top_agent', '—')}",
        ]
        fields.append({"name": f"🎯 {player['name']}", "value": _truncate("\n".join(lines), 1024), "inline": True})
    shared = data.get("shared_matches") or []
    fields.append({
        "name": "Shared stored matches",
        "value": (f"{len(shared)} shared stored match(es): " + ", ".join(f"`{m}`" for m in shared[:8])) if shared else "No shared stored matches.",
        "inline": False,
    })
    fields.append({
        "name": "Sample note",
        "value": "Metrics are calculated only from stored finished GRID maps. If sample sizes differ, compare cautiously. ACS, KAST and Rating are not provided by GRID Open Access.",
        "inline": False,
    })
    embed = {
        "color": ACCENT_PURPLE,
        "title": "🎯 PLAYER COMPARISON",
        "description": "Side-by-side comparison from stored GRID player statistics. No predictions are made.",
        "fields": fields[:25],
    }
    return RenderedCard(embeds=[embed], buttons=[_home_button()])


# ---------------------------------------------------------------------------
# search / favorites
# ---------------------------------------------------------------------------
def render_search_panel(results: dict[str, Any]) -> RenderedCard:
    query = results.get("query") or ""
    teams = results.get("teams") or []
    players = results.get("players") or []
    events = results.get("events") or []
    matches = results.get("matches") or []
    lines = [f"**Search:** `{query}`", ""]
    lines.append("🛡 **Teams:** " + (", ".join(t["name"] for t in teams[:6]) or "none found"))
    lines.append("🎯 **Players:** " + (", ".join(p["name"] for p in players[:6]) or "none found"))
    lines.append("🏆 **Events:** " + (", ".join(e["name"] for e in events[:6]) or "none found"))
    maps = results.get("maps") or []
    regions = results.get("regions") or []
    if maps:
        lines.append("🗺 **Maps:** " + ", ".join(maps[:6]))
    if regions:
        lines.append("🌍 **Regions:** " + ", ".join(regions[:4]))
    if matches:
        lines.append("🆚 **Matches:** " + ", ".join(f"`{m['id']}` {m['team1_name']} vs {m['team2_name']}" for m in matches[:4]))
    lines.append("")
    if not (teams or players or events or matches or maps or regions):
        lines.append("No local or GRID results found. Try a shorter name, for example `/vct team LOUD` or `/vct player Jamppi`.")
    else:
        lines.append("Pick a result below to open its panel.")
    selects = []
    if teams:
        selects.append(SelectMenuSpec("vct:pick:team", "Open a team", [_opt(t["name"], t["name"], t.get("source", "")) for t in teams[:25]]))
    if players:
        selects.append(SelectMenuSpec("vct:pick:player", "Open a player", [_opt(p["name"], p["name"], p.get("team") or p.get("source", "")) for p in players[:25]]))
    if events:
        selects.append(SelectMenuSpec("vct:pick:event", "Open an event", [_opt(e["name"], e["name"]) for e in events[:25]]))
    if maps:
        selects.append(SelectMenuSpec("vct:pick:map", "Open map intelligence", [_opt(m, m) for m in maps[:25]]))
    embed = {"color": UPCOMING_BLUE, "title": "🔎 VCT SEARCH", "description": _truncate("\n".join(lines), DISCORD_DESC_LIMIT)}
    return RenderedCard(embeds=[embed], buttons=[_home_button()], selects=selects)


def render_favorites_panel(favorites: list[dict[str, Any]]) -> RenderedCard:
    if not favorites:
        embed = {
            "color": ACCENT_PURPLE,
            "title": "⭐ YOUR FAVORITES",
            "description": (
                "You have no favorites yet.\n\n"
                "Open a team panel with `/vct team name:` and click **Follow Team**. "
                "Open a player panel with `/vct player name:` and click **Follow Player**.\n\n"
                "Favorites are stored per Discord user and are used by `/vct favorites`."
            ),
        }
        return RenderedCard(embeds=[embed], buttons=[_home_button()])
    groups: dict[str, list[dict[str, Any]]] = {}
    for fav in favorites:
        groups.setdefault(fav.get("kind", "other"), []).append(fav)
    lines = []
    labels = {"team": "🛡 Teams", "player": "🎯 Players", "event": "🏆 Events", "region": "🌍 Regions"}
    options = []
    for kind in ("team", "player", "event", "region"):
        items = groups.get(kind) or []
        if not items:
            continue
        lines.append(f"**{labels.get(kind, kind)}**")
        for item in items:
            lines.append(f"• {item.get('label') or item.get('key')}")
            options.append(_opt(f"Remove {item.get('label') or item.get('key')}", f"{kind}:{item.get('key')}"))
    embed = {
        "color": ACCENT_PURPLE,
        "title": "⭐ YOUR FAVORITES",
        "description": _truncate("\n".join(lines), DISCORD_DESC_LIMIT),
        "footer": {"text": "Select a favorite below to remove it · follow/unfollow from team and player panels"},
    }
    return RenderedCard(
        embeds=[embed],
        buttons=[_home_button()],
        selects=[SelectMenuSpec("vct:fav:remove", "Remove a favorite", options)] if options else [],
    )
