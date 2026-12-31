"""Phase 6 panel renderers (pure, no discord.py import)."""
from __future__ import annotations

from typing import Any

from . import panels as _panels
from .competitions import clean_event_name
from .models import utc_now
from .render import (
    ACCENT_PURPLE,
    DISCORD_DESC_LIMIT,
    UPCOMING_BLUE,
    VCT_RED,
    ButtonSpec,
    RenderedCard,
    discord_time,
    fmt_utc,
)

META_COLOR = 0x14B8A6
MAP_COLOR = 0xF59E0B
H2H_COLOR = 0xEC4899
ME_COLOR = 0x22C55E
PICKEM_COLOR = 0x6366F1


def _trunc(text: str, limit: int = DISCORD_DESC_LIMIT) -> str:
    text = text or ""
    return text if len(text) <= limit else text[: limit - 1] + "…"


def bar(value: float | None, max_value: float, *, width: int = 10, fill: str = "█", empty: str = "░") -> str:
    if value is None or max_value <= 0:
        return empty * width
    filled = max(0, min(width, int(round(width * max(0.0, value) / max_value))))
    return fill * filled + empty * (width - filled)


def _card(embed: dict[str, Any], buttons: list[ButtonSpec] | None = None) -> RenderedCard:
    return RenderedCard(embeds=[embed], buttons=buttons or [])


# --------------------------------------------------------------------------- meta
def render_meta_panel(data: dict[str, Any]) -> RenderedCard:
    f = data.get("filters") or {}
    lines = [
        f"**Filters:** region {f.get('region')} · map {f.get('map')} · event {f.get('event')} · days {f.get('days') or 'all'}",
        f"**Sample:** {data.get('distinct_maps', 0)} stored map(s) · {data.get('total_picks', 0)} player-pick rows · minimum {data.get('min_maps', 10)} maps per agent",
        "",
        "**🔫 AGENT PICK RATES**",
    ]
    agents = data.get("agents") or []
    if agents:
        top = agents[0]["pick_rate"] or 1
        for a in agents[:12]:
            lines.append(
                f"**{a['agent']}** {bar(a.get('pick_rate'), top)} {a.get('pick_rate')}% of maps · "
                f"pick win {a.get('win_rate') if a.get('win_rate') is not None else '—'}% · K/D {a.get('kd') if a.get('kd') is not None else '—'} · ADR {a.get('adr') if a.get('adr') is not None else '—'}"
            )
    else:
        lines.append("Not enough stored agent data for this filter yet (or sample is below the minimum).")
    comps = data.get("compositions") or []
    lines.append("")
    lines.append("**🧩 TOP TEAM COMPOSITIONS** (5-agent lineups per side, stored maps)")
    if comps:
        for c in comps[:5]:
            lines.append(f"• **{c['map']}** — {c['agents']} · {c['count']}x ({c['share']}%)")
    else:
        lines.append("No complete 5-agent composition data for this filter yet.")
    lines.append("")
    lines.append("Pick rate = maps where the agent was picked / all stored maps in the filter. Pick win rate = share of player-picks whose team won that map. Attack/defence splits are not in GRID Open Access. Compositions are observed lineups, not tactical advice.")
    embed = {
        "color": META_COLOR,
        "title": "🧪 AGENT META INTELLIGENCE",
        "description": _trunc("\n".join(lines)),
        "footer": {"text": "Data: stored GRID Series State player rows · filter with /vct meta options"},
    }
    return _card(embed, [ButtonSpec("🏠 HOME", custom_id="vct:nav:home", style="secondary")])


