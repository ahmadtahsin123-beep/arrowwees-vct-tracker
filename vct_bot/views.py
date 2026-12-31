"""Discord UI views and modals. Requires discord.py (not imported by tests)."""
from __future__ import annotations

import io
from typing import Any, Awaitable, Callable

import discord

from . import graphics, panels
from .analytics import METRICS, REGIONS
from .render import RenderedCard, render_alerts_panel, render_scorecard


def embed_from_card(card: RenderedCard) -> discord.Embed:
    return discord.Embed.from_dict(card.embeds[0]) if card.embeds else discord.Embed()


def card_kwargs(card: RenderedCard, *, edit: bool = False) -> dict[str, Any]:
    """Build send/edit keyword arguments for a card, with a rendered image.

    The embed text is drawn into a branded PNG (or animated GIF for live
    matches). The message keeps a slim embed with the image attached. If image
    rendering fails, the original text embed is sent unchanged.
    """
    if not card.embeds:
        return {"embed": embed_from_card(card)}
    try:
        rendered = graphics.render_card_image(card.embeds[0])
    except Exception:
        rendered = None
    if not rendered:
        return {"embed": embed_from_card(card)}
    data, filename, _animated = rendered
    source = card.embeds[0]
    slim: dict[str, Any] = {}
    for key in ("title", "color", "footer", "timestamp"):
        if source.get(key) is not None:
            slim[key] = source[key]
    if not slim.get("title"):
        first_line = str(source.get("description") or "").split("\n")[0][:250]
        if first_line:
            slim["title"] = first_line
    slim["image"] = {"url": f"attachment://{filename}"}
    embed = discord.Embed.from_dict(slim)
    file = discord.File(io.BytesIO(data), filename=filename)
    if edit:
        return {"embed": embed, "attachments": [file]}
    return {"embed": embed, "files": [file]}


def _style(name: str) -> discord.ButtonStyle:
    return {
        "primary": discord.ButtonStyle.primary,
        "secondary": discord.ButtonStyle.secondary,
        "success": discord.ButtonStyle.success,
        "danger": discord.ButtonStyle.danger,
        "link": discord.ButtonStyle.link,
    }.get(name, discord.ButtonStyle.secondary)


class ComponentView(discord.ui.View):
    """Generic view built from a RenderedCard.

    Buttons and select menus route their custom_id to `bot.handle_component`.
    Use timeout=None for persistent messages (dashboard, match cards).
    """

    def __init__(self, bot: Any, card: RenderedCard, *, timeout: float | None = 3600):
        super().__init__(timeout=timeout)
        self.bot = bot
        self.card = card
        for spec in card.buttons:
            if spec.url:
                self.add_item(discord.ui.Button(label=spec.label[:80], url=spec.url, style=discord.ButtonStyle.link))
            elif spec.custom_id:
                button = discord.ui.Button(
                    label=spec.label[:80], custom_id=spec.custom_id,
                    style=_style(spec.style), disabled=spec.disabled,
                )
                button.callback = self._button_cb(spec.custom_id)  # type: ignore[method-assign]
                self.add_item(button)
        for sel in card.selects:
            select = self._make_select(sel)
            if select is not None:
                self.add_item(select)

    def _make_select(self, sel: Any) -> discord.ui.Select | None:
        options = [
            discord.SelectOption(
                label=str(o.get("label", ""))[:100],
                value=str(o.get("value", ""))[:100],
                description=(str(o["description"])[:100] if o.get("description") else None),
            )
            for o in sel.options[:25]
        ]
        if not options:
            return None
        select = discord.ui.Select(
            custom_id=sel.custom_id, placeholder=sel.placeholder[:150],
            min_values=1, max_values=1, options=options,
        )

        async def select_callback(interaction: discord.Interaction) -> None:
            await self.bot.handle_component(interaction, sel.custom_id, list(select.values))

        select.callback = select_callback  # type: ignore[method-assign]
        return select

    def _button_cb(self, custom_id: str):
        async def callback(interaction: discord.Interaction) -> None:
            await self.bot.handle_component(interaction, custom_id, [])
        return callback

    def refresh(self, card: RenderedCard) -> None:
        self.clear_items()
        self.card = card
        for spec in card.buttons:
            if spec.url:
                self.add_item(discord.ui.Button(label=spec.label[:80], url=spec.url, style=discord.ButtonStyle.link))
            elif spec.custom_id:
                button = discord.ui.Button(
                    label=spec.label[:80], custom_id=spec.custom_id,
                    style=_style(spec.style), disabled=spec.disabled,
                )
                button.callback = self._button_cb(spec.custom_id)  # type: ignore[method-assign]
                self.add_item(button)
        for sel in card.selects:
            select = self._make_select(sel)
            if select is not None:
                self.add_item(select)


