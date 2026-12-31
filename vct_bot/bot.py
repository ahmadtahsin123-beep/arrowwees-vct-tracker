from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any

import discord
from discord import app_commands
from discord.ext import tasks

from . import analytics, backup, intelligence, panels, product_panels, product_service, product_store
from .competitions import clean_event_name
from .components_v2 import build_dashboard_v2
from .config import Settings
from .database import Database
from .entitlements import Entitlements
from .models import MatchRecord, iso, utc_now
from .product_ui import MeView, MvpView, PickemView
from .platform import PlatformService
from .render import (
    ButtonSpec,
    RenderedCard,
    clean_format,
    discord_time,
    fmt_ist,
    fmt_utc,
    format_status,
    render_alerts_panel,
    render_match_card,
    render_reminder,
    render_scorecard,
)
from .service import VCTService
from .views import (
    AlertsView,
    ComponentView,
    EventView,
    LinkOnlyView,
    PlayerView,
    ScorecardView,
    SearchModal,
    StatsView,
    TeamView,
    TextPromptModal,
    card_kwargs,
    embed_from_card,
)

logger = logging.getLogger(__name__)


class VCTBot(discord.Client):
    def __init__(self, settings: Settings, db: Database, service: VCTService, platform: PlatformService | None = None):
        intents = discord.Intents.default()
        super().__init__(intents=intents)
        self.settings = settings
        self.db = db
        self.service = service
        self.platform = platform or PlatformService(db, service.grid, settings, service.filter)
        self.guild_obj = discord.Object(id=settings.guild_id)
        self.tree = app_commands.CommandTree(self)
        self._build_commands()
        self._poll_task = tasks.loop(seconds=max(15, settings.poll_interval_seconds))(self._poll_once)
        self._discovery_task = tasks.loop(seconds=max(60, settings.discovery_interval_seconds))(self._discover_once)
        self._dashboard_task = tasks.loop(seconds=self._dashboard_interval())(self._dashboard_once)
        self._backup_task = tasks.loop(hours=24)(self._backup_once)
        self._digest_task = tasks.loop(hours=6)(self._digest_once)
        self.entitlements = Entitlements(db)
        self._history_discover_task: asyncio.Task | None = None
        self._history_fetch_task: asyncio.Task | None = None
        for task in (self._poll_task, self._discovery_task, self._dashboard_task, self._backup_task, self._digest_task):
            task.before_loop(self._wait_ready)

    async def _wait_ready(self) -> None:
        await self.wait_until_ready()

    # ---- notifier adapter ------------------------------------------------
    def target_channel(self, match: MatchRecord | None = None) -> discord.TextChannel | None:
        channel_id = None
        if match is not None:
            channel_id = match.channel_id
        if not channel_id:
            channel_id = self.db.get_setting("target_channel_id") or self.settings.channel_id
        if not channel_id:
            return None
        channel = self.get_channel(int(channel_id))
        return channel if isinstance(channel, discord.TextChannel) else None

    async def upsert_card(self, match: MatchRecord, card: RenderedCard) -> tuple[int | None, int | None]:
        channel = self.target_channel(match)
        if channel is None:
            raise RuntimeError("VCT target channel is not configured or not visible to the bot")
        view = ComponentView(self, card, timeout=None) if card.buttons else None
        if match.message_id:
            partial = channel.get_partial_message(match.message_id)
            try:
                await partial.edit(**card_kwargs(card, edit=True), view=view)
                return channel.id, match.message_id
            except discord.NotFound:
                # Keep the record alive: recreate the persistent message if an
                # admin manually deleted it. Completed records are normally never deleted.
                pass
        msg = await channel.send(**card_kwargs(card), view=view)
        return channel.id, msg.id

    async def send_reminder(self, match: MatchRecord, card: RenderedCard) -> int | None:
        channel = self.target_channel(match)
        if channel is None:
            raise RuntimeError("VCT target channel is not configured")
        view = LinkOnlyView(card) if card.buttons else None
        allowed = discord.AllowedMentions(roles=True, users=False, everyone=False)
        msg = await channel.send(content=card.content or None, **card_kwargs(card), view=view, allowed_mentions=allowed)
        return msg.id

    # ---- dashboard -------------------------------------------------------
    def _dashboard_interval(self) -> int:
        stored = self.db.get_setting("dashboard_interval_seconds")
        try:
            value = int(stored) if stored else int(self.settings.dashboard_interval_seconds)
        except (TypeError, ValueError):
            value = int(self.settings.dashboard_interval_seconds)
        return max(120, value)

    async def refresh_dashboard(self, *, force: bool = False) -> dict[str, Any]:
        channel = self.target_channel()
        if channel is None:
            logger.warning("Dashboard channel is not configured or not visible")
            return {"ok": False, "error": "Dashboard channel is not configured"}
        data = await self.platform.dashboard_data()
        interval = self._dashboard_interval()
        card = panels.render_dashboard(data, refresh_seconds=interval)
        message_id = self.db.get_setting("dashboard_message_id")
        # Always re-edit the persistent dashboard when it exists. This keeps it
        # fresh and repairs it if a message edit or manual change modified it.
        view = ComponentView(self, card, timeout=None)
        if message_id:
            try:
                partial = channel.get_partial_message(int(message_id))
                await partial.edit(**card_kwargs(card, edit=True), view=view)
                self.db.set_setting("dashboard_hash", card.hash)
                return {"ok": True, "edited": True, "message_id": int(message_id)}
            except discord.NotFound:
                logger.warning("Dashboard message was deleted; posting a new dashboard message")
        msg = await channel.send(
            **card_kwargs(card), view=view, allowed_mentions=discord.AllowedMentions.none()
        )
        self.db.set_setting("dashboard_message_id", msg.id)
        self.db.set_setting("dashboard_hash", card.hash)
        self.db.log_delivery(None, "dashboard", "ok", f"message={msg.id}")
        return {"ok": True, "created": True, "message_id": msg.id}

    async def _dashboard_once(self) -> None:
        try:
            await self.refresh_dashboard()
        except Exception:
            logger.exception("Dashboard refresh failed")

    async def _digest_once(self) -> None:
        """Optional weekly digest post (admin opt-in via /vct admin digest_setup)."""
        try:
            if str(self.db.get_setting("weekly_digest_enabled") or "0") not in ("1", "true", "True"):
                return
            last = self.db.get_setting("last_weekly_digest")
            if last and (utc_now() - datetime.fromisoformat(str(last))).total_seconds() < 6.5 * 86400:
                return
            channel_id = self.db.get_setting("digest_channel_id")
            channel = self.get_channel(int(channel_id)) if channel_id else self.target_channel()
            if not isinstance(channel, discord.TextChannel):
                return
            data = intelligence.weekly_digest(self.db, days=7)
            card = product_panels.render_digest_panel(data)
            await channel.send(**card_kwargs(card), allowed_mentions=discord.AllowedMentions.none())
            self.db.set_setting("last_weekly_digest", iso(utc_now()))
            self.db.log_delivery(None, "digest", "ok", "weekly digest posted")
        except Exception:
            logger.exception("Weekly digest failed")

    async def send_followed_notifications(self) -> int:
        """DM opted-in followers when a major match involving their team finishes (deduplicated)."""
        sent = 0
        try:
            since = iso(utc_now() - timedelta(hours=24))
            rows = self.db._fetchall(
                "SELECT * FROM matches WHERE status='finished' AND live_feed=1 AND scheduled_at>=? ORDER BY scheduled_at DESC LIMIT 60",
                (since,),
            )
            for row in rows:
                users: dict[str, dict[str, Any]] = {}
                for side in ("team1", "team2"):
                    for key in (str(row.get(f"{side}_id") or ""), str(row.get(f"{side}_name") or "")):
                        if not key:
                            continue
                        for f in product_store.prefs_for_followers(self.db, "team", key):
                            users[str(f["user_id"])] = f
                for uid, follower in users.items():
                    if follower.get("paused") or not follower.get("notify_final") or not follower.get("notify_followed"):
                        continue
                    if not product_store.mark_notified(self.db, uid, "result", str(row["id"])):
                        continue
                    try:
                        user = self.get_user(int(uid)) or await self.fetch_user(int(uid))
                        await user.send(
                            f"🏁 **{row.get('team1_name')} {row.get('series1')}–{row.get('series2')} {row.get('team2_name')}** · "
                            f"{clean_event_name(row.get('event_name'))} · match `{row.get('id')}`\n"
                            "You follow one of these teams. Manage notifications in `/vct me`."
                        )
                        sent += 1
                    except Exception:
                        continue
        except Exception:
            logger.exception("Followed-team notifications failed")
        return sent

    async def _backup_once(self) -> None:
        """Daily consistent SQLite backup outside the live database file."""
        try:
            from .config import ROOT
            path = await asyncio.to_thread(backup.create_backup, self.db.path, ROOT / "backups", keep=3)
            logger.info("SQLite backup created: %s", path.name)
        except Exception:
            logger.exception("SQLite backup failed")

    # ---- alert role self-selection --------------------------------------
    def _regional_alert_roles(self) -> dict[str, int]:
        canonical = {"americas": "Americas", "emea": "EMEA", "pacific": "Pacific", "china": "China"}
        merged: dict[str, int] = {}
        for name, value in (self.settings.regional_alert_roles or {}).items():
            if value:
                merged[canonical.get(str(name).lower(), str(name))] = int(value)
        stored = self.db.get_setting("regional_alert_role_ids") or {}
        if isinstance(stored, dict):
            for name, value in stored.items():
                if value:
                    merged[canonical.get(str(name).lower(), str(name))] = int(value)
        return merged

    def _alert_role_id(self, key: str) -> int | None:
        if key == "all":
            return self.db.get_setting("alerts_role_id") or self.settings.alerts_role_id
        roles = self._regional_alert_roles()
        val = roles.get({"emea": "EMEA"}.get(key.lower(), key.capitalize()))
        return int(val) if val else None

    def _alert_role_map(self) -> dict[str, int | None]:
        roles = self._regional_alert_roles()
        return {
            "all": self.db.get_setting("alerts_role_id") or self.settings.alerts_role_id,
            "Americas": roles.get("Americas"),
            "EMEA": roles.get("EMEA"),
            "Pacific": roles.get("Pacific"),
            "China": roles.get("China"),
        }

    async def handle_alert_toggle(self, interaction: discord.Interaction) -> None:
        if not isinstance(interaction.user, discord.Member) or interaction.guild is None:
            await interaction.response.send_message("This only works inside the server.", ephemeral=True)
            return
        custom_id = interaction.data.get("custom_id", "") if interaction.data else ""
        key = custom_id.split(":")[-1]
        role_id = self._alert_role_id(key)
        if not role_id:
            await interaction.response.send_message("That alert role is not configured yet. Ask an administrator to run `/vct admin setup-alerts`.", ephemeral=True)
            return
        role = interaction.guild.get_role(int(role_id))
        if role is None:
            await interaction.response.send_message("That alert role no longer exists. Ask an administrator to fix the role setting.", ephemeral=True)
            return
        me = interaction.guild.me
        if me is None or role.position >= me.top_role.position:
            await interaction.response.send_message("I cannot manage that role because it is above my bot role. Ask an administrator to move my role higher.", ephemeral=True)
            return
        try:
            if role in interaction.user.roles:
                await interaction.user.remove_roles(role, reason="VCT alerts self-unsubscribe")
                await interaction.response.send_message(f"Unsubscribed from **{role.name}**.", ephemeral=True)
            else:
                await interaction.user.add_roles(role, reason="VCT alerts self-subscribe")
                await interaction.response.send_message(f"Subscribed to **{role.name}**.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("I do not have permission to manage that alert role.", ephemeral=True)

    @staticmethod
    def _is_channel_message(interaction: discord.Interaction) -> bool:
        """True when the clicked message is a normal channel message (for example the persistent dashboard).

        Channel messages (dashboard, alerts panel, match cards) must never be
        edited by a button click. They stay as they are. A click opens a new
        ephemeral panel.
        """
        message = getattr(interaction, "message", None)
        flags = getattr(message, "flags", None)
        return not bool(flags and getattr(flags, "ephemeral", False))

    # ---- panel delivery helpers -----------------------------------------
    async def open_home(self, interaction: discord.Interaction) -> None:
        """Member-facing dashboard with Components V2 (ephemeral; channel dashboard is untouched)."""
        await interaction.response.defer(ephemeral=True)
        data = await self.platform.dashboard_data()
        data["now"] = utc_now()
        data["me"] = product_service.me_data(self.db, str(interaction.user.id), getattr(interaction.user, "display_name", ""))
        view = build_dashboard_v2(self, data, refresh_seconds=self._dashboard_interval())
        product_store.log_event(self.db, "home_view", "v2")
        await interaction.followup.send(view=view, ephemeral=True)

    async def _deliver(
        self,
        interaction: discord.Interaction,
        card: RenderedCard,
        *,
        view: discord.ui.View | None = None,
        edit: bool = False,
        deferred: bool = False,
    ) -> None:
        view = view or ComponentView(self, card)
        if edit:
            if deferred:
                await interaction.edit_original_response(**card_kwargs(card, edit=True), view=view)
            else:
                await interaction.response.edit_message(**card_kwargs(card, edit=True), view=view)
        else:
            if deferred:
                await interaction.followup.send(**card_kwargs(card), view=view, ephemeral=True)
            else:
                await interaction.response.send_message(**card_kwargs(card), view=view, ephemeral=True)

    async def open_nav(self, interaction: discord.Interaction, target: str, *, edit: bool = False) -> None:
        target = (target or "home").lower()
        if target == "home":
            if not edit:
                await self.open_home(interaction)
                return
            data = await self.platform.dashboard_data()
            data["me"] = product_service.me_data(self.db, str(interaction.user.id), getattr(interaction.user, "display_name", ""))
            card = panels.render_dashboard(data, refresh_seconds=self._dashboard_interval())
            product_store.log_event(self.db, "home_view", "")
            await self._deliver(interaction, card, edit=True)
            return
        if target == "meta":
            await interaction.response.defer(ephemeral=not edit)
            card = product_panels.render_meta_panel(intelligence.agent_meta(self.db))
            product_store.log_event(self.db, "meta_view", "all")
            await self._deliver(interaction, card, edit=edit, deferred=True)
            return
        if target == "maps":
            await interaction.response.defer(ephemeral=not edit)
            card = product_panels.render_maps_panel(intelligence.map_intelligence(self.db))
            product_store.log_event(self.db, "maps_view", "all")
            await self._deliver(interaction, card, edit=edit, deferred=True)
            return
        if target == "digest":
            await interaction.response.defer(ephemeral=not edit)
            card = product_panels.render_digest_panel(intelligence.weekly_digest(self.db))
            product_store.log_event(self.db, "digest_view", "")
            await self._deliver(interaction, card, edit=edit, deferred=True)
            return
        if target in ("pickem", "me"):
            view = PickemView(self, str(interaction.user.id)) if target == "pickem" else MeView(
                self, str(interaction.user.id), getattr(interaction.user, "display_name", "")
            )
            product_store.log_event(self.db, f"{target}_view", "")
            if edit:
                await interaction.response.edit_message(**card_kwargs(view.card, edit=True), view=view)
            else:
                await interaction.response.send_message(**card_kwargs(view.card), view=view, ephemeral=True)
            return
        if target in ("live", "upcoming", "results", "schedule"):
            if target == "live":
                rows = self.db.list_match_rows(statuses=("live",), limit=8)
            elif target == "results":
                rows = self.db.recent_results(limit=10)
            else:
                rows = self.db.list_upcoming_rows(limit=25 if target == "schedule" else 15)
            card = panels.render_match_list(rows, target)
            await self._deliver(interaction, card, edit=edit)
            return
        if target == "events":
            await interaction.response.defer(ephemeral=not edit)
            events = await self.platform.upcoming_events()
            card = panels.render_events_panel(events)
            await self._deliver(interaction, card, edit=edit, deferred=True)
            return
        if target == "rankings":
            card = panels.render_rankings_panel(self.platform.rankings("World"))
            await self._deliver(interaction, card, edit=edit)
            return
        if target == "stats":
            view = StatsView(self)
            await self._deliver(interaction, view.card, view=view, edit=edit)
            return
        if target == "favorites":
            card = panels.render_favorites_panel(self.db.list_favorites(str(interaction.user.id)))
            await self._deliver(interaction, card, edit=edit)
            return
        if target == "alerts":
            card = render_alerts_panel(self._alert_role_map())
            await self._deliver(interaction, card, view=AlertsView(self), edit=edit)
            return
        if target in ("teams", "players"):
            await self._send_name_prompt(interaction, target)
            return
        if target == "search":
            await interaction.response.send_modal(SearchModal(self))
            return
        await self._deliver(interaction, panels.render_match_list([], "upcoming"), edit=edit)

    # ---- scorecards ------------------------------------------------------
    async def show_scorecard(self, interaction: discord.Interaction, match_id: str, *, game_number: int | None = None, page: str = "map") -> None:
        match = self.db.load_match(match_id)
        if not match:
            await interaction.response.send_message("Match not found.", ephemeral=True)
            return
        if page == "players":
            page = "map"
        card = render_scorecard(match, game_number=game_number, page=page)
        view = ScorecardView(self, match, game_number=game_number, page=page)
        await interaction.response.send_message(**card_kwargs(card), view=view, ephemeral=True)

    # ---- custom component dispatcher ------------------------------------
    async def handle_component(self, interaction: discord.Interaction, custom_id: str, values: list[str]) -> None:
        if custom_id.startswith("vct:nav:"):
            # Ephemeral panels can be edited in place. Channel messages such as
            # the persistent dashboard stay untouched; the click opens a new
            # ephemeral panel instead.
            edit = not self._is_channel_message(interaction)
            await self.open_nav(interaction, custom_id.split(":")[-1], edit=edit)
            return
        if custom_id in ("vct:score",) or custom_id.startswith("vct:score:"):
            match_id = custom_id.split(":")[2] if len(custom_id.split(":")) >= 3 else ""
            await self.show_scorecard(interaction, match_id)
            return
        if custom_id.startswith("vct:view:"):
            parts = custom_id.split(":")
            if len(parts) >= 4:
                page = parts[3]
                await self.show_scorecard(interaction, parts[2], page=page)
            return
        if custom_id == "vct:pick:match" and values:
            match = self.db.load_match(values[0])
            if not match:
                await interaction.response.send_message("Match record not found.", ephemeral=True)
                return
            card = render_scorecard(match)
            view = ScorecardView(self, match)
            if self._is_channel_message(interaction):
                await interaction.response.send_message(**card_kwargs(card), view=view, ephemeral=True)
                return
            await interaction.response.edit_message(**card_kwargs(card, edit=True), view=view)
            return
        if custom_id == "vct:pick:team" and values:
            await interaction.response.defer()
            profile = await self.platform.get_team_data(values[0])
            if not profile:
                await interaction.followup.send("Team not found in stored matches or GRID.", ephemeral=True)
                return
            view = TeamView(self, profile)
            view.user_id = str(interaction.user.id)
            view._build()
            await interaction.edit_original_response(**card_kwargs(view.card, edit=True), view=view)
            return
        if custom_id == "vct:pick:player" and values:
            await interaction.response.defer()
            profile = await self.platform.get_player_data(values[0])
            if not profile:
                await interaction.followup.send("Player not found in stored statistics or GRID.", ephemeral=True)
                return
            view = PlayerView(self, profile)
            view.user_id = str(interaction.user.id)
            view._build()
            await interaction.edit_original_response(**card_kwargs(view.card, edit=True), view=view)
            return
        if custom_id == "vct:pick:map" and values:
            await interaction.response.defer()
            card = product_panels.render_maps_panel(intelligence.map_intelligence(self.db, map_name=values[0]))
            product_store.log_event(self.db, "maps_view", str(values[0]))
            await interaction.edit_original_response(**card_kwargs(card, edit=True), view=ComponentView(self, card))
            return
        if custom_id == "vct:pick:event" and values:
            await interaction.response.defer()
            data = await self.platform.get_event_data(values[0])
            if not data:
                await interaction.followup.send("Event not found in stored matches or GRID.", ephemeral=True)
                return
            view = EventView(self, data)
            await interaction.edit_original_response(**card_kwargs(view.card, edit=True), view=view)
            return
        if custom_id == "vct:rank:region" and values:
            rankings = self.platform.rankings(values[0])
            card = panels.render_rankings_panel(rankings)
            view = ComponentView(self, card)
            if self._is_channel_message(interaction):
                await interaction.response.send_message(**card_kwargs(card), view=view, ephemeral=True)
            else:
                await interaction.response.edit_message(**card_kwargs(card, edit=True), view=view)
            return
        if custom_id == "vct:fav:remove" and values:
            raw = values[0]
            kind, _, key = raw.partition(":")
            self.db.remove_favorite(str(interaction.user.id), kind, key)
            card = panels.render_favorites_panel(self.db.list_favorites(str(interaction.user.id)))
            view = ComponentView(self, card)
            if self._is_channel_message(interaction):
                await interaction.response.send_message(**card_kwargs(card), view=view, ephemeral=True)
            else:
                await interaction.response.edit_message(**card_kwargs(card, edit=True), view=view)
            return
        # Unknown component: tell Discord instead of failing silently.
        if not interaction.response.is_done():
            await interaction.response.send_message("This control is not available anymore. Run the command again.", ephemeral=True)

    async def _send_name_prompt(self, interaction: discord.Interaction, kind: str) -> None:
        label = "Team name" if kind == "teams" else "Player nickname"
        placeholder = "For example LOUD" if kind == "teams" else "For example Jamppi"

        async def handler(submit_interaction: discord.Interaction, value: str) -> None:
            if kind == "teams":
                await self.team_command(submit_interaction, value, deferred=False)
            else:
                await self.player_command(submit_interaction, value, deferred=False)

        modal = TextPromptModal(f"Open a {kind[:-1]}", label, placeholder, handler)
        await interaction.response.send_modal(modal)

    # ---- command implementation helpers ---------------------------------
    async def team_command(
        self, interaction: discord.Interaction, team: str, *, deferred: bool = True,
        period: str = "all", event: str | None = None,
    ) -> None:
        if not deferred:
            await interaction.response.defer(ephemeral=True)
        profile = await self.platform.get_team_data(team, period=period, event=event)
        if not profile:
            msg = "No stored VALORANT matches or GRID team found for that name. Try `/vct search query:` or `/vct team LOUD`."
            if deferred:
                await interaction.followup.send(msg, ephemeral=True)
            else:
                await interaction.followup.send(msg, ephemeral=True)
            return
        product_store.record_view(self.db, str(interaction.user.id), "team", str(profile.get("id") or team), str(profile.get("name") or team))
        product_store.log_event(self.db, "team_view", str(profile.get("name") or team)[:60])
        view = TeamView(self, profile)
        view.user_id = str(interaction.user.id)
        view._build()
        await interaction.followup.send(**card_kwargs(view.card), view=view, ephemeral=True)

    async def player_command(
        self, interaction: discord.Interaction, name: str, *, deferred: bool = True,
        period: str = "all", recent: str = "10",
    ) -> None:
        if not deferred:
            await interaction.response.defer(ephemeral=True)
        try:
            recent_limit = None if str(recent).lower() == "all" else int(recent)
        except (TypeError, ValueError):
            recent_limit = 10
        profile = await self.platform.get_player_data(
            name, period=period, recent_limit=recent_limit
        )
        if not profile:
            msg = "No stored statistics or GRID player found for that name. Try `/vct search query:`."
            await interaction.followup.send(msg, ephemeral=True)
            return
        product_store.record_view(self.db, str(interaction.user.id), "player", str(profile.get("id") or name), str(profile.get("name") or name))
        product_store.log_event(self.db, "player_view", str(profile.get("name") or name)[:60])
        view = PlayerView(self, profile)
        view.user_id = str(interaction.user.id)
        view._build()
        await interaction.followup.send(**card_kwargs(view.card), view=view, ephemeral=True)

    async def event_command(self, interaction: discord.Interaction, name: str) -> None:
        await interaction.response.defer(ephemeral=True)
        data = await self.platform.get_event_data(name)
        if not data:
            await interaction.followup.send("No stored matches or GRID event found for that name. Try `/vct events` or `/vct search query:`.", ephemeral=True)
            return
        view = EventView(self, data)
        await interaction.followup.send(**card_kwargs(view.card), view=view, ephemeral=True)

    # ---- loops / lifecycle ----------------------------------------------
    async def setup_hook(self) -> None:
        # Re-register persistent views for existing match messages and the dashboard.
        for row in self.db.list_match_rows(limit=500):
            if not row.get("message_id"):
                continue
            match = self.db.load_match(row["id"])
            if not match:
                continue
            card = render_match_card(match, None, self.settings, self.service.streams)
            if card.buttons:
                self.add_view(ComponentView(self, card, timeout=None), message_id=int(row["message_id"]))
        dashboard_id = self.db.get_setting("dashboard_message_id")
        if dashboard_id:
            # Buttons are static nav ids; register a persistent view for the message.
            stub = panels.render_dashboard({"now": utc_now()}, refresh_seconds=self._dashboard_interval())
            self.add_view(ComponentView(self, stub, timeout=None), message_id=int(dashboard_id))
        # Alerts panel buttons use fixed global custom ids, so one persistent
        # view covers every alerts panel message, also after a bot restart.
        self.add_view(AlertsView(self), message_id=None)
        try:
            await self.tree.sync(guild=self.guild_obj)
            logger.info("Synced /vct commands to guild %s", self.settings.guild_id)
        except Exception:
            logger.exception("Command sync failed")
        if self.service.grid is not None:
            self._discovery_task.start()
            self._poll_task.start()
        else:
            logger.warning("GRID_API_KEY is missing. Scheduled discovery and polling are not started.")
        self._dashboard_task.start()
        self._backup_task.start()
        self._digest_task.start()
        if self.service.grid is not None:
            if self._history_discover_task is None or self._history_discover_task.done():
                self._history_discover_task = asyncio.create_task(self._history_discover_loop())
            if self._history_fetch_task is None or self._history_fetch_task.done():
                self._history_fetch_task = asyncio.create_task(self._history_fetch_loop())

    async def _history_discover_loop(self) -> None:
        """Keep walking the historical partitions at the Central rate limit."""
        await self.wait_until_ready()
        backfill = self.service.backfill
        backfill.pump_active = True
        logger.info("History discover pump started")
        try:
            while not self.is_closed():
                try:
                    if not backfill.paused:
                        result = await backfill.pump_discover()
                        if result.get("pages"):
                            logger.info(
                                "History discover pump: pages=%s found=%s",
                                result["pages"], result["found"],
                            )
                            await asyncio.sleep(0.5)
                            continue
                    await asyncio.sleep(20)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning("History discover pump error: %s: %s", type(exc).__name__, exc)
                    await asyncio.sleep(10)
        finally:
            backfill.pump_active = False

    async def _history_fetch_loop(self) -> None:
        """Fetch queued Series State rows continuously until the queue is empty."""
        await self.wait_until_ready()
        backfill = self.service.backfill
        try:
            while not self.is_closed():
                try:
                    if not backfill.paused:
                        result = await backfill.pump_fetch()
                        if result.get("tried"):
                            logger.info(
                                "History fetch pump: tried=%s validated=%s failed=%s unsupported=%s requeued=%s",
                                result["tried"], result["validated"], result["failed"],
                                result["unsupported"], result["requeued"],
                            )
                            await asyncio.sleep(1.0)
                            continue
                    await asyncio.sleep(15)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning("History fetch pump error: %s: %s", type(exc).__name__, exc)
                    await asyncio.sleep(10)
        finally:
            pass

    async def on_ready(self) -> None:
        logger.info("VCT Tracker online as %s", self.user)
        if self.service.grid is not None and not self._discovery_task.is_running():
            await self._discover_once()

    async def _discover_once(self) -> None:
        try:
            report = await self.service.sync_schedule()
            logger.info("Discovery: %s", report.as_dict())
        except Exception:
            logger.exception("Discovery loop failed")

    async def _poll_once(self) -> None:
        try:
            result = await self.service.poll_active()
            reminders = await self.service.send_due_reminders()
            notified = await self.send_followed_notifications()
            logger.info("Poll: %s reminders: %s notifications: %s", result, reminders, notified)
        except Exception:
            logger.exception("Poll loop failed")

    # ---- slash commands --------------------------------------------------
    def _build_commands(self) -> None:
        vct = app_commands.Group(name="vct", description="ArrowWee's VCT Tracker")
        self.vct_group = vct

        def _names_autocomplete(names: list[str], current: str) -> list[app_commands.Choice[str]]:
            q = (current or "").lower()
            matches = [n for n in names if q in n.lower()] if q else list(names)
            return [app_commands.Choice(name=n[:100], value=n[:100]) for n in matches[:25]]

        # ---- home / lists ----
        @vct.command(name="home", description="Open the ArrowWee's VCT dashboard")
        async def home(interaction: discord.Interaction):
            await self.open_nav(interaction, "home", edit=False)

        @vct.command(name="live", description="Show live VALORANT matches")
        async def live(interaction: discord.Interaction):
            await self.open_nav(interaction, "live", edit=False)

        @vct.command(name="upcoming", description="Show the next scheduled VALORANT matches")
        async def upcoming(interaction: discord.Interaction):
            await self.open_nav(interaction, "upcoming", edit=False)

        @vct.command(name="results", description="Show completed VALORANT results (all tiers, filterable archive)")
        @app_commands.describe(team="Team name filter", event="Event or tournament name filter", region="Region filter",
                               days="Only results from the last N days", stage="Stage filter, for example Playoffs")
        async def results(
            interaction: discord.Interaction,
            team: str | None = None,
            event: str | None = None,
            region: str | None = None,
            days: app_commands.Range[int, 1, 4000] | None = None,
            stage: str | None = None,
        ):
            await interaction.response.defer(ephemeral=True)
            rows = self.db.query_results(team=team, event=event, region=region, days=days, stage=stage, limit=25)
            card = panels.render_match_list(rows, "results")
            await interaction.followup.send(**card_kwargs(card), view=ComponentView(self, card), ephemeral=True)

        @vct.command(name="events", description="Browse upcoming VALORANT events and qualifiers")
        async def events_cmd(interaction: discord.Interaction):
            await self.open_nav(interaction, "events", edit=False)

        # ---- match ----
        @vct.command(name="match", description="Show a match scorecard by GRID ID, team name, event or date")
        @app_commands.describe(match_id="GRID series ID, or search text such as team name / event / date",
                               date="Optional date filter (YYYY-MM-DD) when searching by text")
        async def match_cmd(interaction: discord.Interaction, match_id: str, date: str | None = None):
            query = match_id.strip()
            if self.db.get_match_row(query):
                await self.show_scorecard(interaction, query)
                return
            rows = self.db.search_matches(query, 25)
            if date:
                rows = [r for r in rows if str(r.get("scheduled_at") or "").startswith(date.strip())]
            if not rows:
                await interaction.response.send_message(
                    "No stored match found for that ID or search text. Try `/vct results` or `/vct search`.", ephemeral=True
                )
                return
            if len(rows) == 1:
                await self.show_scorecard(interaction, str(rows[0]["id"]))
                return
            card = panels.render_match_list(rows[:10], "results")
            await interaction.response.send_message(
                **card_kwargs(card), view=ComponentView(self, card), ephemeral=True
            )

        @match_cmd.autocomplete("match_id")
        async def match_ac(interaction: discord.Interaction, current: str):
            q = (current or "").lower()
            choices = []
            for row in self.db.list_match_rows(limit=100):
                label = f"{row['id']} · {row.get('team1_name')} vs {row.get('team2_name')}"
                if q and q not in label.lower():
                    continue
                choices.append(app_commands.Choice(name=label[:100], value=str(row["id"])))
                if len(choices) >= 25:
                    break
            return choices

        # ---- team ----
        @vct.command(name="team", description="Open a team profile with matches, roster and performance")
        @app_commands.describe(
            team="Team name or short name, for example LOUD",
            period="History filter (default: all stored history)",
            event="Optional event name filter, for example Masters",
        )
        @app_commands.choices(period=[
            app_commands.Choice(name="All career history", value="all"),
            app_commands.Choice(name="Current season", value="current_season"),
            app_commands.Choice(name="Previous season", value="previous_season"),
            app_commands.Choice(name="Last 30 days", value="30d"),
            app_commands.Choice(name="Last 90 days", value="90d"),
        ])
        async def team(interaction: discord.Interaction, team: str, period: str = "all", event: str | None = None):
            await interaction.response.defer(ephemeral=True)
            await self.team_command(interaction, team, period=period, event=event)

        @team.autocomplete("team")
        async def team_ac(interaction: discord.Interaction, current: str):
            return _names_autocomplete(self.db.distinct_team_names(), current)

        # ---- player ----
        @vct.command(name="player", description="Open a player profile with performance and agent pool")
        @app_commands.describe(
            name="Player nickname, for example Jamppi",
            period="History filter (default: all stored history)",
            recent="How many recent matches to prepare (5 to 50, or All)",
        )
        @app_commands.choices(period=[
            app_commands.Choice(name="All career history", value="all"),
            app_commands.Choice(name="Current season", value="current_season"),
            app_commands.Choice(name="Previous season", value="previous_season"),
            app_commands.Choice(name="Last 30 days", value="30d"),
            app_commands.Choice(name="Last 90 days", value="90d"),
        ], recent=[
            app_commands.Choice(name="Last 5", value="5"),
            app_commands.Choice(name="Last 10", value="10"),
            app_commands.Choice(name="Last 20", value="20"),
            app_commands.Choice(name="Last 50", value="50"),
            app_commands.Choice(name="All available", value="all"),
        ])
        async def player(interaction: discord.Interaction, name: str, period: str = "all", recent: str = "10"):
            await interaction.response.defer(ephemeral=True)
            await self.player_command(interaction, name, period=period, recent=recent)

        @player.autocomplete("name")
        async def player_ac(interaction: discord.Interaction, current: str):
            return _names_autocomplete(self.db.distinct_player_names(), current)

        # ---- event ----
        @vct.command(name="event", description="Open an event page with schedule, standings and teams")
        @app_commands.describe(name="Event name, for example VCT EMEA Kickoff")
        async def event(interaction: discord.Interaction, name: str):
            await self.event_command(interaction, name)

        @event.autocomplete("name")
        async def event_ac(interaction: discord.Interaction, current: str):
            return _names_autocomplete(self.db.distinct_event_names(), current)

        # ---- rankings ----
        @vct.command(name="rankings", description="Show ArrowWee's Power Ranking by region")
        @app_commands.describe(region="World, International, Americas, EMEA, Pacific or China")
        async def rankings_cmd(interaction: discord.Interaction, region: str = "World"):
            key = self._normalise_region(region)
            if key is None:
                await interaction.response.send_message(
                    "Choose a region: World, International, Americas, EMEA, Pacific or China.", ephemeral=True
                )
                return
            card = panels.render_rankings_panel(self.platform.rankings(key))
            await interaction.response.send_message(**card_kwargs(card), view=ComponentView(self, card), ephemeral=True)

        @rankings_cmd.autocomplete("region")
        async def rankings_ac(interaction: discord.Interaction, current: str):
            return _names_autocomplete(list(analytics.REGIONS), current)

        # ---- stats ----
        @vct.command(name="stats", description="Open the interactive statistics explorer")
        async def stats_cmd(interaction: discord.Interaction):
            view = StatsView(self)
            await interaction.response.send_message(**card_kwargs(view.card), view=view, ephemeral=True)

        # ---- compare ----
        @vct.command(name="compare", description="Compare two teams or two players")
        @app_commands.describe(kind="team or player", a="First team/player", b="Second team/player")
        @app_commands.choices(kind=[
            app_commands.Choice(name="Teams", value="team"),
            app_commands.Choice(name="Players", value="player"),
        ])
        async def compare_cmd(interaction: discord.Interaction, kind: str, a: str, b: str):
            await interaction.response.defer(ephemeral=True)
            if kind == "player":
                data = analytics.compare_players(self.db, a, b)
                card = panels.render_compare_players_panel(data)
            else:
                data = analytics.compare_teams(self.db, a, b)
                card = panels.render_compare_teams_panel(data)
            await interaction.followup.send(**card_kwargs(card), view=ComponentView(self, card), ephemeral=True)

        @compare_cmd.autocomplete("a")
        async def compare_a_ac(interaction: discord.Interaction, current: str):
            kind = getattr(interaction.namespace, "kind", "team")
            names = self.db.distinct_player_names() if kind == "player" else self.db.distinct_team_names()
            return _names_autocomplete(names, current)

        @compare_cmd.autocomplete("b")
        async def compare_b_ac(interaction: discord.Interaction, current: str):
            kind = getattr(interaction.namespace, "kind", "team")
            names = self.db.distinct_player_names() if kind == "player" else self.db.distinct_team_names()
            return _names_autocomplete(names, current)

        # ---- Phase 6: analytics, meta, maps, h2h, reports, digest ----
        @vct.command(name="meta", description="Agent meta: pick rates, win rates and top team compositions")
        @app_commands.describe(region="Americas, EMEA, Pacific, China or International", map_name="Map name, for example Ascent",
                               event="Event name filter", days="Only matches from the last N days")
        async def meta_cmd(
            interaction: discord.Interaction, region: str | None = None, map_name: str | None = None,
            event: str | None = None, days: app_commands.Range[int, 1, 3650] | None = None,
        ):
            await interaction.response.defer(ephemeral=True)
            data = intelligence.agent_meta(
                self.db, region=self._flex_region(region), map_name=map_name, event=event, days=days,
                min_maps=self.settings.stats_min_maps * 5,
            )
            card = product_panels.render_meta_panel(data)
            product_store.log_event(self.db, "meta_view", f"{region or 'All'}:{map_name or 'All'}"[:60])
            await interaction.followup.send(**card_kwargs(card), view=ComponentView(self, card), ephemeral=True)

        @meta_cmd.autocomplete("region")
        async def meta_region_ac(interaction: discord.Interaction, current: str):
            return _names_autocomplete(list(analytics.REGIONS), current)

        @meta_cmd.autocomplete("map_name")
        async def meta_map_ac(interaction: discord.Interaction, current: str):
            return _names_autocomplete(self.db.map_names(), current)

        @vct.command(name="maps", description="Map intelligence: play rates, best teams, agents and players by map")
        @app_commands.describe(map_name="Map name for detail view, for example Ascent", region="Region filter",
                               event="Event name filter", team="Team name filter", days="Only matches from the last N days")
        async def maps_cmd(
            interaction: discord.Interaction, map_name: str | None = None, region: str | None = None,
            event: str | None = None, team: str | None = None, days: app_commands.Range[int, 1, 3650] | None = None,
        ):
            await interaction.response.defer(ephemeral=True)
            data = intelligence.map_intelligence(
                self.db, map_name=map_name, region=self._flex_region(region), event=event, team=team, days=days
            )
            card = product_panels.render_maps_panel(data)
            product_store.log_event(self.db, "maps_view", str(map_name or "all")[:60])
            await interaction.followup.send(**card_kwargs(card), view=ComponentView(self, card), ephemeral=True)

        @maps_cmd.autocomplete("map_name")
        async def maps_map_ac(interaction: discord.Interaction, current: str):
            return _names_autocomplete(self.db.map_names(), current)

        @maps_cmd.autocomplete("team")
        async def maps_team_ac(interaction: discord.Interaction, current: str):
            return _names_autocomplete(self.db.distinct_team_names(), current)

        @vct.command(name="h2h", description="Head-to-head history between two teams")
        @app_commands.describe(team_a="First team", team_b="Second team")
        async def h2h_cmd(interaction: discord.Interaction, team_a: str, team_b: str):
            await interaction.response.defer(ephemeral=True)
            data = intelligence.head_to_head(self.db, team_a, team_b)
            if not data:
                await interaction.followup.send(
                    "No stored finished meetings found for those teams. Check the names with `/vct search` or `/vct team`.", ephemeral=True
                )
                return
            card = product_panels.render_h2h_panel(data)
            product_store.log_event(self.db, "h2h_view", f"{data['team_a']['name']} vs {data['team_b']['name']}"[:60])
            await interaction.followup.send(**card_kwargs(card), view=ComponentView(self, card), ephemeral=True)

        @h2h_cmd.autocomplete("team_a")
        async def h2h_a_ac(interaction: discord.Interaction, current: str):
            return _names_autocomplete(self.db.distinct_team_names(), current)

        @h2h_cmd.autocomplete("team_b")
        async def h2h_b_ac(interaction: discord.Interaction, current: str):
            return _names_autocomplete(self.db.distinct_team_names(), current)

        @vct.command(name="report", description="Build a shareable performance report for a player, team or event")
        @app_commands.describe(kind="Report type", name="Player nickname, team name or event name")
        @app_commands.choices(kind=[
            app_commands.Choice(name="Player", value="player"),
            app_commands.Choice(name="Team", value="team"),
            app_commands.Choice(name="Event", value="event"),
        ])
        async def report_cmd(interaction: discord.Interaction, kind: str, name: str):
            await interaction.response.defer(ephemeral=True)
            data = product_service.build_report(self, kind, name)
            if not data:
                await interaction.followup.send("No stored data found for that report. Check the name with `/vct search`.", ephemeral=True)
                return
            card = product_panels.render_report_panel(kind, data)
            product_store.log_event(self.db, "report_view", f"{kind}:{name}"[:60])
            await interaction.followup.send(**card_kwargs(card), view=ComponentView(self, card), ephemeral=True)

        @report_cmd.autocomplete("name")
        async def report_name_ac(interaction: discord.Interaction, current: str):
            kind = getattr(interaction.namespace, "kind", "player")
            names = self.db.distinct_player_names() if kind == "player" else (
                self.db.distinct_team_names() if kind == "team" else self.db.distinct_event_names()
            )
            return _names_autocomplete(names, current)

        @vct.command(name="digest", description="Weekly esports digest: results, fixtures, agents and player form")
        async def digest_cmd(interaction: discord.Interaction):
            await interaction.response.defer(ephemeral=True)
            card = product_panels.render_digest_panel(intelligence.weekly_digest(self.db, days=7))
            product_store.log_event(self.db, "digest_view", "")
            await interaction.followup.send(**card_kwargs(card), view=ComponentView(self, card), ephemeral=True)

        # ---- Phase 6: personalization, pick'em, MVP ----
        @vct.command(name="pickem", description="Predict upcoming match winners (free points, no betting)")
        async def pickem_cmd(interaction: discord.Interaction):
            await self.open_nav(interaction, "pickem", edit=False)

        @vct.command(name="me", description="Your personal VCT home: favourites, alerts, Pick'em and recent views")
        async def me_cmd(interaction: discord.Interaction):
            await self.open_nav(interaction, "me", edit=False)

        @vct.command(name="follow", description="Follow a team, player, event, region or map")
        @app_commands.describe(kind="team, player, event, region or map", name="Name to follow")
        async def follow_cmd(interaction: discord.Interaction, kind: str, name: str):
            k = self._follow_kind(kind)
            if not k:
                await interaction.response.send_message("Kind must be team, player, event, region or map.", ephemeral=True)
                return
            label, key, err = self._resolve_follow(k, name)
            if err:
                await interaction.response.send_message(err, ephemeral=True)
                return
            following = product_store.follow(self.db, str(interaction.user.id), k, key, label)
            product_store.log_event(self.db, "follow", f"{k}:{label}"[:60])
            if following:
                msg = f"✅ Following {k} **{label}**. See it in `/vct me`."
            else:
                msg = f"➖ Unfollowed {k} **{label}**."
            await interaction.response.send_message(msg, ephemeral=True)

        @follow_cmd.autocomplete("kind")
        async def follow_kind_ac(interaction: discord.Interaction, current: str):
            return _names_autocomplete(["team", "player", "event", "region", "map"], current)

        @vct.command(name="unfollow", description="Unfollow a team, player, event, region or map (or all of one kind)")
        @app_commands.describe(kind="team, player, event, region or map", name="Name to remove; leave empty to remove all of that kind")
        async def unfollow_cmd(interaction: discord.Interaction, kind: str, name: str | None = None):
            k = self._follow_kind(kind)
            if not k:
                await interaction.response.send_message("Kind must be team, player, event, region or map.", ephemeral=True)
                return
            key = None
            if name:
                _label, key, _err = self._resolve_follow(k, name)
                key = key or name.strip().lower()
            removed = product_store.unfollow(self.db, str(interaction.user.id), k, key) if name else product_store.unfollow(self.db, str(interaction.user.id), k)
            product_store.log_event(self.db, "unfollow", k)
            await interaction.response.send_message(
                f"Removed {removed} {k} follow(s)." if removed else "Nothing matched your follows.", ephemeral=True
            )

        @unfollow_cmd.autocomplete("kind")
        async def unfollow_kind_ac(interaction: discord.Interaction, current: str):
            return _names_autocomplete(["team", "player", "event", "region", "map"], current)

        @vct.command(name="mvp", description="Vote for the community MVP of a finished stored match")
        @app_commands.describe(match_id="GRID series ID of a finished match")
        async def mvp_cmd(interaction: discord.Interaction, match_id: str):
            row = self.db.get_match_row(match_id.strip())
            if not row:
                await interaction.response.send_message("Match not found. Use `/vct results` to find a match ID.", ephemeral=True)
                return
            candidates = product_service.mvp_candidates(self.db, str(row["id"]))
            if not candidates:
                await interaction.response.send_message(
                    "No stored player statistics for this match yet, so MVP voting is not open. It opens when the match state is stored.",
                    ephemeral=True,
                )
                return
            view = MvpView(self, str(interaction.user.id), str(row["id"]))
            product_store.log_event(self.db, "mvp_open", str(row["id"]))
            await interaction.response.send_message(**card_kwargs(view.card), view=view, ephemeral=True)

        @mvp_cmd.autocomplete("match_id")
        async def mvp_ac(interaction: discord.Interaction, current: str):
            q = (current or "").lower()
            choices = []
            for row in self.db.query_results(limit=25):
                label = f"{row['id']} · {row.get('team1_name')} {row.get('series1')}-{row.get('series2')} {row.get('team2_name')}"
                if q and q not in label.lower():
                    continue
                choices.append(app_commands.Choice(name=label[:100], value=str(row["id"])))
                if len(choices) >= 25:
                    break
            return choices

        # ---- search (favorites and alerts live in the dashboard buttons and /vct me) ----
        @vct.command(name="search", description="Search teams, players, events and stored matches")
        @app_commands.describe(query="Name, event or match ID")
        async def search_cmd(interaction: discord.Interaction, query: str):
            await interaction.response.defer(ephemeral=True)
            results = await self.platform.search(query)
            card = panels.render_search_panel(results)
            await interaction.followup.send(**card_kwargs(card), view=ComponentView(self, card), ephemeral=True)

        # ---- status ----
        @vct.command(name="status", description="Show data connection, freshness and stored match status")
        async def status(interaction: discord.Interaction):
            st = await self.service.get_status()
            active = st["active"]
            lines = [
                f"**GRID API configured:** {'yes' if st['grid_configured'] else 'no (set GRID_API_KEY)'}",
                f"**Last Central Data success:** {st['last_central_success'] or 'never'}",
                f"**Last Series State success:** {st['last_series_success'] or 'never'}",
                f"**Series State access:** {'working' if st['last_series_success'] else 'never succeeded yet - live scorecards need a successful Series State fetch'}",
                f"**Last discovery:** {((st.get('last_discovery') or {}).get('finished_at') or 'never')} ({'ok' if ((st.get('last_discovery') or {}).get('ok')) else 'no successful run recorded'})",
                f"**Last error:** {st['last_error'] or 'none'}",
                f"**Data delay:** about {st['data_delay_minutes']} minutes (Open Access)",
                f"**Stored matches:** upcoming {active['upcoming']} · live {active['live']} · finished {active['finished']} · postponed {active['postponed']} · cancelled {active['cancelled']}",
                f"**Live matches with stale data:** {st['stale_live']}",
                f"**Dashboard message:** {'configured' if self.db.get_setting('dashboard_message_id') else 'not posted yet'} · **GRID cache entries:** {self.db.cache_count()} · **Favorites:** {self.db.favorite_count()}",
            ]
            embed = discord.Embed(title="🩺 VCT TRACKER STATUS", description="\n".join(lines), color=0xE0464B)
            await interaction.response.send_message(embed=embed, ephemeral=True)

        # ---- admin ----
        admin = app_commands.Group(name="admin", description="VCT tracker administrator commands", default_permissions=discord.Permissions(manage_guild=True))
        vct.add_command(admin)

        async def require_admin(interaction: discord.Interaction) -> bool:
            perms = interaction.user.guild_permissions if hasattr(interaction.user, "guild_permissions") else None
            if perms is None or not (perms.manage_guild or perms.administrator):
                await interaction.response.send_message("You need Manage Server permission for this command.", ephemeral=True)
                return False
            return True

        async def post_alerts_panel(interaction: discord.Interaction, *, deferred: bool = False) -> None:
            if not deferred:
                await interaction.response.defer(ephemeral=True)
            channel = self.target_channel()
            if channel is None:
                await interaction.followup.send("Set the target channel first with `/vct admin set-channel`.", ephemeral=True)
                return
            card = render_alerts_panel(self._alert_role_map())
            panel_id = self.db.get_setting("alerts_panel_message_id")
            msg = None
            if panel_id:
                try:
                    msg = channel.get_partial_message(int(panel_id))
                    await msg.edit(**card_kwargs(card, edit=True), view=AlertsView(self))
                except discord.NotFound:
                    msg = None
            if msg is None:
                msg = await channel.send(**card_kwargs(card), view=AlertsView(self))
            self.db.set_setting("alerts_panel_message_id", msg.id)
            await interaction.followup.send(f"Alerts panel is ready in {channel.mention}.", ephemeral=True)

        @admin.command(name="configure", description="Set dashboard channel and refresh interval")
        @app_commands.describe(channel="Channel for the persistent dashboard", dashboard_minutes="Dashboard refresh interval in minutes (2-60)")
        async def configure_cmd(
            interaction: discord.Interaction,
            channel: discord.TextChannel | None = None,
            dashboard_minutes: app_commands.Range[int, 2, 60] | None = None,
        ):
            if not await require_admin(interaction):
                return
            await interaction.response.defer(ephemeral=True)
            if channel is not None:
                self.db.set_setting("target_channel_id", channel.id)
            if dashboard_minutes is not None:
                seconds = int(dashboard_minutes) * 60
                self.db.set_setting("dashboard_interval_seconds", seconds)
                try:
                    await self._dashboard_task.change_interval(seconds=max(120, seconds))
                except Exception:
                    logger.exception("Could not change dashboard interval")
            result = await self.refresh_dashboard(force=True)
            target = self.target_channel()
            await interaction.followup.send(
                f"Dashboard configuration saved for {target.mention if target else 'no channel'}. "
                f"Refresh every {self._dashboard_interval() // 60} min. Result: "
                f"{'message ' + str(result.get('message_id')) if result.get('ok') else result.get('error')}",
                ephemeral=True,
            )

        @admin.command(name="cache", description="Clear the shared GRID cache or refresh the dashboard")
        @app_commands.choices(action=[
            app_commands.Choice(name="Clear all cached GRID data", value="clear"),
            app_commands.Choice(name="Refresh dashboard now", value="refresh"),
        ])
        async def cache_cmd(interaction: discord.Interaction, action: str = "clear"):
            if not await require_admin(interaction):
                return
            await interaction.response.defer(ephemeral=True)
            if action == "refresh":
                result = await self.refresh_dashboard(force=True)
                await interaction.followup.send(f"Dashboard refresh: {'ok, message ' + str(result.get('message_id')) if result.get('ok') else result.get('error')}", ephemeral=True)
                return
            count = self.db.cache_clear()
            await interaction.followup.send(f"Cleared {count} cached GRID entry/entries. Cache size is now {self.db.cache_count()}.", ephemeral=True)

        @admin.command(name="health", description="Show extended health: dashboard, cache, favorites and data state")
        async def health_cmd(interaction: discord.Interaction):
            if not await require_admin(interaction):
                return
            st = await self.service.get_status()
            active = st["active"]
            lines = [
                f"**GRID configured:** {'yes' if st['grid_configured'] else 'no'}",
                f"**Last Central success:** {st['last_central_success'] or 'never'}",
                f"**Last Series success:** {st['last_series_success'] or 'never'}",
                f"**Last discovery:** {((st.get('last_discovery') or {}).get('finished_at') or 'never')} ({'ok' if ((st.get('last_discovery') or {}).get('ok')) else 'no'})",
                f"**Last error:** {st['last_error'] or 'none'}",
                f"**Matches:** upcoming {active['upcoming']} · live {active['live']} · finished {active['finished']} · postponed {active['postponed']} · cancelled {active['cancelled']}",
                f"**Stale live matches:** {st['stale_live']}",
                f"**Dashboard message ID:** {self.db.get_setting('dashboard_message_id') or 'none'}",
                f"**Dashboard refresh:** every {self._dashboard_interval() // 60} min",
                f"**Cache entries:** {self.db.cache_count()} / {Database.CACHE_MAX_ENTRIES}",
                f"**Favorites stored:** {self.db.favorite_count()}",
                f"**Data delay:** about {st['data_delay_minutes']} min (GRID Open Access)",
            ]
            embed = discord.Embed(title="🩺 VCT TRACKER HEALTH", description="\n".join(lines), color=0x3B82F6)
            await interaction.response.send_message(embed=embed, ephemeral=True)

        @admin.command(name="status", description="Alias for /vct admin health")
        async def admin_status_cmd(interaction: discord.Interaction):
            await health_cmd.callback(interaction)  # type: ignore[attr-defined]

        @admin.command(name="alerts", description="Post or refresh the VCT alerts role panel")
        async def alerts_admin(interaction: discord.Interaction):
            if not await require_admin(interaction):
                return
            await post_alerts_panel(interaction)

        @admin.command(name="set-channel", description="Set the VCT Live Centre channel")
        async def set_channel(interaction: discord.Interaction, channel: discord.TextChannel):
            if not await require_admin(interaction):
                return
            self.db.set_setting("target_channel_id", channel.id)
            await interaction.response.send_message(f"VCT target channel set to {channel.mention}.", ephemeral=True)

        @admin.command(name="set-alerts-role", description="Set the main VCT Match Alerts role")
        async def set_alerts_role(interaction: discord.Interaction, role: discord.Role, region: str = "all"):
            if not await require_admin(interaction):
                return
            region = region.strip().lower()
            if region == "all":
                self.db.set_setting("alerts_role_id", role.id)
            elif region in {"americas", "emea", "pacific", "china"}:
                roles = self._regional_alert_roles()
                roles[{"emea": "EMEA"}.get(region, region.capitalize())] = role.id
                self.db.set_setting("regional_alert_role_ids", roles)
            else:
                await interaction.response.send_message("Region must be all, americas, emea, pacific or china.", ephemeral=True)
                return
            await interaction.response.send_message(f"Alert role saved for **{region}**: {role.mention}", ephemeral=True)

        @admin.command(name="allow-event", description="Allow a tournament name pattern that the filter misses")
        async def allow_event(interaction: discord.Interaction, tournament_name: str):
            if not await require_admin(interaction):
                return
            self.service.allow_event(tournament_name)
            await interaction.response.send_message(f"Allowlisted tournament name: `{tournament_name}`. Run `/vct admin sync` to refresh.", ephemeral=True)

        @admin.command(name="block-event", description="Block a tournament name from the VCT feed")
        async def block_event(interaction: discord.Interaction, tournament_name: str):
            if not await require_admin(interaction):
                return
            self.service.block_event(tournament_name)
            await interaction.response.send_message(f"Blocked tournament name: `{tournament_name}`.", ephemeral=True)

        @admin.command(name="set-vlr", description="Save an admin-verified VLR.gg match page URL")
        @app_commands.describe(match_id="GRID series ID", url="Exact verified VLR.gg match page URL")
        async def set_vlr(interaction: discord.Interaction, match_id: str, url: str):
            if not await require_admin(interaction):
                return
            ok, message = self.service.set_vlr_url(match_id.strip(), url.strip())
            await interaction.response.send_message(message, ephemeral=True)

        @admin.command(name="cancel", description="Mark a match as cancelled and skip its reminder")
        async def cancel_cmd(interaction: discord.Interaction, match_id: str, reason: str = "Cancelled by admin"):
            if not await require_admin(interaction):
                return
            ok = self.service.cancel_match(match_id.strip(), reason)
            await interaction.response.send_message("Match marked cancelled." if ok else "Match not found.", ephemeral=True)

        @admin.command(name="setup-alerts", description="Post the self-selectable VCT alerts role panel")
        async def setup_alerts(interaction: discord.Interaction):
            if not await require_admin(interaction):
                return
            await post_alerts_panel(interaction)

        @admin.command(name="analytics", description="Private usage analytics: commands, views, Pick'em and cache")
        @app_commands.describe(days="Lookback window in days (1-365)")
        async def analytics_cmd(interaction: discord.Interaction, days: app_commands.Range[int, 1, 365] = 30):
            if not await require_admin(interaction):
                return
            await interaction.response.defer(ephemeral=True)
            data = product_service.analytics_summary(self.db, days=days)
            data["cache_hits"] = self.db.get_setting("counter_cache_hits") or 0
            data["cache_misses"] = self.db.get_setting("counter_cache_misses") or 0
            card = product_panels.render_analytics_panel(data)
            await interaction.followup.send(**card_kwargs(card), view=ComponentView(self, card), ephemeral=True)

        @admin.command(name="entitlement", description="Simulate a feature tier for one member (no payments active)")
        @app_commands.describe(user="Member", tier="free, pro, server_pro, organization or reset")
        async def entitlement_cmd(interaction: discord.Interaction, user: discord.Member, tier: str):
            if not await require_admin(interaction):
                return
            try:
                self.entitlements.set_override(str(user.id), tier.strip().lower() or None)
            except ValueError as exc:
                await interaction.response.send_message(str(exc), ephemeral=True)
                return
            current = self.entitlements.tier_for(str(user.id))
            await interaction.response.send_message(f"Entitlement tier for {user.mention} is now **{current}** (simulation only; all features are currently free).", ephemeral=True)

        @admin.command(name="digest_setup", description="Set the weekly digest channel and turn automatic digest posts on or off")
        @app_commands.describe(channel="Channel for weekly digests", enabled="Turn automatic weekly digest posts on or off")
        async def digest_setup_cmd(interaction: discord.Interaction, channel: discord.TextChannel | None = None, enabled: bool | None = None):
            if not await require_admin(interaction):
                return
            if channel is not None:
                self.db.set_setting("digest_channel_id", channel.id)
            if enabled is not None:
                self.db.set_setting("weekly_digest_enabled", "1" if enabled else "0")
            target = self.db.get_setting("digest_channel_id")
            state = "ON" if str(self.db.get_setting("weekly_digest_enabled") or "0") in ("1", "true", "True") else "OFF"
            await interaction.response.send_message(
                f"Weekly digest: **{state}** · channel: {f'<#{target}>' if target else 'default VCT channel'} · last posted: {self.db.get_setting('last_weekly_digest') or 'never'}.",
                ephemeral=True,
            )

        # ---- historical backfill administration ---------------------------
        # Discord allows command groups to nest only one level, so backfill is a
        # top-level group (its commands keep Manage Server permission checks).
        backfill = app_commands.Group(
            name="backfill", description="Historical data backfill controls",
            default_permissions=discord.Permissions(manage_guild=True),
        )

        @backfill.command(name="status", description="Show historical backfill progress, queue and database usage")
        async def backfill_status(interaction: discord.Interaction):
            if not await require_admin(interaction):
                return
            await interaction.response.defer(ephemeral=True)
            st = self.service.backfill.status()
            db_kb = round(int(st.get("db_bytes") or 0) / 1024, 1)
            lines = [
                f"**State:** {'paused' if st.get('paused') else 'running'} · discovery partitions {st['partitions_done']}/{st['partitions_total']}",
                f"**Current partition:** {st.get('current_partition') or 'none'} · oldest loaded period: {(self.db.get_setting('history_cursor') or 'unknown')[:10]}",
                f"**Discovered series:** {st['total']} · validated/stored: {st['done']} · queued: {st['queued']} · failed: {st['failed']} · unsupported: {st['unsupported']}",
                f"**Series State coverage:** {st['coverage_percent']}% · all series processed: {st.get('processed_percent', st['coverage_percent'])}% · complete: {'yes' if st['complete'] else 'no'}",
                f"**Period:** {st.get('period_start') or '—'} → {st.get('period_end') or '—'} · matches {st['matches']} · maps {st['maps']} · player appearances {st['player_appearances']}",
                f"**Estimated cycles remaining:** {st['estimated_cycles_remaining']} (each discovery cycle is ~15 min)",
                f"**Rate limits:** Central {st['rate_limits']['central_per_minute']}/min · Series State {st['rate_limits']['series_state_per_minute']}/min · 6/min per series",
                f"**SQLite size:** {db_kb} KB · last sync: {str(st.get('last_sync') or 'never')[:16]}",
            ]
            embed = discord.Embed(title="🗂 HISTORICAL BACKFILL STATUS", description="\n".join(lines), color=0x6366F1)
            await interaction.followup.send(embed=embed, ephemeral=True)

        @backfill.command(name="start", description="Start or resume the historical backfill")
        async def backfill_start(interaction: discord.Interaction):
            if not await require_admin(interaction):
                return
            self.service.backfill.start()
            await interaction.response.send_message("Historical backfill is active. It runs inside the discovery loop with a small budget per cycle.", ephemeral=True)

        @backfill.command(name="pause", description="Pause the historical backfill safely at the last checkpoint")
        async def backfill_pause(interaction: discord.Interaction):
            if not await require_admin(interaction):
                return
            self.service.backfill.pause()
            await interaction.response.send_message("Historical backfill paused. Progress and cursors are saved; `/vct admin backfill resume` continues from the same point.", ephemeral=True)

        @backfill.command(name="resume", description="Resume the historical backfill from the last checkpoint")
        async def backfill_resume(interaction: discord.Interaction):
            if not await require_admin(interaction):
                return
            self.service.backfill.resume()
            await interaction.response.send_message("Historical backfill resumed.", ephemeral=True)

        @backfill.command(name="retry", description="Retry failed historical series (all, or one GRID series ID)")
        @app_commands.describe(series_id="Optional GRID series ID; leave empty to retry every failed series")
        async def backfill_retry(interaction: discord.Interaction, series_id: str | None = None):
            if not await require_admin(interaction):
                return
            count = self.service.backfill.retry_failed(series_id.strip() if series_id else None)
            await interaction.response.send_message(f"Queued {count} historical series for retry.", ephemeral=True)

        @backfill.command(name="coverage", description="Show historical data completeness by year")
        async def backfill_coverage(interaction: discord.Interaction):
            if not await require_admin(interaction):
                return
            await interaction.response.defer(ephemeral=True)
            summary = self.service.backfill.coverage_summary()
            rows = self.service.backfill.coverage_by_year()
            quality = self.service.backfill.quality_report()
            q_line = ""
            if quality:
                q_line = (
                    f"**Data quality:** {'OK' if quality['ok'] else 'ISSUES'} · team identity mismatches {quality['team_identity_mismatches']} · "
                    f"unknown winners {quality['game_winner_unknown'] + quality['series_winner_unknown']} · "
                    f"series score conflicts {quality['series_winner_fewer_points']} · "
                    f"map/agent rows unresolved {quality['map_agent_rows_with_winner_mismatch']}"
                )
            info = quality.get("informational") or {}
            gap_line = ""
            if info:
                gap_line = (
                    f"**Source gaps:** matches without player rows {info.get('matches_without_player_rows', 0)} · "
                    f"unfinished map player rows {info.get('unfinished_game_player_rows', 0)} · "
                    f"map score anomalies {info.get('game_winner_fewer_points', 0) + info.get('game_winner_tied_score', 0)}"
                )
            lines = [
                f"**Overall Series State coverage:** {summary['coverage_percent']}% · all series processed: {summary.get('processed_percent', summary['coverage_percent'])}% · complete: {'yes' if summary['complete'] else 'no'}",
                f"**Discovered:** {summary['total']} · stored/validated: {summary['done']} · queued: {summary['queued']} · failed: {summary['failed']} · unsupported: {summary['unsupported']}",
            ]
            if q_line:
                lines.append(q_line)
            if gap_line:
                lines.append(gap_line)
            lines += [
                "",
                "**Year | Discovered | Fetched | Maps | Coverage**",
            ]
            for r in rows:
                lines.append(f"{r['year']} | {r['discovered']} | {r['fetched']} | {r['maps']} | {r['coverage']}%")
            if not rows:
                lines.append("No historical series stored yet.")
            lines.append("\nCoverage = validated series / discovered series. Unsupported = GRID Open Access has no usable Series State.")
            text = "\n".join(lines)
            embed = discord.Embed(title="📊 HISTORICAL DATA COVERAGE", description=text[:4000], color=0x6366F1)
            await interaction.followup.send(embed=embed, ephemeral=True)

        @admin.command(name="sync", description="Run official VCT schedule discovery now")
        async def sync_cmd(interaction: discord.Interaction):
            if not await require_admin(interaction):
                return
            await interaction.response.defer(ephemeral=True)
            report = await self.service.sync_schedule()
            await interaction.followup.send(f"Sync: {report.as_dict()}", ephemeral=True)

        @admin.command(name="poll", description="Poll active match states now")
        async def poll_cmd(interaction: discord.Interaction):
            if not await require_admin(interaction):
                return
            await interaction.response.defer(ephemeral=True)
            result = await self.service.poll_active()
            reminders = await self.service.send_due_reminders()
            await interaction.followup.send(f"Poll: {result} · Reminders: {reminders}", ephemeral=True)

        self.tree.add_command(vct, guild=self.guild_obj)
        self.tree.add_command(backfill, guild=self.guild_obj)

    @staticmethod
    def _normalise_region(value: str | None) -> str | None:
        if not value:
            return "World"
        mapping = {
            "world": "World", "international": "International", "americas": "Americas",
            "emea": "EMEA", "pacific": "Pacific", "china": "China",
        }
        return mapping.get(value.strip().lower())
