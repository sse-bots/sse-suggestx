from __future__ import annotations
import discord

STATUS_COLORS = {
    "Pending": discord.Color.gold(),
    "Under Review": discord.Color.blurple(),
    "Approved": discord.Color.green(),
    "Rejected": discord.Color.red(),
    "Implemented": discord.Color.teal(),
    "Duplicate": discord.Color.dark_grey(),
}

def suggestion_embed(title: str, description: str, author: str | None,
                     image_url: str | None, status: str = "Pending") -> discord.Embed:
    embed = discord.Embed(
        title=title[:256], description=description[:4000],
        color=STATUS_COLORS.get(status, discord.Color.blurple()),
    )
    embed.add_field(name="Status", value=f"**{status}**", inline=True)
    if author:
        embed.add_field(name="Submitted by", value=author[:256], inline=True)
    embed.set_footer(text="SSE SuggestX • Vote with 👍 or 👎")
    if image_url:
        embed.set_image(url=image_url)
    return embed

def set_status(embed: discord.Embed, status: str) -> discord.Embed:
    embed.color = STATUS_COLORS.get(status, discord.Color.blurple())
    found = False
    for field in embed.fields:
        if field.name.casefold() == "status":
            field.value = f"**{status}**"
            found = True
    if not found:
        embed.add_field(name="Status", value=f"**{status}**", inline=True)
    return embed
