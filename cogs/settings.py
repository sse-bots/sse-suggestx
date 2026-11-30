from __future__ import annotations
import discord
from discord import app_commands
from discord.ext import commands
from helpers.permissions import require_staff
from helpers.embeds import set_status
from services.suggestion_engine import ALLOWED_STATUSES

class StaffGroup(app_commands.Group):
    def __init__(self): super().__init__(name="staff", description="Configure SuggestX staff roles.")

    @app_commands.command(name="add", description="Add a staff role.")
    async def add(self, interaction: discord.Interaction, role: discord.Role):
        if not interaction.guild or not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message("Manage Server permission is required.", ephemeral=True); return
        await interaction.client.db_call(interaction.client.config_store.add_staff_role, interaction.guild.id, role.id)
        await interaction.response.send_message(f"Added {role.mention} as a SuggestX staff role.", ephemeral=True)

    @app_commands.command(name="remove", description="Remove a staff role.")
    async def remove(self, interaction: discord.Interaction, role: discord.Role):
        if not interaction.guild or not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message("Manage Server permission is required.", ephemeral=True); return
        await interaction.client.db_call(interaction.client.config_store.remove_staff_role, interaction.guild.id, role.id)
        await interaction.response.send_message(f"Removed {role.mention} from SuggestX staff roles.", ephemeral=True)

    @app_commands.command(name="list", description="List configured staff roles.")
    async def list_roles(self, interaction: discord.Interaction):
        config = await interaction.client.db_call(interaction.client.config_store.get, interaction.guild.id) or {}
        roles = [interaction.guild.get_role(int(x)) for x in config.get("staff_role_ids", [])]
        mentions = [r.mention for r in roles if r]
        await interaction.response.send_message("Staff roles: " + (", ".join(mentions) if mentions else "None configured."), ephemeral=True)

