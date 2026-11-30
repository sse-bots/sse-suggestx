from __future__ import annotations
import asyncio
import logging
import random
import discord
from discord import app_commands
from discord.ext import commands
from pymongo import MongoClient

from config import TOKEN, MONGODB_URI, DATABASE_NAME, LOG_LEVEL
from database.connection import create_mongo_client
from database.config_store import ConfigStore
from database.panel_store import PanelStore
from cogs import suggestions, panels, settings

from sse_bot_core.activation import setup_activation
from sse_bot_core.help_menu import setup_help
from sse_bot_core.heartbeat_client import start_heartbeat
from sse_bot_core.keep_alive import keep_alive
from sse_bot_core.runtime_retry import retry_runtime_lease

logging.basicConfig(level=LOG_LEVEL,
                    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
log = logging.getLogger("sse-suggestx")

intents = discord.Intents.default()
intents.guilds = True
intents.guild_reactions = True

class SuggestXBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix=commands.when_mentioned, intents=intents, help_command=None)
        self.mongo: MongoClient | None = None
        self.config_store: ConfigStore | None = None
        self.panel_store: PanelStore | None = None
        self._heartbeat_started = False

    async def db_call(self, function, *args, **kwargs):
        return await asyncio.to_thread(function, *args, **kwargs)

    async def setup_hook(self):
        if not TOKEN: raise RuntimeError("DISCORD_TOKEN is missing from .env")
        if not MONGODB_URI: raise RuntimeError("MONGODB_URI is missing from .env")
        self.mongo = await asyncio.to_thread(create_mongo_client, MONGODB_URI)
        database = self.mongo[DATABASE_NAME]
        self.config_store = ConfigStore(database)
        self.panel_store = PanelStore(database)
        await asyncio.to_thread(self.config_store.initialize)
        await asyncio.to_thread(self.panel_store.initialize)

        await suggestions.setup(self)
        await panels.setup(self)
        await settings.setup(self)
        setup_help(self)
        await retry_runtime_lease(setup_activation, self, logger=log)
        log.info("SuggestX modules, MongoDB stores, and SSE activation initialized.")

    async def on_ready(self):
        if not self._heartbeat_started:
            start_heartbeat(self)
            self._heartbeat_started = True
        log.info("SSE SuggestX is ready | Logged in as %s (%s) | Guilds: %s",
                 self.user, self.user.id, len(self.guilds))

    async def close(self):
        task = getattr(self, "_sse_heartbeat_task", None)
        if task and not task.done():
            task.cancel()
            try: await task
            except asyncio.CancelledError: pass
        activation_client = getattr(self, "_sse_activation_client", None)
        if activation_client is not None: activation_client.close()
        if self.mongo: self.mongo.close()
        await super().close()

bot = SuggestXBot()

@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CheckFailure):
        message = str(error) or "You do not have permission to use this command."
    else:
        log.error("Slash command failed", exc_info=(type(error), error, error.__traceback__))
        message = "Something went wrong while running that command. The error has been logged."
    try:
        if interaction.response.is_done(): await interaction.followup.send(message, ephemeral=True)
        else: await interaction.response.send_message(message, ephemeral=True)
    except discord.HTTPException:
        log.exception("Could not send slash-command error response")

async def run_bot_with_login_retry():
    """Retry temporary Discord/Cloudflare login blocks without crashing Render."""
    delay = 300  # Begin with a 5-minute wait.

    while True:
        try:
            await bot.start(TOKEN)
            return  # The bot was intentionally closed.
        except discord.HTTPException as exc:
            if exc.status != 429:
                raise
            body = str(getattr(exc, "text", "") or exc)
            log.error(
                "Discord login was rate-limited (HTTP 429; possibly Cloudflare "
                "Error 1015). Keeping Render alive; retrying in %.0f seconds. "
                "Response: %s",
                delay,
                body[:500].replace("\n", " "),
            )
        except (asyncio.TimeoutError, OSError) as exc:
            log.exception(
                "Temporary network error during startup: %s. Retrying in %.0f seconds.",
                exc,
                delay,
            )

        await asyncio.sleep(delay + random.uniform(0, min(60, delay * 0.15)))
        delay = min(delay * 2, 3600)  # Maximum one-hour interval.


async def async_main():
    if not TOKEN:
        raise RuntimeError("DISCORD_TOKEN is missing. Add it to Render Environment.")
    try:
        await run_bot_with_login_retry()
    finally:
        await bot.close()


def main():
    if not TOKEN:
        raise RuntimeError("DISCORD_TOKEN is missing. Add it to Render Environment.")
    # Start the health endpoint once; keep it running during login retries.
    keep_alive()
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