class AlertsView(discord.ui.View):
    """Persistent self-selectable roles panel. No roles are assigned automatically."""

    def __init__(self, bot: Any):
        super().__init__(timeout=None)
        for key, label in (
            ("all", "🔔 VCT Match Alerts"),
            ("americas", "VCT Americas Alerts"),
            ("emea", "VCT EMEA Alerts"),
            ("pacific", "VCT Pacific Alerts"),
            ("china", "VCT China Alerts"),
        ):
            b = discord.ui.Button(
                label=label, custom_id=f"vct:alerts:{key}",
                style=discord.ButtonStyle.primary if key == "all" else discord.ButtonStyle.secondary,
            )
            b.callback = self._callback  # type: ignore[method-assign]
            self.add_item(b)

    async def _callback(self, interaction: discord.Interaction) -> None:
        await interaction.client.handle_alert_toggle(interaction)  # type: ignore[attr-defined]


class LinkOnlyView(discord.ui.View):
    def __init__(self, card: RenderedCard):
        super().__init__(timeout=None)
        for spec in card.buttons:
            if spec.url:
                self.add_item(discord.ui.Button(label=spec.label[:80], url=spec.url, style=discord.ButtonStyle.link))


class MapSelect(discord.ui.Select):
    def __init__(self, view: "ScorecardView", options: list[dict[str, str]], selected: int | None):
        opts = [
            discord.SelectOption(
                label=o["label"][:100], value=o["value"],
                default=(selected is not None and o["value"] == str(selected)),
            )
            for o in options[:25]
        ]
        super().__init__(
            placeholder="Select a map", min_values=1, max_values=1, options=opts,
            custom_id=f"vct:mapselect:{view.match_id}",
        )
        self.scorecard_view = view

    async def callback(self, interaction: discord.Interaction) -> None:
        await self.scorecard_view.show(interaction, page="map", game_number=int(self.values[0]))


class ScorecardView(discord.ui.View):
    """Ephemeral, interactive scorecard. Buttons and map select work for any map/page."""

    def __init__(self, bot: Any, match: Any, *, game_number: int | None = None, page: str = "map"):
        super().__init__(timeout=900)
        self.bot = bot
        self.match = match
        self.match_id = match.id
        self.page = page
        self.game_number = game_number
        self._build(render_scorecard(match, game_number=game_number, page=page))

    def _build(self, card: RenderedCard) -> None:
        self.clear_items()
        if card.select_options:
            self.add_item(MapSelect(self, card.select_options, self.game_number))
        for spec in card.buttons:
            if spec.url:
                self.add_item(discord.ui.Button(label=spec.label[:80], url=spec.url, style=discord.ButtonStyle.link))
            elif spec.custom_id:
                button = discord.ui.Button(
                    label=spec.label[:80], custom_id=spec.custom_id,
                    style=_style(spec.style), disabled=spec.disabled,
                )
                button.callback = self._dynamic_callback  # type: ignore[method-assign]
                self.add_item(button)

    async def _dynamic_callback(self, interaction: discord.Interaction) -> None:
        custom_id = interaction.data.get("custom_id", "") if interaction.data else ""
        parts = custom_id.split(":")
        if len(parts) >= 3 and parts[1] == "mapnav":
            await self.show(interaction, page="map", game_number=int(parts[3]))
        elif len(parts) >= 2 and parts[1] == "summary":
            await self.show(interaction, page="summary", game_number=None)
        elif len(parts) >= 4 and parts[1] == "view":
            page = parts[3]
            if page in ("performance", "economy"):
                await self.show(interaction, page=page, game_number=self.game_number or 1)
            else:
                await self.show(interaction, page="map", game_number=None)
        elif len(parts) >= 2 and parts[1] == "score":
            await self.show(interaction, page="map", game_number=None)

    async def show(self, interaction: discord.Interaction, *, page: str, game_number: int | None) -> None:
        self.page = page
        self.game_number = game_number
        fresh = self.bot.db.load_match(self.match.id)
        if not fresh:
            await interaction.response.send_message("Match record not found.", ephemeral=True)
            return
        self.match = fresh
        card = render_scorecard(fresh, game_number=game_number, page=page)
        self._build(card)
        await interaction.response.edit_message(**card_kwargs(card, edit=True), view=self)