class SuggestXGroup(app_commands.Group):
    def __init__(self): super().__init__(name="suggestx", description="Configure and manage SuggestX.")

    @app_commands.command(name="setup", description="Initialize SuggestX settings for this server.")
    async def setup_cmd(self, interaction: discord.Interaction):
        if not interaction.guild or not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message("Manage Server permission is required.", ephemeral=True); return
        await interaction.client.db_call(interaction.client.config_store.ensure, interaction.guild.id)
        await interaction.response.send_message("SuggestX is initialized. Create a panel with `/suggestx panel create` and add staff roles with `/suggestx staff add`.", ephemeral=True)

    @app_commands.command(name="enable", description="Enable SuggestX in this server.")
    async def enable(self, interaction: discord.Interaction):
        if not interaction.guild or not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message("Manage Server permission is required.", ephemeral=True); return
        await interaction.client.db_call(interaction.client.config_store.set_enabled, interaction.guild.id, True)
        await interaction.response.send_message("SuggestX enabled.", ephemeral=True)

    @app_commands.command(name="disable", description="Disable SuggestX in this server.")
    async def disable(self, interaction: discord.Interaction):
        if not interaction.guild or not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message("Manage Server permission is required.", ephemeral=True); return
        await interaction.client.db_call(interaction.client.config_store.set_enabled, interaction.guild.id, False)
        await interaction.response.send_message("SuggestX disabled. Existing suggestion posts remain in Discord.", ephemeral=True)

    @app_commands.command(name="audit", description="Set or clear the private anonymous-submission audit channel.")
    async def audit(self, interaction: discord.Interaction, channel: discord.TextChannel | None = None):
        if not interaction.guild or not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message("Manage Server permission is required.", ephemeral=True); return
        await interaction.client.db_call(interaction.client.config_store.set_audit_channel,
                                         interaction.guild.id, channel.id if channel else None)
        await interaction.response.send_message(
            f"Anonymous attribution audit channel set to {channel.mention}." if channel else
            "Anonymous attribution audit channel cleared. Anonymous submissions will not be identifiable to staff.",
            ephemeral=True,
        )

    async def _fetch_suggestion(self, guild: discord.Guild, channel: discord.TextChannel, message_id: str):
        message = await channel.fetch_message(int(message_id))
        if not message.embeds:
            raise ValueError("That message does not contain a SuggestX embed.")
        return message

    @app_commands.command(name="review", description="Change a suggestion's status.")
    @app_commands.describe(channel="Channel containing the suggestion", message_id="Suggestion message ID", status="New status")
    @app_commands.choices(status=[app_commands.Choice(name=x, value=x) for x in ALLOWED_STATUSES])
    async def review(self, interaction: discord.Interaction, channel: discord.TextChannel,
                     message_id: str, status: app_commands.Choice[str]):
        if not interaction.guild: return
        cfg = await self.bot.db_call(self.bot.config_store.get, interaction.guild.id)
        if not await require_staff(interaction, cfg): return
        try:
            msg = await self._fetch_suggestion(interaction.guild, channel, message_id)
            await msg.edit(embed=set_status(msg.embeds[0], status.value))
            await interaction.response.send_message(f"Suggestion status changed to **{status.value}**.", ephemeral=True)
        except (ValueError, discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
            await interaction.response.send_message(f"Could not update suggestion: {exc}", ephemeral=True)

    @app_commands.command(name="respond", description="Post a staff response under a suggestion.")
    async def respond(self, interaction: discord.Interaction, channel: discord.TextChannel,
                      message_id: str, response: str):
        if not interaction.guild: return
        cfg = await self.bot.db_call(self.bot.config_store.get, interaction.guild.id)
        if not await require_staff(interaction, cfg): return
        try:
            msg = await self._fetch_suggestion(interaction.guild, channel, message_id)
            await msg.reply(f"**Staff response:** {response[:1800]}", allowed_mentions=discord.AllowedMentions.none())
            await interaction.response.send_message("Staff response posted.", ephemeral=True)
        except (ValueError, discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
            await interaction.response.send_message(f"Could not post response: {exc}", ephemeral=True)

    @app_commands.command(name="remove", description="Delete a suggestion message.")
    async def remove(self, interaction: discord.Interaction, channel: discord.TextChannel, message_id: str):
        if not interaction.guild: return
        cfg = await self.bot.db_call(self.bot.config_store.get, interaction.guild.id)
        if not await require_staff(interaction, cfg): return
        try:
            msg = await self._fetch_suggestion(interaction.guild, channel, message_id)
            await msg.delete()
            await interaction.response.send_message("Suggestion deleted from Discord.", ephemeral=True)
        except (ValueError, discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
            await interaction.response.send_message(f"Could not remove suggestion: {exc}", ephemeral=True)

    @app_commands.command(name="status", description="Show a suggestion's current status.")
    async def status(self, interaction: discord.Interaction, channel: discord.TextChannel, message_id: str):
        try:
            msg = await self._fetch_suggestion(interaction.guild, channel, message_id)
            value = next((f.value for f in msg.embeds[0].fields if f.name.casefold() == "status"), "Unknown")
            await interaction.response.send_message(f"Suggestion status: {value}", ephemeral=True)
        except (ValueError, discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
            await interaction.response.send_message(f"Could not read suggestion: {exc}", ephemeral=True)

    @app_commands.command(name="config", description="Show SuggestX configuration.")
    async def config(self, interaction: discord.Interaction):
        cfg = await interaction.client.db_call(interaction.client.config_store.get, interaction.guild.id) or {}
        panels = await interaction.client.db_call(interaction.client.panel_store.list, interaction.guild.id)
        enabled = cfg.get("enabled", True)
        audit = cfg.get("audit_channel_id")
        roles = [interaction.guild.get_role(int(x)) for x in cfg.get("staff_role_ids", [])]
        embed = discord.Embed(title="SuggestX Configuration", color=discord.Color.blurple())
        embed.add_field(name="Status", value="Enabled" if enabled else "Disabled")
        embed.add_field(name="Panels", value=str(len(panels)))
        embed.add_field(name="Staff roles", value=", ".join(r.mention for r in roles if r) or "None")
        embed.add_field(name="Anonymous audit", value=f"<#{audit}>" if audit else "Not configured", inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

class Settings(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.group = SuggestXGroup()
        self.group.bot = bot
        self.group.add_command(StaffGroup())
        self.bot.tree.add_command(self.group)

    async def cog_unload(self):
        self.bot.tree.remove_command(self.group.name, type=self.group.type)

async def setup(bot):
    await bot.add_cog(Settings(bot))