# --------------------------------------------------------------------------- maps
def render_maps_panel(data: dict[str, Any]) -> RenderedCard:
    f = data.get("filters") or {}
    maps = data.get("maps") or []
    lines = [f"**Filters:** map {f.get('map')} · region {f.get('region')} · event {f.get('event')} · team {f.get('team')} · days {f.get('days') or 'all'}", ""]
    if maps:
        top = max(m["games"] for m in maps)
        lines.append("**🗺 MAP PLAY RATE** (stored finished matches)")
        for m in maps[:14]:
            lines.append(f"**{m['map']}** {bar(m['games'], top)} {m['games']} games · {m['series']} series · avg round total {m['avg_total']}")
    else:
        lines.append("No stored map games for this filter yet.")
    detail = data.get("detail")
    if detail:
        lines.append("")
        lines.append(f"**DETAIL — {str(f.get('map')).upper()}**")
        teams = detail.get("teams") or []
        if teams:
            lines.append("**Best teams on this map** (minimum 5 games):")
            for t in teams[:6]:
                lines.append(f"• **{t['team']}** — {t['games']} games · {t['win_rate']}% win rate")
        agents = detail.get("agents") or []
        if agents:
            lines.append("**Agent picks on this map:**")
            for a in agents[:8]:
                lines.append(f"• **{a['agent']}** — {a['maps']} maps ({a.get('pick_rate')}% of maps) · pick win {a.get('win_rate')}%")
        players = detail.get("players") or []
        if players:
            lines.append("**Top player performances on this map:**")
            for p in players[:6]:
                lines.append(f"• **{p['name']}** — {p['maps']} maps · K/D {p.get('kd') if p.get('kd') is not None else '—'} · ADR {p.get('adr') if p.get('adr') is not None else '—'}")
        regions = detail.get("regions") or []
        if regions:
            lines.append("**Regions:** " + " · ".join(f"{r['region']} {r['games']} games" for r in regions[:6]))
        lines.append("")
        lines.append("Attack/defence side splits and round history are not available in GRID Open Access, so they are not shown.")
    embed = {
        "color": MAP_COLOR,
        "title": f"🗺 MAP INTELLIGENCE — {str(f.get('map')).upper() if detail else 'ALL MAPS'}",
        "description": _trunc("\n".join(lines)),
        "footer": {"text": "Data: stored GRID results · use /vct maps map:<name> for detail"},
    }
    return _card(embed, [ButtonSpec("🏠 HOME", custom_id="vct:nav:home", style="secondary")])


# --------------------------------------------------------------------------- H2H
def render_h2h_panel(data: dict[str, Any]) -> RenderedCard:
    a, b = data["team_a"]["name"], data["team_b"]["name"]
    lines = [
        f"**Period:** {data.get('first')} → {data.get('last')} · **Meetings:** {data.get('meetings_total')}",
        f"**Series wins:** {a} {data['series'][a]} — {data['series'][b]} {b}",
        f"**Map wins:** {a} {data['map_wins'][a]} — {data['map_wins'][b]} {b}",
        "",
        "**🗺 MAP BREAKDOWN**",
    ]
    for map_name, s in sorted(data.get("map_stats", {}).items(), key=lambda kv: -kv[1]["games"]):
        lines.append(f"• **{map_name}** — {s['games']} games · {a} {s.get(a, 0)}–{s.get(b, 0)} {b}")
    lines.append("")
    lines.append("**RECENT MEETINGS**")
    for m in data.get("meetings", [])[:8]:
        lines.append(
            f"• {str(m.get('scheduled_at') or '')[:10]} · **{m['team1_name']} {m['series1']}–{m['series2']} {m['team2_name']}** · "
            f"{clean_event_name(m.get('event_name'))} · winner {m.get('winner_name')} · `{m.get('match_id')}`"
        )
    top = data.get("top_players") or []
    if top:
        lines.append("")
        lines.append("**PLAYER STATS IN THESE MEETINGS**")
        for p in top[:6]:
            lines.append(f"• **{p['name']}** — {p['matches']} matches · K/D {p.get('kd') if p.get('kd') is not None else '—'} · ADR {p.get('adr') if p.get('adr') is not None else '—'}")
    lines.append("")
    lines.append("Head-to-head history is descriptive only. It does not predict future results.")
    embed = {
        "color": H2H_COLOR,
        "title": f"⚔ HEAD-TO-HEAD — {a} vs {b}",
        "description": _trunc("\n".join(lines)),
        "footer": {"text": "Data: all stored finished GRID matches · sample size shown above"},
    }
    return _card(embed, [ButtonSpec("🏠 HOME", custom_id="vct:nav:home", style="secondary")])


