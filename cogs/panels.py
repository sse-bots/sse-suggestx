from __future__ import annotations
import discord
from discord import app_commands
from discord.ext import commands
from datetime import datetime, timezone
from cogs.suggestions import SuggestionPanelView
from services.suggestion_engine import make_panel_id

class PanelGroup(app_commands.Group):
    def __init__(self):
        super().__init__(name="panel", description="Create and manage suggestion panels.")

    @app_commands.command(name="create", description="Create a suggestion panel.")
    @app_commands.describe(name="Panel name", destination="Where suggestions will be posted",
                           panel_channel="Where the Submit Suggestion panel will be posted",
                           description="Instructions shown on the panel",
                           allow_public="Allow public submissions", allow_anonymous="Allow anonymous submissions",
                           cooldown_seconds="Per-member cooldown in seconds (0 disables it)")
    async def create(self, interaction: discord.Interaction, name: str,
                     destination: discord.TextChannel, panel_channel: discord.TextChannel | None = None,
                     description: str = "Share a clear, constructive suggestion with the community.",
                     allow_public: bool = True, allow_anonymous: bool = True,
                     cooldown_seconds: app_commands.Range[int, 0, 604800] = 0):
        if not interaction.guild or not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message("Manage Server permission is required.", ephemeral=True); return
        name = name.strip()
        if not name or len(name) > 60:
            await interaction.response.send_message("Panel name must be 1–60 characters.", ephemeral=True); return
        panels = await interaction.client.db_call(interaction.client.panel_store.list, interaction.guild.id)
        if any(p["name"].casefold() == name.casefold() for p in panels):
            await interaction.response.send_message("A panel with that name already exists.", ephemeral=True); return
        await interaction.response.defer(ephemeral=True, thinking=True)
        pid = make_panel_id()
        target = panel_channel or interaction.channel
        if not isinstance(target, (discord.TextChannel, discord.Thread)):
            await interaction.followup.send("Choose a text channel for the panel.", ephemeral=True); return
        if not allow_public and not allow_anonymous:
            await interaction.followup.send("At least one submission visibility must be enabled.", ephemeral=True); return
        panel = {
            "name": name, "description": description[:1000],
            "destination_channel_id": str(destination.id),
            "panel_channel_id": str(target.id), "panel_message_id": None,
            "enabled": True, "allow_public": allow_public, "allow_anonymous": allow_anonymous,
            "cooldown_seconds": int(cooldown_seconds), "created_at": datetime.now(timezone.utc),
        }
        try:
            msg = await target.send(
                embed=discord.Embed(title=f"💡 {name}", description=description[:4000],
                                    color=discord.Color.blurple()).set_footer(text="SSE SuggestX • Submit your idea"),
                view=SuggestionPanelView(interaction.client.get_cog("Suggestions"), pid),
                allowed_mentions=discord.AllowedMentions.none(),
            )
            panel["panel_message_id"] = str(msg.id)
            await interaction.client.db_call(interaction.client.panel_store.create, interaction.guild.id, pid, panel)
            cog = interaction.client.get_cog("Suggestions")
            if cog:
                cog._registered_panel_views.add(pid)
            await interaction.followup.send(f"Created **{name}**. Panel: {msg.jump_url}\nSuggestions will go to {destination.mention}.", ephemeral=True)
        except Exception:
            await interaction.followup.send("Panel creation failed. Check the bot's channel permissions and logs.", ephemeral=True)
            raise

    @app_commands.command(name="list", description="List this server's suggestion panels.")
    async def list_panels(self, interaction: discord.Interaction):
        if not interaction.guild: return
        docs = await interaction.client.db_call(interaction.client.panel_store.list, interaction.guild.id)
        if not docs:
            await interaction.response.send_message("No SuggestX panels are configured.", ephemeral=True); return
        lines = [f"• **{p['name']}** — {'Enabled' if p.get('enabled', True) else 'Disabled'} — ID `{p['panel_id']}`" for p in docs]
        await interaction.response.send_message("\n".join(lines)[:1900], ephemeral=True)

    @app_commands.command(name="edit", description="Edit a panel's name or description.")
    async def edit(self, interaction: discord.Interaction, panel_id: str, name: str | None = None,
                   description: str | None = None, allow_public: bool | None = None,
                   allow_anonymous: bool | None = None,
                   cooldown_seconds: app_commands.Range[int, 0, 604800] | None = None):
        if not interaction.guild or not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message("Manage Server permission is required.", ephemeral=True); return
        panel = await interaction.client.db_call(interaction.client.panel_store.get, interaction.guild.id, panel_id)
        if not panel:
            await interaction.response.send_message("Panel not found.", ephemeral=True); return
        updates = {}
        if name and name.strip(): updates["name"] = name.strip()[:60]
        if description is not None: updates["description"] = description[:1000]
        if allow_public is not None: updates["allow_public"] = allow_public
        if allow_anonymous is not None: updates["allow_anonymous"] = allow_anonymous
        if cooldown_seconds is not None: updates["cooldown_seconds"] = int(cooldown_seconds)
        if updates.get("allow_public") is False and updates.get("allow_anonymous") is False:
            await interaction.response.send_message("At least one submission visibility must remain enabled.", ephemeral=True); return
        if not updates:
            await interaction.response.send_message("Provide a new name or description.", ephemeral=True); return
        await interaction.client.db_call(interaction.client.panel_store.update, interaction.guild.id, panel_id, updates)
        await interaction.response.send_message("Panel configuration updated. Recreate the panel message if you also want its public heading changed.", ephemeral=True)

    @app_commands.command(name="delete", description="Delete a panel configuration.")
    async def delete(self, interaction: discord.Interaction, panel_id: str):
        if not interaction.guild or not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message("Manage Server permission is required.", ephemeral=True); return
        panel = await interaction.client.db_call(interaction.client.panel_store.get, interaction.guild.id, panel_id)
        if not panel:
            await interaction.response.send_message("Panel not found.", ephemeral=True); return
        await interaction.client.db_call(interaction.client.panel_store.delete, interaction.guild.id, panel_id)
        await interaction.response.send_message("Panel configuration deleted. Its old Discord message may remain, but its button will no longer accept submissions.", ephemeral=True)

    @app_commands.command(name="duplicate", description="Duplicate a panel's settings into a new panel.")
    async def duplicate(self, interaction: discord.Interaction, panel_id: str, name: str,
                        destination: discord.TextChannel):
        if not interaction.guild or not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message("Manage Server permission is required.", ephemeral=True); return
        source = await interaction.client.db_call(interaction.client.panel_store.get, interaction.guild.id, panel_id)
        if not source:
            await interaction.response.send_message("Panel not found.", ephemeral=True); return
        await interaction.response.defer(ephemeral=True)
        pid = make_panel_id()
        target = interaction.channel
        new = {k:v for k,v in source.items() if k not in {"_id","panel_id","panel_message_id","created_at"}}
        new.update({"name":name[:60],"destination_channel_id":str(destination.id),
                    "panel_channel_id":str(target.id),"panel_message_id":None,
                    "created_at":datetime.now(timezone.utc),"enabled":True})
        cog = interaction.client.get_cog("Suggestions")
        msg = await target.send(embed=discord.Embed(title=f"💡 {name[:60]}", description=new.get("description",""), color=discord.Color.blurple()),
                                view=SuggestionPanelView(cog,pid))
        new["panel_message_id"] = str(msg.id)
        await interaction.client.db_call(interaction.client.panel_store.create, interaction.guild.id, pid, new)
        cog._registered_panel_views.add(pid)
        await interaction.followup.send(f"Duplicated panel: {msg.jump_url}", ephemeral=True)

    @app_commands.command(name="enable", description="Enable a suggestion panel.")
    async def enable(self, interaction: discord.Interaction, panel_id: str):
        await self._toggle(interaction, panel_id, True)

    @app_commands.command(name="disable", description="Disable a suggestion panel.")
    async def disable(self, interaction: discord.Interaction, panel_id: str):
        await self._toggle(interaction, panel_id, False)

    async def _toggle(self, interaction, panel_id, enabled):
        if not interaction.guild or not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message("Manage Server permission is required.", ephemeral=True); return
        ok = await interaction.client.db_call(interaction.client.panel_store.update, interaction.guild.id, panel_id, {"enabled":enabled})
        message = ("Panel enabled." if enabled else "Panel disabled.") if ok else "Panel not found."
        await interaction.response.send_message(message, ephemeral=True)

class Panels(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.group = PanelGroup()
        bot.tree.add_command(self.group)

    async def cog_unload(self):
        self.bot.tree.remove_command(self.group.name, type=self.group.type)

async def setup(bot):
    await bot.add_cog(Panels(bot))
