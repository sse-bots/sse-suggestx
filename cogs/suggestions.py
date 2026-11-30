from __future__ import annotations
import logging
import discord
from discord import app_commands
from discord.ext import commands
from services.suggestion_engine import publish_suggestion, valid_image_url

log = logging.getLogger("sse-suggestx.suggestions")

class SuggestionModal(discord.ui.Modal):
    def __init__(self, cog: "Suggestions", panel: dict, submitter: discord.abc.User):
        super().__init__(title=f"Submit to {panel['name']}"[:45], timeout=300)
        self.cog, self.panel, self.submitter = cog, panel, submitter
        self.title_input = discord.ui.TextInput(label="Suggestion title", max_length=100, required=True)
        self.description_input = discord.ui.TextInput(
            label="Describe your suggestion", style=discord.TextStyle.paragraph,
            max_length=4000, required=True,
        )
        self.image_input = discord.ui.TextInput(label="Image URL (optional)", max_length=500, required=False)
        self.visibility_input = discord.ui.TextInput(
            label="Visibility: public or anonymous", placeholder="public",
            max_length=9, required=True, default="public",
        )
        for item in (self.title_input, self.description_input, self.image_input, self.visibility_input):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        title = str(self.title_input.value).strip()
        description = str(self.description_input.value).strip()
        image_url = str(self.image_input.value).strip()
        visibility = str(self.visibility_input.value).strip().casefold()
        if visibility not in {"public", "anonymous"}:
            await interaction.response.send_message("Visibility must be `public` or `anonymous`.", ephemeral=True)
            return
        if visibility == "public" and not self.panel.get("allow_public", True):
            await interaction.response.send_message("Public submissions are disabled for this panel.", ephemeral=True)
            return
        if visibility == "anonymous" and not self.panel.get("allow_anonymous", True):
            await interaction.response.send_message("Anonymous submissions are disabled for this panel.", ephemeral=True)
            return
        cooldown = max(0, int(self.panel.get("cooldown_seconds", 0)))
        if cooldown:
            import time
            key = (interaction.guild_id, self.panel["panel_id"], interaction.user.id)
            now = time.monotonic()
            previous = self.cog._cooldowns.get(key, 0.0)
            remaining = cooldown - (now - previous)
            if remaining > 0:
                await interaction.response.send_message(
                    f"Please wait {int(remaining) + 1} seconds before submitting to this panel again.",
                    ephemeral=True,
                )
                return
        if not valid_image_url(image_url):
            await interaction.response.send_message("Please provide a valid HTTP or HTTPS image URL.", ephemeral=True)
            return
        if not title or not description:
            await interaction.response.send_message("Title and description cannot be empty.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            message = await publish_suggestion(
                self.cog.bot, interaction.guild, self.panel, interaction.user,
                title, description, image_url or None, visibility == "anonymous",
            )
            if cooldown:
                import time
                key = (interaction.guild_id, self.panel["panel_id"], interaction.user.id)
                self.cog._cooldowns[key] = time.monotonic()
            await interaction.followup.send(
                f"Your suggestion was submitted to **{self.panel['name']}**: {message.jump_url}",
                ephemeral=True,
            )
        except (discord.Forbidden, discord.NotFound, discord.HTTPException, ValueError) as exc:
            log.warning("Suggestion submission failed: %s", exc)
            await interaction.followup.send(f"Could not submit your suggestion: {exc}", ephemeral=True)
        except Exception:
            log.exception("Unexpected suggestion submission failure")
            await interaction.followup.send("Something went wrong. The error has been logged.", ephemeral=True)

class SuggestionPanelView(discord.ui.View):
    def __init__(self, cog: "Suggestions", panel_id: str):
        super().__init__(timeout=None)
        self.cog, self.panel_id = cog, panel_id
        button = discord.ui.Button(
            label="Submit Suggestion", style=discord.ButtonStyle.primary,
            emoji="💡", custom_id=f"suggestx:submit:{panel_id}",
        )
        button.callback = self.submit
        self.add_item(button)

    async def submit(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("Use this panel inside a server.", ephemeral=True)
            return
        config = self.cog.bot.config_store.get(interaction.guild.id) or {}
        if not config.get("enabled", True):
            await interaction.response.send_message("SuggestX is currently disabled in this server.", ephemeral=True)
            return
        panel = self.cog.bot.panel_store.get(interaction.guild.id, self.panel_id)
        if not panel or not panel.get("enabled", True):
            await interaction.response.send_message("This suggestion panel is no longer available.", ephemeral=True)
            return
        await interaction.response.send_modal(SuggestionModal(self.cog, panel, interaction.user))

class Suggestions(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._registered_panel_views: set[str] = set()
        self._cooldowns: dict[tuple[int, str, int], float] = {}

    async def cog_load(self):
        await self.restore_views()

    async def restore_views(self):
        # Iterate saved panel configurations; suggestions themselves are never persisted.
        docs = await self.bot.db_call(lambda: list(self.bot.panel_store.collection.find({"enabled": True})))
        for doc in docs:
            pid = doc.get("panel_id")
            if pid and pid not in self._registered_panel_views:
                self.bot.add_view(SuggestionPanelView(self, pid))
                self._registered_panel_views.add(pid)

    @app_commands.command(name="suggest", description="Open a SuggestX submission form.")
    @app_commands.describe(panel="Panel name (optional; uses the default panel if omitted)")
    async def suggest(self, interaction: discord.Interaction, panel: str | None = None):
        if not interaction.guild:
            await interaction.response.send_message("Use this command inside a server.", ephemeral=True)
            return
        config = await self.bot.db_call(self.bot.config_store.get, interaction.guild.id) or {}
        if not config.get("enabled", True):
            await interaction.response.send_message("SuggestX is disabled in this server.", ephemeral=True)
            return
        panels = await self.bot.db_call(self.bot.panel_store.list, interaction.guild.id)
        panels = [p for p in panels if p.get("enabled", True)]
        if panel:
            match = next((p for p in panels if p["name"].casefold() == panel.casefold()), None)
        else:
            match = panels[0] if len(panels) == 1 else None
        if not match:
            if not panels:
                message = "No enabled panels are configured. Ask a server manager to create one."
            else:
                message = "Choose a panel by name in `/suggest`, or use a panel's **Submit Suggestion** button."
            await interaction.response.send_message(message, ephemeral=True)
            return
        await interaction.response.send_modal(SuggestionModal(self, match, interaction.user))

async def setup(bot):
    await bot.add_cog(Suggestions(bot))