# --------------------------------------------------------------------------- digest
def render_digest_panel(data: dict[str, Any]) -> RenderedCard:
    lines = [f"**Period:** last {data.get('days', 7)} days · generated {str(data.get('generated_at') or '')[:16]} UTC", ""]
    results = data.get("results") or []
    lines.append("**🏁 MAJOR RESULTS**")
    if results:
        for r in results[:8]:
            lines.append(f"• **{r.get('team1_name')} {r.get('series1')}–{r.get('series2')} {r.get('team2_name')}** · {clean_event_name(r.get('event_name'))} · {str(r.get('scheduled_at') or '')[:10]}")
    else:
        lines.append("No major finished matches in the stored window.")
    lines.append("")
    lines.append("**📅 NEXT MAJOR MATCHES**")
    up = data.get("upcoming") or []
    if up:
        for r in up[:8]:
            lines.append(f"• **{r.get('team1_name')} vs {r.get('team2_name')}** · {discord_time(r.get('scheduled_at'), 'R')} · {clean_event_name(r.get('event_name'))}")
    else:
        lines.append("No major upcoming matches stored for the next days.")
    lines.append("")
    agents = data.get("top_agents") or []
    if agents:
        lines.append("**🧪 AGENT META** " + " · ".join(f"{a['agent']} {a['picks']}" for a in agents[:5]))
    players = data.get("top_players") or []
    if players:
        lines.append("**⭐ PLAYER FORM** (min 3 matches, by ADR)")
        for p in players[:5]:
            lines.append(f"• **{p['name']}** — {p['matches']} matches · K/D/A {p['kills']}/{p['deaths']}/— · ADR {p.get('adr') if p.get('adr') is not None else '—'}")
    lines.append("")
    lines.append("Digest is data-driven from stored GRID matches only. Live feed and this digest show major VCT events by default.")
    embed = {
        "color": VCT_RED,
        "title": "📰 ARROWWEE'S VCT WEEKLY DIGEST",
        "description": _trunc("\n".join(lines)),
        "footer": {"text": "Opt in at /vct me · source: GRID Open Access stored history"},
    }
    return _card(embed, [ButtonSpec("🏠 HOME", custom_id="vct:nav:home", style="secondary")])