# ---------------------------------------------------------------------------
# modals
# ---------------------------------------------------------------------------
class SearchModal(discord.ui.Modal, title="Search ArrowWee's VCT"):
    query = discord.ui.TextInput(
        label="Team, player, event or match ID",
        placeholder="For example LOUD, Jamppi, Kickoff, 3006389",
        required=True, max_length=80,
    )

    def __init__(self, bot: Any):
        super().__init__()
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        results = await self.bot.platform.search(str(self.query.value).strip())
        card = panels.render_search_panel(results)
        await interaction.followup.send(**card_kwargs(card), view=ComponentView(self.bot, card), ephemeral=True)


class TextPromptModal(discord.ui.Modal):
    def __init__(self, title: str, label: str, placeholder: str, handler: Callable[[discord.Interaction, str], Awaitable[None]]):
        super().__init__(title=title[:45])
        self.handler = handler
        self.input = discord.ui.TextInput(label=label[:45], placeholder=placeholder[:100], required=True, max_length=80)
        self.add_item(self.input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.handler(interaction, str(self.input.value).strip())


# ---------------------------------------------------------------------------
# team / player / event views
# ---------------------------------------------------------------------------
def favorite_key(profile: dict[str, Any]) -> str:
    return str(profile.get("id") or (profile.get("name") or "").lower())[:100]


class TeamView(discord.ui.View):
    def __init__(self, bot: Any, profile: dict[str, Any], *, page: str = "overview", roster: dict[str, Any] | None = None):
        super().__init__(timeout=3600)
        self.bot = bot
        self.profile = profile
        self.page = page if page in panels.TEAM_PAGES else "overview"
        self.roster = roster
        self.user_id: str | None = None
        self._build()

    def _is_fav(self, user_id: str | None) -> bool:
        if not user_id:
            return False
        return self.bot.db.is_favorite(user_id, "team", favorite_key(self.profile))

    def _build(self) -> None:
        card = panels.render_team_panel(self.profile, self.page, roster=self.roster, is_favorite=self._is_fav(self.user_id))
        self.clear_items()
        for spec in card.buttons:
            button = discord.ui.Button(
                label=spec.label[:80], custom_id=spec.custom_id,
                style=_style(spec.style), disabled=spec.disabled,
            )
            custom_id = spec.custom_id or ""
            if custom_id.startswith("vct:teamnav:"):
                action = custom_id.split(":")[-1]
                if action == "follow":
                    button.callback = self._follow_cb  # type: ignore[method-assign]
                elif action == "compare":
                    button.callback = self._compare_cb  # type: ignore[method-assign]
                else:
                    button.callback = self._nav_cb(action)  # type: ignore[method-assign]
            self.add_item(button)
        self.card = card

    def _nav_cb(self, page: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.user_id = str(interaction.user.id)
            if page == "roster" and self.roster is None:
                await interaction.response.defer()
                self.roster = await self.bot.platform.get_roster(self.profile.get("id"))
                self.page = "roster"
                self._build()
                await interaction.edit_original_response(**card_kwargs(self.card, edit=True), view=self)
                return
            self.page = page
            self._build()
            await interaction.response.edit_message(**card_kwargs(self.card, edit=True), view=self)
        return callback

    async def _follow_cb(self, interaction: discord.Interaction) -> None:
        self.user_id = str(interaction.user.id)
        following = self.bot.db.toggle_favorite(
            self.user_id, "team", favorite_key(self.profile), str(self.profile.get("name") or "")
        )
        self._build()
        await interaction.response.edit_message(**card_kwargs(self.card, edit=True), view=self)
        await interaction.followup.send(
            f"{'✅ Following' if following else '➖ Unfollowed'} **{self.profile.get('name')}**. Your favorites are in `/vct favorites`.",
            ephemeral=True,
        )

    async def _compare_cb(self, interaction: discord.Interaction) -> None:
        async def handler(submit_interaction: discord.Interaction, opponent: str) -> None:
            await submit_interaction.response.defer(ephemeral=True)
            from . import analytics
            compare_data = analytics.compare_teams(self.bot.db, self.profile.get("name") or "", opponent)
            card = panels.render_compare_teams_panel(compare_data)
            await submit_interaction.followup.send(**card_kwargs(card), view=ComponentView(self.bot, card), ephemeral=True)

        await interaction.response.send_modal(
            TextPromptModal("Compare teams", "Opponent team name", "For example Team Vitality", handler)
        )


class PlayerView(discord.ui.View):
    def __init__(self, bot: Any, profile: dict[str, Any], *, page: str = "overview"):
        super().__init__(timeout=3600)
        self.bot = bot
        self.profile = profile
        self.page = page if page in panels.PLAYER_PAGES else "overview"
        self.user_id: str | None = None
        self._build()

    def _is_fav(self, user_id: str | None) -> bool:
        if not user_id:
            return False
        return self.bot.db.is_favorite(user_id, "player", favorite_key(self.profile))

    def _build(self) -> None:
        card = panels.render_player_panel(self.profile, self.page, is_favorite=self._is_fav(self.user_id))
        self.clear_items()
        for spec in card.buttons:
            button = discord.ui.Button(
                label=spec.label[:80], custom_id=spec.custom_id,
                style=_style(spec.style), disabled=spec.disabled,
            )
            custom_id = spec.custom_id or ""
            if custom_id.startswith("vct:playernav:"):
                action = custom_id.split(":")[-1]
                if action == "follow":
                    button.callback = self._follow_cb  # type: ignore[method-assign]
                elif action == "compare":
                    button.callback = self._compare_cb  # type: ignore[method-assign]
                else:
                    button.callback = self._nav_cb(action)  # type: ignore[method-assign]
            self.add_item(button)
        self.card = card

    def _nav_cb(self, page: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.user_id = str(interaction.user.id)
            self.page = page
            self._build()
            await interaction.response.edit_message(**card_kwargs(self.card, edit=True), view=self)
        return callback

    async def _follow_cb(self, interaction: discord.Interaction) -> None:
        self.user_id = str(interaction.user.id)
        following = self.bot.db.toggle_favorite(
            self.user_id, "player", favorite_key(self.profile), str(self.profile.get("name") or "")
        )
        self._build()
        await interaction.response.edit_message(**card_kwargs(self.card, edit=True), view=self)
        await interaction.followup.send(
            f"{'✅ Following' if following else '➖ Unfollowed'} **{self.profile.get('name')}**. Your favorites are in `/vct favorites`.",
            ephemeral=True,
        )

    async def _compare_cb(self, interaction: discord.Interaction) -> None:
        async def handler(submit_interaction: discord.Interaction, opponent: str) -> None:
            await submit_interaction.response.defer(ephemeral=True)
            from . import analytics
            compare_data = analytics.compare_players(self.bot.db, self.profile.get("name") or "", opponent)
            card = panels.render_compare_players_panel(compare_data)
            await submit_interaction.followup.send(**card_kwargs(card), view=ComponentView(self.bot, card), ephemeral=True)

        await interaction.response.send_modal(
            TextPromptModal("Compare players", "Opponent player nickname", "For example Jamppi", handler)
        )


class EventView(discord.ui.View):
    def __init__(self, bot: Any, data: dict[str, Any], *, page: str = "overview"):
        super().__init__(timeout=3600)
        self.bot = bot
        self.data = data
        self.page = page if page in panels.EVENT_PAGES else "overview"
        self._build()

    def _build(self) -> None:
        card = panels.render_event_panel(self.data, self.page, streams=self.bot.service.streams)
        self.clear_items()
        for spec in card.buttons:
            if spec.url:
                self.add_item(discord.ui.Button(label=spec.label[:80], url=spec.url, style=discord.ButtonStyle.link))
            elif spec.custom_id:
                button = discord.ui.Button(label=spec.label[:80], custom_id=spec.custom_id, style=_style(spec.style))
                if spec.custom_id.startswith("vct:eventnav:"):
                    button.callback = self._nav_cb(spec.custom_id.split(":")[-1])  # type: ignore[method-assign]
                else:
                    button.callback = self._generic_cb(spec.custom_id)  # type: ignore[method-assign]
                self.add_item(button)
        self.card = card

    def _generic_cb(self, custom_id: str):
        async def callback(interaction: discord.Interaction) -> None:
            await self.bot.handle_component(interaction, custom_id, [])
        return callback

    def _nav_cb(self, page: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.page = page
            self._build()
            await interaction.response.edit_message(**card_kwargs(self.card, edit=True), view=self)
        return callback


# ---------------------------------------------------------------------------
# stats explorer view
# ---------------------------------------------------------------------------
class StatsView(discord.ui.View):
    def __init__(self, bot: Any):
        super().__init__(timeout=3600)
        self.bot = bot
        self.filters: dict[str, Any] = {"metric": "kd", "region": "All", "map": "All", "agent": "All", "days": None}
        self.options = bot.platform.filter_options()
        self.card: RenderedCard | None = None
        self._build()

    def _result(self) -> dict[str, Any]:
        return self.bot.platform.stats(
            metric=self.filters["metric"],
            region=self.filters["region"],
            map_name=self.filters["map"],
            agent=self.filters["agent"],
            days=self.filters["days"],
            min_maps=self.bot.settings.stats_min_maps,
            limit=15,
        )

    def _build(self) -> None:
        self.clear_items()
        metric_opts = [
            discord.SelectOption(label=info["label"][:100], value=key, default=(key == self.filters["metric"]))
            for key, info in METRICS.items()
        ]
        self.add_item(self._select("vct:stats:metric", "Statistic", metric_opts, "metric"))

        region_values = ["All"] + [r for r in REGIONS if r not in ("World",)]
        region_opts = [
            discord.SelectOption(label=r[:100], value=r, default=(r == self.filters["region"]))
            for r in region_values
        ]
        self.add_item(self._select("vct:stats:region", "Region", region_opts, "region"))

        map_values = ["All"] + list(self.options.get("maps") or [])
        map_opts = [
            discord.SelectOption(label=m[:100], value=m[:100], default=(m == self.filters["map"]))
            for m in map_values[:25]
        ]
        self.add_item(self._select("vct:stats:map", "Map", map_opts, "map"))

        agent_values = ["All"] + list(self.options.get("agents") or [])
        agent_opts = [
            discord.SelectOption(label=a[:100], value=a[:100], default=(a == self.filters["agent"]))
            for a in agent_values[:25]
        ]
        self.add_item(self._select("vct:stats:agent", "Agent", agent_opts, "agent"))

        period_map = [("All stored", "all"), ("Last 30 days", "30"), ("Last 90 days", "90")]
        current_days = str(self.filters["days"]) if self.filters["days"] else "all"
        period_opts = [
            discord.SelectOption(label=label, value=value, default=(value == current_days))
            for label, value in period_map
        ]
        self.add_item(self._select("vct:stats:period", "Time period", period_opts, "days"))
        self.card = panels.render_stats_panel(self._result())

    def _select(self, custom_id: str, placeholder: str, options: list[discord.SelectOption], key: str) -> discord.ui.Select:
        select = discord.ui.Select(custom_id=custom_id, placeholder=placeholder, min_values=1, max_values=1, options=options[:25])

        async def callback(interaction: discord.Interaction) -> None:
            values = getattr(select, "values", None) or []
            value = str(values[0]) if values else None
            if value is not None:
                if key == "days":
                    self.filters["days"] = None if value == "all" else int(value)
                else:
                    self.filters[key] = value
            self._build()
            await interaction.response.edit_message(**card_kwargs(self.card, edit=True), view=self)

        select.callback = callback  # type: ignore[method-assign]
        return select
