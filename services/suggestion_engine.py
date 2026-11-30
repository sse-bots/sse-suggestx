from __future__ import annotations
import re
import uuid
from datetime import datetime, timezone
from urllib.parse import urlparse
import discord
from helpers.embeds import suggestion_embed

ALLOWED_STATUSES = ("Pending", "Under Review", "Approved", "Rejected", "Implemented", "Duplicate")

def valid_image_url(value: str) -> bool:
    if not value:
        return True
    try:
        parsed = urlparse(value.strip())
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    except ValueError:
        return False

def make_panel_id() -> str:
    return uuid.uuid4().hex[:8]

async def publish_suggestion(bot, guild: discord.Guild, panel: dict, user: discord.abc.User,
                             title: str, description: str, image_url: str | None,
                             anonymous: bool) -> discord.Message:
    channel_id = int(panel["destination_channel_id"])
    channel = guild.get_channel(channel_id)
    if channel is None:
        channel = await bot.fetch_channel(channel_id)
    if not isinstance(channel, (discord.TextChannel, discord.Thread)):
        raise ValueError("The configured destination must be a text channel or thread.")
    config = bot.config_store.get(guild.id) or {}
    # Anonymous attribution is intentionally not stored in MongoDB. If audit is
    # enabled, the private audit message is the attribution record.
    embed = suggestion_embed(
        title, description, None if anonymous else f"{user} ({user.id})", image_url
    )
    embed.add_field(name="Suggestion reference", value="Use this message's link when contacting staff.", inline=False)
    message = await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
    try:
        await message.add_reaction("👍")
        await message.add_reaction("👎")
    except discord.HTTPException:
        # The suggestion is already posted; staff can still manage it.
        pass

    audit_id = config.get("audit_channel_id")
    if anonymous and audit_id:
        audit_channel = guild.get_channel(int(audit_id))
        if audit_channel is None:
            try:
                audit_channel = await bot.fetch_channel(int(audit_id))
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                audit_channel = None
        if isinstance(audit_channel, (discord.TextChannel, discord.Thread)):
            try:
                await audit_channel.send(
                    f"🔒 Anonymous SuggestX attribution • Suggestion: {message.jump_url}\n"
                    f"Submitter: {user.mention} (`{user.id}`) • Panel: `{panel['name']}`",
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except discord.HTTPException:
                pass
    return message