# --------------------------------------------------------------------------- report
def render_report_panel(kind: str, data: dict[str, Any]) -> RenderedCard:
    if kind == "player":
        p = data["profile"]; ins = data.get("insights") or {}
        m = p.get("metrics") or {}; rec = p.get("record") or {}
        lines = [
            f"**🎯 {p.get('name')}** · {p.get('current_team') or p.get('team') or 'Unknown'}",
            f"**Matches:** {p.get('total_matches', 0)} · **Maps:** {m.get('maps', 0)} · **Record:** {rec.get('wins', 0)}W–{rec.get('losses', 0)}L ({rec.get('win_rate')}%)",
            f"**K/D:** {m.get('kd') if m.get('kd') is not None else '—'} · **ADR:** {m.get('adr') if m.get('adr') is not None else '—'} · **K/D/A:** {m.get('kills', 0)}/{m.get('deaths', 0)}/{m.get('assists', 0)}",
            f"**ARROWWEE'S PLAYER FORM:** {ins.get('form') if ins.get('form') is not None else 'not enough sample'} (last 10 matches, min 5) · **Consistency Index:** {ins.get('consistency') if ins.get('consistency') is not None else 'not enough sample'} (last 50 maps, min 10)",
            f"**Period:** {str(p.get('first_seen') or '')[:10]} → {str(p.get('last_seen') or '')[:10]}",
            "",
            "**🗺 MAP PERFORMANCE**",
        ]
        maps = p.get("maps") or []
        top_maps = max([x.get("maps", 0) for x in maps] or [1])
        for mp in maps[:8]:
            wr = mp.get("win_rate")
            lines.append(f"**{mp['map_name']}** {bar(wr, 100)} {wr if wr is not None else '—'}% · {mp['maps']} maps · K/D {mp.get('kd') if mp.get('kd') is not None else '—'}")
        lines.append("")
        lines.append("**🔫 AGENT POOL**")
        agents = p.get("agents") or []
        for a in agents[:6]:
            lines.append(f"**{a['agent']}** {bar(a.get('usage'), 100)} {a.get('usage')}% · {a['maps']} maps · win rate {a.get('win_rate') if a.get('win_rate') is not None else '—'}%")
        lines.append("")
        lines.append("Charts are text bars (no image files) to stay light on the free hosting plan. Full profile: `/vct player name:`.")
        embed = {"color": ACCENT_PURPLE, "title": "📊 PLAYER PERFORMANCE REPORT", "description": _trunc("\n".join(lines)),
                 "footer": {"text": "Source: stored GRID matches · Form and Consistency are ArrowWee's proprietary metrics"}}
        return _card(embed, [ButtonSpec("🏠 HOME", custom_id="vct:nav:home", style="secondary")])
    if kind == "team":
        p = data["profile"]; form = data.get("form") or {}
        lines = [
            f"**🛡 {p.get('name')}** · {p.get('region') or 'Unknown'}",
            f"**Record:** {p.get('wins', 0)}W–{p.get('losses', 0)}L ({p.get('win_rate')}%) · **Maps:** {sum(v['played'] for v in (p.get('map_stats') or {}).values())}",
            f"**Recent form:** {' '.join(p.get('form') or []) or '—'} · **Streak:** {form.get('streak', '—')}",
        ]
        if p.get("rank"):
            lines.append(f"**ArrowWee's Power Ranking:** #{p['rank']} ({p['rating']} rating) — proprietary, not official")
        lines.append("")
        lines.append("**📈 MONTHLY FORM (last 12 months with matches)**")
        months = form.get("months") or []
        top_m = max([m["wins"] + m["losses"] for m in months] or [1])
        for m in months[-8:]:
            total = m["wins"] + m["losses"]
            lines.append(f"`{m['month']}` {bar(total, top_m)} {m['wins']}W–{m['losses']}L")
        lines.append("")
        lines.append("**🗺 MAP STRENGTH**")
        ms = p.get("map_stats") or {}
        for map_name, s in sorted(ms.items(), key=lambda kv: -(kv[1]["wins"] / kv[1]["played"] if kv[1]["played"] else 0))[:8]:
            wr = round(s["wins"] / s["played"] * 100, 1) if s["played"] else 0
            lines.append(f"**{map_name}** {bar(wr, 100)} {wr}% · {s['played']} maps")
        events = p.get("events") or {}
        if events:
            lines.append("")
            lines.append("**🏆 EVENTS:** " + ", ".join(f"{clean_event_name(k)} ({v})" for k, v in sorted(events.items(), key=lambda kv: -kv[1])[:5]))
        lines.append("")
        lines.append("Full profile and tabs: `/vct team name:` · text bars keep reports light on FadeHost Free.")
        embed = {"color": VCT_RED, "title": "📊 TEAM PERFORMANCE REPORT", "description": _trunc("\n".join(lines)),
                 "footer": {"text": "Source: stored GRID matches · Power Ranking is proprietary, not official"}}
        return _card(embed, [ButtonSpec("🏠 HOME", custom_id="vct:nav:home", style="secondary")])
    # event
    e = data.get("event") or {}
    lines = [
        f"**🏆 {e.get('name')}** · {e.get('region') or 'Unknown'} · {e.get('status') or 'Unknown status'}",
        f"**Dates:** {e.get('start') or '—'} → {e.get('end') or '—'} · **Stored matches:** {len(e.get('rows') or [])}",
    ]
    standings = e.get("standings") or []
    if standings:
        lines.append("")
        lines.append("**DERIVED STANDINGS** (from stored results)")
        for s in standings[:8]:
            lines.append(f"**#{s['position']} {s['name']}** — {s['wins']}W–{s['losses']}L · map diff {s['map_diff']:+d}")
    tops = e.get("top_players") or []
    if tops:
        lines.append("")
        lines.append("**TOP PLAYERS IN STORED MATCHES**")
        for p in tops[:6]:
            lines.append(f"• **{p.get('name')}** — {p.get('maps', 0)} maps · K/D {p.get('kd') if p.get('kd') is not None else '—'} · ADR {p.get('adr') if p.get('adr') is not None else '—'}")
    lines.append("")
    lines.append("Official placements, brackets and trophies are not in GRID Open Access and are not invented.")
    embed = {"color": UPCOMING_BLUE, "title": "📊 EVENT REPORT", "description": _trunc("\n".join(lines)),
             "footer": {"text": "Source: stored GRID matches · full event centre: /vct event"}}
    return _card(embed, [ButtonSpec("🏠 HOME", custom_id="vct:nav:home", style="secondary")])


