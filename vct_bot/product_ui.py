"""Phase 6 Discord UI views (require discord.py; imported by bot only)."""
from __future__ import annotations

from typing import Any

import discord

from . import panels, product_panels, product_service, product_store
from .models import parse_dt, utc_now
from .views import card_kwargs, embed_from_card


def _style(name: str) -> discord.ButtonStyle:
    return {
        "primary": discord.ButtonStyle.primary, "secondary": discord.ButtonStyle.secondary,
        "success": discord.ButtonStyle.success, "danger": discord.ButtonStyle.danger,
    }.get(name, discord.ButtonStyle.secondary)


class _OwnedView(discord.ui.View):
    """Base view: only the member who opened the panel can use its controls."""

    def __init__(self, bot: Any, user_id: str, *, timeout: float = 3600):
        super().__init__(timeout=timeout)
        self.bot = bot
        self.owner_id = str(user_id)

    async def _check_owner(self, interaction: discord.Interaction) -> bool:
        if str(interaction.user.id) != self.owner_id:
            await interaction.response.send_message("This panel belongs to another member. Run the command yourself.", ephemeral=True)
            return False
        return True


class PickemView(_OwnedView):
    def __init__(self, bot: Any, user_id: str, *, match_id: str | None = None):
        super().__init__(bot, user_id)
        self.page = "match" if match_id else "home"
        self.match_id = match_id
        self.score: str | None = None
        self.message = ""
        self._build()

    def _match(self) -> dict[str, Any] | None:
        return self.bot.db.get_match_row(str(self.match_id)) if self.match_id else None

    def _locked(self, match: dict[str, Any] | None) -> bool:
        if not match:
            return True
        when = parse_dt(match.get("scheduled_at"))
        return str(match.get("status") or "") not in ("upcoming", "postponed") or (when is not None and utc_now() >= when)

    def _build(self) -> None:
        self.clear_items()
        if self.page == "match":
            match = self._match()
            if not match:
                self.page = "home"
            else:
                pred = product_store.get_prediction(self.bot.db, self.owner_id, str(self.match_id))
                card = product_panels.render_pickem_match(match, pred, locked=self._locked(match), message=self.message)
                for spec in card.buttons:
                    b = discord.ui.Button(label=spec.label, custom_id=spec.custom_id, style=_style(spec.style), disabled=spec.disabled)
                    b.callback = self._team_cb(spec.custom_id.split(":")[-1])  # type: ignore[method-assign]
                    self.add_item(b)
                select = discord.ui.Select(
                    custom_id="vct:pickem:score", placeholder="Series score (bonus +2 if exact)", min_values=1, max_values=1,
                    options=[
                        discord.SelectOption(label="No exact score", value="-", default=self.score is None),
                        *[discord.SelectOption(label=s, value=s, default=self.score == s) for s in ("2-0", "2-1", "3-0", "3-1", "3-2")],
                    ],
                )
                select.callback = self._score_cb  # type: ignore[method-assign]
                self.add_item(select)
                back = discord.ui.Button(label="⬅ Matches", style=discord.ButtonStyle.secondary)
                back.callback = self._home_cb  # type: ignore[method-assign]
                self.add_item(back)
                self.card = card
                return
        if self.page == "leaderboard":
            rows = product_store.scoreboard(self.bot.db, period="all", limit=20)
            card = product_panels.render_pickem_leaderboard(rows, title="🏆 PICK'EM — GLOBAL LEADERBOARD", user_id=self.owner_id)
        elif self.page == "monthly":
            rows = product_store.scoreboard(self.bot.db, period="month", limit=20)
            card = product_panels.render_pickem_leaderboard(rows, title="📅 PICK'EM — MONTHLY LEADERBOARD", user_id=self.owner_id)
        elif self.page == "event":
            match = self._match()
            event = (match or {}).get("event_name") or ""
            if not event:
                up = product_service.pickem_upcoming(self.bot.db, 1)
                event = (up[0].get("event_name") if up else "") or ""
            rows = product_store.scoreboard(self.bot.db, event=event, limit=20) if event else []
            card = product_panels.render_pickem_leaderboard(rows, title=f"🏆 PICK'EM — {event[:60] or 'TOURNAMENT'} LEADERBOARD", user_id=self.owner_id)
        elif self.page == "mypicks":
            rows = product_store.list_user_predictions(self.bot.db, self.owner_id, 15)
            card = product_panels.render_pickem_mypicks(rows)
        else:
            upcoming = product_service.pickem_upcoming(self.bot.db, 25)
            rows = product_store.scoreboard(self.bot.db, period="all", limit=5)
            user_row = product_store.user_standing(self.bot.db, self.owner_id)
            card = product_panels.render_pickem_home(upcoming=upcoming, leaderboard=rows, user_row=user_row, message=self.message)
        for spec in card.buttons:
            b = discord.ui.Button(label=spec.label, custom_id=spec.custom_id, style=_style(spec.style))
            cid = spec.custom_id or ""
            if cid == "vct:pickem:home":
                b.callback = self._home_cb  # type: ignore[method-assign]
            elif cid == "vct:pickem:mypicks":
                b.callback = self._page_cb("mypicks")  # type: ignore[method-assign]
            elif cid == "vct:pickem:leaderboard":
                b.callback = self._page_cb("leaderboard")  # type: ignore[method-assign]
            else:
                b.callback = self._page_cb("home")  # type: ignore[method-assign]
            self.add_item(b)
        if self.page == "home":
            upcoming = product_service.pickem_upcoming(self.bot.db, 25)
            if upcoming:
                select = discord.ui.Select(
                    custom_id="vct:pickem:select", placeholder="Choose an upcoming match",
                    min_values=1, max_values=1,
                    options=[
                        discord.SelectOption(
                            label=f"{r.get('team1_name')} vs {r.get('team2_name')}"[:100], value=str(r["id"]),
                            description=f"{str(r.get('scheduled_at') or '')[:16]} · {str(r.get('event_name') or '')[:60]}"[:100],
                        ) for r in upcoming[:25]
                    ],
                )
                select.callback = self._select_cb  # type: ignore[method-assign]
                self.add_item(select)
            for label, page in (("📅 Monthly", "monthly"), ("🏆 Tournament", "event"), ("👤 My Picks", "mypicks")):
                b = discord.ui.Button(label=label, style=discord.ButtonStyle.secondary)
                b.callback = self._page_cb(page)  # type: ignore[method-assign]
                self.add_item(b)
        elif self.page in ("leaderboard", "monthly", "event"):
            b = discord.ui.Button(label="📅 Monthly", style=discord.ButtonStyle.secondary)
            b.callback = self._page_cb("monthly")  # type: ignore[method-assign]
            self.add_item(b)
            b2 = discord.ui.Button(label="🏆 Tournament", style=discord.ButtonStyle.secondary)
            b2.callback = self._page_cb("event")  # type: ignore[method-assign]
            self.add_item(b2)
        self.card = card

    async def _select_cb(self, interaction: discord.Interaction) -> None:
        if not await self._check_owner(interaction):
            return
        values = (interaction.data or {}).get("values") or []
        if not values:
            return
        self.match_id = str(values[0]); self.page = "match"; self.score = None; self.message = ""
        self._build()
        await interaction.response.edit_message(**card_kwargs(self.card, edit=True), view=self)

    def _team_cb(self, side: str):
        async def callback(interaction: discord.Interaction) -> None:
            if not await self._check_owner(interaction):
                return
            match = self._match()
            if not match:
                await interaction.response.send_message("Match not found.", ephemeral=True)
                return
            winner_id = str(match.get("team1_id") if side == "team1" else match.get("team2_id") or "")
            ok, msg = product_store.save_prediction(self.bot.db, self.owner_id, str(self.match_id), winner_id, self.score)
            self.message = ("✅ " if ok else "⚠️ ") + msg
            product_store.log_event(self.bot.db, "pickem_predict", str(self.match_id))
            self._build()
            await interaction.response.edit_message(**card_kwargs(self.card, edit=True), view=self)
        return callback

    async def _score_cb(self, interaction: discord.Interaction) -> None:
        if not await self._check_owner(interaction):
            return
        values = interaction.data.get("values") if interaction.data else []
        self.score = None if (not values or values[0] == "-") else str(values[0])
        self._build()
        await interaction.response.edit_message(**card_kwargs(self.card, edit=True), view=self)

    def _home_cb(self):
        async def callback(interaction: discord.Interaction) -> None:
            if not await self._check_owner(interaction):
                return
            self.page = "home"; self.message = ""; self._build()
            await interaction.response.edit_message(**card_kwargs(self.card, edit=True), view=self)
        return callback

    def _page_cb(self, page: str):
        async def callback(interaction: discord.Interaction) -> None:
            if not await self._check_owner(interaction):
                return
            self.page = page; self.message = ""; self._build()
            await interaction.response.edit_message(**card_kwargs(self.card, edit=True), view=self)
        return callback


