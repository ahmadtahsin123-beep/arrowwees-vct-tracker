from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any

import discord
from discord import app_commands
from discord.ext import tasks

from . import analytics, panels
from .competitions import clean_event_name
from .config import Settings
from .database import Database
from .models import MatchRecord, utc_now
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
        for task in (self._poll_task, self._discovery_task, self._dashboard_task):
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
        embed = embed_from_card(card)
        view = ComponentView(self, card, timeout=None) if card.buttons else None
        if match.message_id:
            partial = channel.get_partial_message(match.message_id)
            try:
                await partial.edit(embed=embed, view=view)
                return channel.id, match.message_id
            except discord.NotFound:
                # Keep the record alive: recreate the persistent message if an
                # admin manually deleted it. Completed records are normally never deleted.
                pass
        msg = await channel.send(embed=embed, view=view)
        return channel.id, msg.id

    async def send_reminder(self, match: MatchRecord, card: RenderedCard) -> int | None:
        channel = self.target_channel(match)
        if channel is None:
            raise RuntimeError("VCT target channel is not configured")
        view = LinkOnlyView(card) if card.buttons else None
        allowed = discord.AllowedMentions(roles=True, users=False, everyone=False)
        msg = await channel.send(content=card.content or None, embed=embed_from_card(card), view=view, allowed_mentions=allowed)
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
        embed = embed_from_card(card)
        view = ComponentView(self, card, timeout=None)
        if message_id:
            try:
                partial = channel.get_partial_message(int(message_id))
                await partial.edit(embed=embed, view=view)
                self.db.set_setting("dashboard_hash", card.hash)
                return {"ok": True, "edited": True, "message_id": int(message_id)}
            except discord.NotFound:
                logger.warning("Dashboard message was deleted; posting a new dashboard message")
        msg = await channel.send(
            embed=embed, view=view, allowed_mentions=discord.AllowedMentions.none()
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
        embed = embed_from_card(card)
        if edit:
            if deferred:
                await interaction.edit_original_response(embed=embed, view=view)
            else:
                await interaction.response.edit_message(embed=embed, view=view)
        else:
            if deferred:
                await interaction.followup.send(embed=embed, view=view, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    async def open_nav(self, interaction: discord.Interaction, target: str, *, edit: bool = False) -> None:
        target = (target or "home").lower()
        if target == "home":
            await interaction.response.defer(ephemeral=not edit)
            data = await self.platform.dashboard_data()
            card = panels.render_dashboard(data, refresh_seconds=self._dashboard_interval())
            await self._deliver(interaction, card, edit=edit, deferred=True)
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
        await interaction.response.send_message(embed=embed_from_card(card), view=view, ephemeral=True)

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
                await interaction.response.send_message(embed=embed_from_card(card), view=view, ephemeral=True)
                return
            await interaction.response.edit_message(embed=embed_from_card(card), view=view)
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
            await interaction.edit_original_response(embed=embed_from_card(view.card), view=view)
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
            await interaction.edit_original_response(embed=embed_from_card(view.card), view=view)
            return
        if custom_id == "vct:pick:event" and values:
            await interaction.response.defer()
            data = await self.platform.get_event_data(values[0])
            if not data:
                await interaction.followup.send("Event not found in stored matches or GRID.", ephemeral=True)
                return
            view = EventView(self, data)
            await interaction.edit_original_response(embed=embed_from_card(view.card), view=view)
            return
        if custom_id == "vct:rank:region" and values:
            rankings = self.platform.rankings(values[0])
            card = panels.render_rankings_panel(rankings)
            view = ComponentView(self, card)
            if self._is_channel_message(interaction):
                await interaction.response.send_message(embed=embed_from_card(card), view=view, ephemeral=True)
            else:
                await interaction.response.edit_message(embed=embed_from_card(card), view=view)
            return
        if custom_id == "vct:fav:remove" and values:
            raw = values[0]
            kind, _, key = raw.partition(":")
            self.db.remove_favorite(str(interaction.user.id), kind, key)
            card = panels.render_favorites_panel(self.db.list_favorites(str(interaction.user.id)))
            view = ComponentView(self, card)
            if self._is_channel_message(interaction):
                await interaction.response.send_message(embed=embed_from_card(card), view=view, ephemeral=True)
            else:
                await interaction.response.edit_message(embed=embed_from_card(card), view=view)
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
    async def team_command(self, interaction: discord.Interaction, team: str, *, deferred: bool = True) -> None:
        if not deferred:
            await interaction.response.defer(ephemeral=True)
        profile = await self.platform.get_team_data(team)
        if not profile:
            msg = "No stored VALORANT matches or GRID team found for that name. Try `/vct search query:` or `/vct team LOUD`."
            if deferred:
                await interaction.followup.send(msg, ephemeral=True)
            else:
                await interaction.followup.send(msg, ephemeral=True)
            return
        view = TeamView(self, profile)
        view.user_id = str(interaction.user.id)
        view._build()
        await interaction.followup.send(embed=embed_from_card(view.card), view=view, ephemeral=True)

    async def player_command(self, interaction: discord.Interaction, name: str, *, deferred: bool = True) -> None:
        if not deferred:
            await interaction.response.defer(ephemeral=True)
        profile = await self.platform.get_player_data(name)
        if not profile:
            msg = "No stored statistics or GRID player found for that name. Try `/vct search query:`."
            await interaction.followup.send(msg, ephemeral=True)
            return
        view = PlayerView(self, profile)
        view.user_id = str(interaction.user.id)
        view._build()
        await interaction.followup.send(embed=embed_from_card(view.card), view=view, ephemeral=True)

    async def event_command(self, interaction: discord.Interaction, name: str) -> None:
        await interaction.response.defer(ephemeral=True)
        data = await self.platform.get_event_data(name)
        if not data:
            await interaction.followup.send("No stored matches or GRID event found for that name. Try `/vct events` or `/vct search query:`.", ephemeral=True)
            return
        view = EventView(self, data)
        await interaction.followup.send(embed=embed_from_card(view.card), view=view, ephemeral=True)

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
            logger.info("Poll: %s reminders: %s", result, reminders)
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

        @vct.command(name="results", description="Show recently completed VALORANT matches")
        async def results(interaction: discord.Interaction):
            await self.open_nav(interaction, "results", edit=False)

        @vct.command(name="schedule", description="Show upcoming VALORANT fixtures")
        async def schedule(interaction: discord.Interaction):
            await self.open_nav(interaction, "schedule", edit=False)

        @vct.command(name="events", description="Browse upcoming VALORANT events and qualifiers")
        async def events_cmd(interaction: discord.Interaction):
            await self.open_nav(interaction, "events", edit=False)

        # ---- match ----
        @vct.command(name="match", description="Show a match and its interactive scorecard")
        @app_commands.describe(match_id="GRID series ID (stored in the match record)")
        async def match_cmd(interaction: discord.Interaction, match_id: str):
            await self.show_scorecard(interaction, match_id.strip())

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
        @app_commands.describe(team="Team name or short name, for example LOUD")
        async def team(interaction: discord.Interaction, team: str):
            await interaction.response.defer(ephemeral=True)
            await self.team_command(interaction, team)

        @team.autocomplete("team")
        async def team_ac(interaction: discord.Interaction, current: str):
            return _names_autocomplete(self.db.distinct_team_names(), current)

        # ---- player ----
        @vct.command(name="player", description="Open a player profile with performance and agent pool")
        @app_commands.describe(name="Player nickname, for example Jamppi")
        async def player(interaction: discord.Interaction, name: str):
            await interaction.response.defer(ephemeral=True)
            await self.player_command(interaction, name)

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
            await interaction.response.send_message(embed=embed_from_card(card), view=ComponentView(self, card), ephemeral=True)

        @rankings_cmd.autocomplete("region")
        async def rankings_ac(interaction: discord.Interaction, current: str):
            return _names_autocomplete(list(analytics.REGIONS), current)

        # ---- stats ----
        @vct.command(name="stats", description="Open the interactive statistics explorer")
        async def stats_cmd(interaction: discord.Interaction):
            view = StatsView(self)
            await interaction.response.send_message(embed=embed_from_card(view.card), view=view, ephemeral=True)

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
            await interaction.followup.send(embed=embed_from_card(card), view=ComponentView(self, card), ephemeral=True)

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

        # ---- favorites / alerts / search ----
        @vct.command(name="favorites", description="Show your followed teams and players")
        async def favorites(interaction: discord.Interaction):
            card = panels.render_favorites_panel(self.db.list_favorites(str(interaction.user.id)))
            await interaction.response.send_message(embed=embed_from_card(card), view=ComponentView(self, card), ephemeral=True)

        @vct.command(name="alerts", description="Configure your VCT match alert roles")
        async def alerts_cmd(interaction: discord.Interaction):
            card = render_alerts_panel(self._alert_role_map())
            await interaction.response.send_message(embed=embed_from_card(card), view=AlertsView(self), ephemeral=True)

        @vct.command(name="search", description="Search teams, players, events and stored matches")
        @app_commands.describe(query="Name, event or match ID")
        async def search_cmd(interaction: discord.Interaction, query: str):
            await interaction.response.defer(ephemeral=True)
            results = await self.platform.search(query)
            card = panels.render_search_panel(results)
            await interaction.followup.send(embed=embed_from_card(card), view=ComponentView(self, card), ephemeral=True)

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
                    await msg.edit(embed=embed_from_card(card), view=AlertsView(self))
                except discord.NotFound:
                    msg = None
            if msg is None:
                msg = await channel.send(embed=embed_from_card(card), view=AlertsView(self))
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

    @staticmethod
    def _normalise_region(value: str | None) -> str | None:
        if not value:
            return "World"
        mapping = {
            "world": "World", "international": "International", "americas": "Americas",
            "emea": "EMEA", "pacific": "Pacific", "china": "China",
        }
        return mapping.get(value.strip().lower())