# --------------------------------------------------------------------------- me
def render_me_panel(data: dict[str, Any]) -> RenderedCard:
    favs = data.get("favorites") or []
    lines = [f"**👤 {data.get('user_name') or 'Member'}** — your personal VCT home", ""]
    teams = [f for f in favs if f.get("kind") == "team"]
    players = [f for f in favs if f.get("kind") == "player"]
    others = [f for f in favs if f.get("kind") not in ("team", "player")]
    lines.append("**⭐ FOLLOWING**")
    lines.append("Teams: " + (", ".join(f"**{f['label'] or f['key']}**" for f in teams[:8]) or "none — add with `/vct follow`"))
    lines.append("Players: " + (", ".join(f"**{f['label'] or f['key']}**" for f in players[:8]) or "none — add with `/vct follow`"))
    if others:
        lines.append("Events/maps/regions: " + ", ".join(f"{f['kind']} **{f['label'] or f['key']}**" for f in others[:8]))
    upcoming = data.get("upcoming_favorites") or []
    lines.append("")
    lines.append("**📅 NEXT FAVOURITE MATCHES**")
    if upcoming:
        for r in upcoming[:6]:
            lines.append(f"• **{r.get('team1_name')} vs {r.get('team2_name')}** · {discord_time(r.get('scheduled_at'), 'R')} · {clean_event_name(r.get('event_name'))}")
    else:
        lines.append("No upcoming stored matches for your followed teams. GRID often lists future matches with TBD teams later.")
    recent = data.get("recent_favorites") or []
    lines.append("")
    lines.append("**🏁 RECENT FAVOURITE RESULTS**")
    if recent:
        for r in recent[:6]:
            lines.append(f"• **{r.get('team1_name')} {r.get('series1')}–{r.get('series2')} {r.get('team2_name')}** · {clean_event_name(r.get('event_name'))} · {str(r.get('scheduled_at') or '')[:10]}")
    else:
        lines.append("No recent stored results for followed teams yet.")
    pick = data.get("pickem") or {}
    lines.append("")
    lines.append("**🎯 PICK'EM**")
    if pick.get("predictions"):
        lines.append(f"{pick.get('points', 0)} points · {pick.get('correct', 0)} correct winners · {pick.get('exact', 0)} exact scores · rank #{pick.get('rank', '—')} · {pick.get('predictions', 0)} predictions")
    else:
        lines.append("No predictions yet. Open `/vct pickem` to predict upcoming matches (free points only, no betting).")
    prefs = data.get("prefs") or {}
    lines.append("")
    lines.append("**🔔 NOTIFICATIONS**")
    lines.append(
        f"Followed results: {'ON' if prefs.get('notify_final') else 'OFF'} · Followed matches: {'ON' if prefs.get('notify_followed') else 'OFF'} · "
        f"Weekly digest: {'ON' if prefs.get('notify_digest') else 'OFF'} · Paused: {'YES' if prefs.get('paused') else 'no'}"
    )
    recents = data.get("recent_views") or []
    if recents:
        lines.append("")
        lines.append("**🕘 RECENTLY VIEWED:** " + ", ".join(f"{r['kind']} **{r['label'] or r['ref']}**" for r in recents[:6]))
    lines.append("")
    lines.append("Use the buttons below to change notification settings or delete your stored preferences. Everything is private and only you see this panel.")
    embed = {"color": ME_COLOR, "title": "⭐ MY VCT HOME", "description": _trunc("\n".join(lines)),
             "footer": {"text": "Your watchlist and preferences are private · `/vct follow` / `/vct unfollow`"}}
    buttons = [
        ButtonSpec("🔔 Toggle Results", custom_id="vct:me:toggle_final", style="secondary"),
        ButtonSpec("🔔 Toggle Digest", custom_id="vct:me:toggle_digest", style="secondary"),
        ButtonSpec("⏸ Pause / Resume", custom_id="vct:me:toggle_paused", style="secondary"),
        ButtonSpec("🗑 Delete My Data", custom_id="vct:me:delete", style="danger"),
        ButtonSpec("🎯 Pick'em", custom_id="vct:nav:pickem", style="primary"),
        ButtonSpec("🏠 HOME", custom_id="vct:nav:home", style="secondary"),
    ]
    return _card(embed, buttons)


