from __future__ import annotations
import discord

def is_suggestx_staff(member: discord.Member, config: dict | None) -> bool:
    if member.guild_permissions.administrator or member.guild_permissions.manage_guild:
        return True
    allowed = {str(x) for x in (config or {}).get("staff_role_ids", [])}
    return any(str(role.id) in allowed for role in member.roles)

async def require_staff(interaction: discord.Interaction, config: dict | None) -> bool:
    if not isinstance(interaction.user, discord.Member) or not is_suggestx_staff(interaction.user, config):
        message = "You need a configured SuggestX staff role, Manage Server, or Administrator permission."
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
        return False
    return True