class MeView(_OwnedView):
    def __init__(self, bot: Any, user_id: str, user_name: str = ""):
        super().__init__(bot, user_id)
        self.user_name = user_name
        self.message = ""
        self._build()

    def _build(self) -> None:
        self.clear_items()
        data = product_service.me_data(self.bot.db, self.owner_id, self.user_name)
        data["message"] = getattr(self, "message", "")
        card = product_panels.render_me_panel(data)
        if getattr(self, "message", ""):
            card.embeds[0]["description"] = self.message + "\n\n" + card.embeds[0].get("description", "")
        for spec in card.buttons:
            b = discord.ui.Button(label=spec.label, custom_id=spec.custom_id, style=_style(spec.style))
            cid = spec.custom_id or ""
            if cid == "vct:me:toggle_final":
                b.callback = self._toggle_cb("notify_final", "Followed-team result notifications")
            elif cid == "vct:me:toggle_digest":
                b.callback = self._toggle_cb("notify_digest", "Weekly digest opt-in")
            elif cid == "vct:me:toggle_paused":
                b.callback = self._toggle_paused  # type: ignore[method-assign]
            elif cid == "vct:me:delete":
                b.callback = self._delete_cb  # type: ignore[method-assign]
            else:
                b.callback = self._nav_cb(cid)  # type: ignore[method-assign]
            self.add_item(b)
        self.card = card

    def _toggle_cb(self, field: str, label: str):
        async def callback(interaction: discord.Interaction) -> None:
            if not await self._check_owner(interaction):
                return
            current = product_store.get_prefs(self.bot.db, self.owner_id)
            updated = product_store.set_prefs(self.bot.db, self.owner_id, **{field: 0 if current.get(field) else 1})
            self.message = f"🔔 {label}: {'ON' if updated.get(field) else 'OFF'}."
            self._build()
            await interaction.response.edit_message(**card_kwargs(self.card, edit=True), view=self)
        return callback

    async def _toggle_paused(self, interaction: discord.Interaction) -> None:
        if not await self._check_owner(interaction):
            return
        current = product_store.get_prefs(self.bot.db, self.owner_id)
        updated = product_store.set_prefs(self.bot.db, self.owner_id, paused=0 if current.get("paused") else 1)
        self.message = f"⏸ Notifications: {'PAUSED' if updated.get('paused') else 'ACTIVE'}."
        self._build()
        await interaction.response.edit_message(**card_kwargs(self.card, edit=True), view=self)

    async def _delete_cb(self, interaction: discord.Interaction) -> None:
        if not await self._check_owner(interaction):
            return
        product_store.delete_user_data(self.bot.db, self.owner_id)
        self.message = "🗑 Deleted your stored preferences, favourites, predictions and votes."
        self._build()
        await interaction.response.edit_message(**card_kwargs(self.card, edit=True), view=self)

    def _nav_cb(self, custom_id: str):
        async def callback(interaction: discord.Interaction) -> None:
            if not await self._check_owner(interaction):
                return
            if custom_id == "vct:nav:pickem":
                view = PickemView(self.bot, self.owner_id)
                await interaction.response.send_message(**card_kwargs(view.card), view=view, ephemeral=True)
            elif custom_id.startswith("vct:nav:"):
                await interaction.response.send_message("Use `/vct home` for the main dashboard.", ephemeral=True)
            else:
                await interaction.response.send_message("This control is not available.", ephemeral=True)
        return callback


