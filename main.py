import os
import asyncio
import logging

import discord
from aiohttp import web
from discord.ext import commands

from config import DISCORD_TOKEN
from utils.database import init_db
from utils.automod import handle_automod

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger(__name__)


OWNER_ID = 901703521194365028


class LuminaryBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.all()
        super().__init__(
            command_prefix="!",
            intents=intents,
            help_command=None,
            owner_id=OWNER_ID,
        )
        self._web_task = None

    async def setup_hook(self):
        init_db()
        await self.load_extension("cogs.admin")
        await self.load_extension("cogs.events")
        log.info("Расширения загружены")
        self._web_task = asyncio.create_task(self._run_http())

    async def _run_http(self):
        async def health(request):
            return web.Response(text="OK")

        app = web.Application()
        app.router.add_get("/", health)
        port = int(os.environ.get("PORT", 8080))
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "0.0.0.0", port)
        await site.start()
        log.info(f"HTTP server on port {port}")

    async def on_ready(self):
        log.info(f"Бот {self.user} ({self.user.id}) запущен и готов к работе")
        log.info(f"Серверов: {len(self.guilds)}")

    async def on_message(self, message: discord.Message):
        if message.author != self.user:
            await handle_automod(self, message)
        await self.process_commands(message)

    async def on_guild_join(self, guild: discord.Guild):
        from utils.database import create_guild_config
        create_guild_config(guild.id)
        if guild.owner:
            from utils.database import add_bot_admin
            add_bot_admin(guild.id, guild.owner.id)


bot = LuminaryBot()

if __name__ == "__main__":
    if not DISCORD_TOKEN:
        log.error("DISCORD_TOKEN не найден в .env файле")
        exit(1)
    bot.run(DISCORD_TOKEN)