# --------------------------------------------------------------------------- pick'em
def render_pickem_home(*, upcoming: list[dict[str, Any]], leaderboard: list[dict[str, Any]], user_row: dict[str, Any] | None,
                       message: str = "") -> RenderedCard:
    lines = [
        "Predict winners of upcoming major VCT matches. **Free points only — no betting, no money.**",
        "**Scoring:** correct winner = 3 points · exact series score = +2 bonus points. Predictions lock at the scheduled start time.",
        "",
    ]
    if message:
        lines.append(message)
        lines.append("")
    lines.append(f"**📅 OPEN MATCHES ({len(upcoming)})** — choose a match from the menu below.")
    for r in upcoming[:5]:
        lines.append(f"• **{r.get('team1_name')} vs {r.get('team2_name')}** · {discord_time(r.get('scheduled_at'), 'R')} · {clean_event_name(r.get('event_name'))}")
    lines.append("")
    lines.append("**🏆 GLOBAL LEADERBOARD (top 5)**")
    if leaderboard:
        for e in leaderboard[:5]:
            lines.append(f"#{e['rank']} <@{e['user_id']}> — {e['points']} pts · {e['correct']} correct · {e['exact']} exact")
    else:
        lines.append("No scored predictions yet. Be the first!")
    if user_row:
        lines.append("")
        lines.append(f"**Your standing:** #{user_row['rank']} · {user_row['points']} pts · {user_row['correct']} correct · {user_row['exact']} exact")
    embed = {"color": PICKEM_COLOR, "title": "🎯 ARROWWEE'S PICK'EM", "description": _trunc("\n".join(lines)),
             "footer": {"text": "Community game · not gambling · no prizes · data: stored GRID schedule"}}
    return _card(embed)


