import logging

import discord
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

    async def setup_hook(self):
        init_db()
        await self.load_extension("cogs.admin")
        await self.load_extension("cogs.events")
        log.info("Расширения загружены")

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