class MvpView(_OwnedView):
    def __init__(self, bot: Any, user_id: str, match_id: str):
        super().__init__(bot, user_id)
        self.match_id = str(match_id)
        self.message = ""
        self._build()

    def _build(self) -> None:
        self.clear_items()
        match = self.bot.db.get_match_row(self.match_id) or {}
        candidates = product_service.mvp_candidates(self.bot.db, self.match_id)
        tally = product_store.vote_tally(self.bot.db, self.match_id)
        vote = product_store.get_vote(self.bot.db, self.owner_id, self.match_id)
        card = product_panels.render_mvp_panel(match, candidates, tally, my_vote=(vote or {}).get("player_id"), message=self.message)
        if candidates:
            select = discord.ui.Select(
                custom_id="vct:mvp:pick", placeholder="Vote for a player from this match", min_values=1, max_values=1,
                options=[
                    discord.SelectOption(
                        label=f"{c['name']} · {c.get('team_name') or ''}"[:100], value=str(c["player_id"])[:100],
                        default=bool(vote and str(vote.get("player_id")) == str(c["player_id"])),
                        description=f"{c['maps']} maps · K/D {c.get('kd') if c.get('kd') is not None else '—'} · ADR {c.get('adr') if c.get('adr') is not None else '—'}"[:100],
                    ) for c in candidates[:25]
                ],
            )
            select.callback = self._vote_cb  # type: ignore[method-assign]
            self.add_item(select)
        self.card = card

    async def _vote_cb(self, interaction: discord.Interaction) -> None:
        if not await self._check_owner(interaction):
            return
        values = interaction.data.get("values") if interaction.data else []
        if not values:
            return
        pid = str(values[0])
        candidates = {str(c["player_id"]): c for c in product_service.mvp_candidates(self.bot.db, self.match_id)}
        cand = candidates.get(pid)
        if not cand:
            await interaction.response.send_message("That player is not in this match.", ephemeral=True)
            return
        product_store.save_vote(self.bot.db, self.owner_id, self.match_id, pid, str(cand["name"]))
        product_store.log_event(self.bot.db, "mvp_vote", self.match_id)
        self.message = f"✅ Vote saved for **{cand['name']}**. You can change your vote any time."
        self._build()
        await interaction.response.edit_message(**card_kwargs(self.card, edit=True), view=self)