def render_pickem_match(match: dict[str, Any], prediction: dict[str, Any] | None, *, locked: bool, message: str = "") -> RenderedCard:
    lines = [
        f"**{match.get('team1_name')} vs {match.get('team2_name')}**",
        f"{clean_event_name(match.get('event_name'))} · {match.get('region') or 'Unknown'} · {fmt_utc(match.get('scheduled_at'))} ({discord_time(match.get('scheduled_at'), 'R')})",
        f"Format: {match.get('format_short') or match.get('format_name') or 'TBD'} · Status: {match.get('status')}",
    ]
    if message:
        lines.append("")
        lines.append(message)
    lines.append("")
    if prediction:
        lines.append(f"**Your pick:** {prediction.get('winner_name')}" + (f" · score {prediction.get('predicted_score')}" if prediction.get("predicted_score") else ""))
    else:
        lines.append("**Your pick:** none yet")
    if locked:
        lines.append("")
        lines.append("🔒 Predictions are locked for this match (started, finished, or start time passed).")
    else:
        lines.append("")
        lines.append("Choose a series score below (optional), then press the team you think wins. You can change your pick until the match starts.")
    buttons = [
        ButtonSpec(f"Pick {match.get('team1_name')}"[:80], custom_id="vct:pickem:team1", style="primary", disabled=locked),
        ButtonSpec(f"Pick {match.get('team2_name')}"[:80], custom_id="vct:pickem:team2", style="secondary", disabled=locked),
    ]
    card = _card({"color": PICKEM_COLOR, "title": "🎯 PICK'EM — MATCH PREDICTION", "description": _trunc("\n".join(lines))}, buttons)
    card.selects = [{
        "type": "select", "custom_id": "vct:pickem:score", "placeholder": "Series score (bonus +2 if exact)",
        "options": [
            {"label": "No exact score", "value": "-"},
            {"label": "2-0", "value": "2-0"}, {"label": "2-1", "value": "2-1"},
            {"label": "3-0", "value": "3-0"}, {"label": "3-1", "value": "3-1"}, {"label": "3-2", "value": "3-2"},
        ],
    }]
    return card


def render_pickem_leaderboard(rows: list[dict[str, Any]], *, title: str, user_id: str | None = None) -> RenderedCard:
    lines = ["**Scoring:** correct winner 3 pts · exact series score +2 bonus. Only finished matches count.", ""]
    if rows:
        for e in rows[:20]:
            mark = " ← you" if user_id and str(e["user_id"]) == str(user_id) else ""
            lines.append(f"**#{e['rank']}** <@{e['user_id']}> — **{e['points']} pts** · {e['correct']}/{e['settled']} winners · {e['exact']} exact · {e['predictions']} predictions{mark}")
    else:
        lines.append("No scored predictions yet.")
    embed = {"color": PICKEM_COLOR, "title": title, "description": _trunc("\n".join(lines))}
    return _card(embed, [ButtonSpec("⬅ Back", custom_id="vct:pickem:home", style="secondary"),
                         ButtonSpec("👤 My Picks", custom_id="vct:pickem:mypicks", style="secondary")])


def render_pickem_mypicks(rows: list[dict[str, Any]]) -> RenderedCard:
    lines = []
    if rows:
        for r in rows[:15]:
            status = r.get("status") or "upcoming"
            if status == "finished":
                correct = str(r.get("winner_id")) == str(r.get("winner_team_id"))
                mark = "✅" if correct else "❌"
                pts = 3 if correct else 0
                if correct and r.get("predicted_score"):
                    s1, s2 = int(r.get("series1") or 0), int(r.get("series2") or 0)
                    if str(r.get("predicted_score")) == f"{max(s1, s2)}-{min(s1, s2)}":
                        pts += 2
                outcome = f"{mark} {pts} pts · final {r.get('series1')}–{r.get('series2')}"
            else:
                outcome = f"🔒/open · {r.get('team1_name')} vs {r.get('team2_name')}"
            lines.append(f"• **{r.get('team1_name')} vs {r.get('team2_name')}** — picked **{r.get('winner_name')}**{(' ' + str(r.get('predicted_score'))) if r.get('predicted_score') else ''} · {outcome}")
    else:
        lines.append("No predictions yet. Pick a match from the Pick'em home screen.")
    embed = {"color": PICKEM_COLOR, "title": "🎯 MY PICK'EM PICKS", "description": _trunc("\n".join(lines))}
    return _card(embed, [ButtonSpec("⬅ Back", custom_id="vct:pickem:home", style="secondary"),
                         ButtonSpec("🏆 Leaderboard", custom_id="vct:pickem:leaderboard", style="primary")])


# --------------------------------------------------------------------------- MVP
def render_mvp_panel(match: dict[str, Any], candidates: list[dict[str, Any]], tally: list[dict[str, Any]], *, my_vote: str | None = None, message: str = "") -> RenderedCard:
    lines = [f"**{match.get('team1_name')} {match.get('series1')}–{match.get('series2')} {match.get('team2_name')}** · {clean_event_name(match.get('event_name'))}", ""]
    if message:
        lines.append(message)
        lines.append("")
    lines.append("**Community MVP vote** — this is community opinion, not an official award or statistic.")
    lines.append("")
    if tally:
        lines.append("**Current votes**")
        for v in tally[:8]:
            marker = " ← your vote" if my_vote and str(v.get("player_id")) == str(my_vote) else ""
            lines.append(f"• **{v['player_name'] or v['player_id']}** — {v['votes']} vote(s){marker}")
    else:
        lines.append("No votes yet.")
    embed = {"color": PICKEM_COLOR, "title": "🏅 MATCH MVP VOTE", "description": _trunc("\n".join(lines))}
    card = _card(embed)
    if candidates:
        card.selects = [{
            "type": "select", "custom_id": "vct:mvp:pick", "placeholder": "Vote for a player from this match",
            "options": [
                {"label": f"{c.get('name')} · {c.get('team_name') or ''}"[:100], "value": str(c.get("player_id"))[:100],
                 "description": f"{c.get('maps', 0)} maps · K/D {c.get('kd') if c.get('kd') is not None else '—'} · ADR {c.get('adr') if c.get('adr') is not None else '—'}"[:100]}
                for c in candidates[:25]
            ],
        }]
    return card


# --------------------------------------------------------------------------- admin analytics
def render_analytics_panel(data: dict[str, Any]) -> RenderedCard:
    lines = [f"**Period:** last {data.get('days', 30)} days · privacy-conscious aggregate counters only (no message content, no personal data).", ""]
    lines.append("**📈 COMMAND / FEATURE USAGE**")
    kinds = data.get("kinds") or []
    if kinds:
        top = max(k["n"] for k in kinds)
        for k in kinds[:12]:
            lines.append(f"**{k['kind']}** {bar(k['n'], top)} {k['n']}")
    else:
        lines.append("No events recorded yet.")
    lines.append("")
    lines.append("**🔥 TOP VIEWED / SEARCHED**")
    tops = data.get("top") or []
    if tops:
        for t in tops[:10]:
            lines.append(f"• `{t['kind']}` {t['ref'] or '—'} — {t['n']}")
    else:
        lines.append("No detail events yet.")
    lines.append("")
    lines.append(f"**Pick'em predictions stored:** {data.get('predictions', 0)} · **MVP votes:** {data.get('votes', 0)} · **Favourites:** {data.get('favorites', 0)} · **User prefs rows:** {data.get('prefs', 0)}")
    lines.append(f"**Cache entries:** {data.get('cache', 0)} · hits **{data.get('cache_hits', 0)}** · misses **{data.get('cache_misses', 0)}** · **Analytics rows:** {data.get('events_total', 0)}")
    embed = {"color": 0x64748B, "title": "📊 PRIVATE APPLICATION ANALYTICS", "description": _trunc("\n".join(lines)),
             "footer": {"text": "Admin only · aggregate counters, no personal data"}}
    return _card(embed, [ButtonSpec("🏠 HOME", custom_id="vct:nav:home", style="secondary")])
