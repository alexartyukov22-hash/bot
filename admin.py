import discord
from discord.ext import commands
from utils import database as db
from utils.antinuke import RESTRICTED_ACTIONS, ACTION_EVENTS, DEFAULT_LIMITS, create_backup
from config import EMBED_COLOR, SUCCESS_COLOR, ERROR_COLOR


def is_owner():
    async def predicate(ctx: commands.Context) -> bool:
        if await ctx.bot.is_owner(ctx.author):
            return True
        await ctx.reply("Только владелец бота может использовать эту команду")
        return False
    return commands.check(predicate)


def is_bot_admin():
    async def predicate(ctx: commands.Context) -> bool:
        if ctx.guild is None:
            return False
        if await ctx.bot.is_owner(ctx.author):
            return True
        if db.is_bot_admin(ctx.guild.id, ctx.author.id):
            return True
        await ctx.reply("У тебя нет доступа к этой команде")
        return False
    return commands.check(predicate)


class Admin(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="ping")
    async def ping(self, ctx: commands.Context):
        await ctx.reply("Понг! 🏓")

    @commands.command(name="addadmin")
    @is_owner()
    async def addadmin(self, ctx: commands.Context, user: discord.Member):
        db.add_bot_admin(ctx.guild.id, user.id)
        embed = discord.Embed(title=f"{user.mention} теперь администратор бота", color=SUCCESS_COLOR)
        await ctx.reply(embed=embed)

    @commands.command(name="removeadmin")
    @is_bot_admin()
    async def removeadmin(self, ctx: commands.Context, user: discord.Member):
        db.remove_bot_admin(ctx.guild.id, user.id)
        embed = discord.Embed(title=f"{user.mention} больше не администратор бота", color=ERROR_COLOR)
        await ctx.reply(embed=embed)

    @commands.command(name="adminlist")
    @is_bot_admin()
    async def adminlist(self, ctx: commands.Context):
        owner_id = ctx.bot.owner_id
        owner = ctx.guild.get_member(owner_id)
        owner_text = f"👑 {owner.mention} (`{owner_id}`)" if owner else f"👑 `{owner_id}`"

        admins = [u for u in db.get_bot_admins(ctx.guild.id) if u != owner_id]
        if admins:
            lines = []
            for uid in admins:
                m = ctx.guild.get_member(uid)
                lines.append(f"• {m.mention} (`{uid}`)" if m else f"• `{uid}`")
            desc = f"**Владелец:**\n{owner_text}\n\n**Администраторы:**\n" + "\n".join(lines)
        else:
            desc = f"**Владелец:**\n{owner_text}\n\nАдминистраторов нет"

        embed = discord.Embed(title="Доступ к боту", description=desc, color=0x57F287)
        await ctx.reply(embed=embed)

    @commands.command(name="antinuke")
    @is_bot_admin()
    async def antinuke_menu(self, ctx: commands.Context):
        config = db.get_guild_config(ctx.guild.id)
        if not config:
            config = db.create_guild_config(ctx.guild.id)
        limits = db.get_all_action_limits(ctx.guild.id)
        whitelist = db.get_whitelist(ctx.guild.id)
        whitelist_mentions = []
        for uid in whitelist:
            user = ctx.guild.get_member(uid)
            whitelist_mentions.append(user.mention if user else f"`{uid}`")
        embed = discord.Embed(title="Anti-Nuke Protection", color=EMBED_COLOR)
        status = "🟢 Включена" if config["enabled"] else "🔴 Выключена"
        embed.add_field(name="Статус", value=status, inline=True)
        embed.add_field(name="Наказание", value=config.get("punishment", "ban").upper(), inline=True)
        embed.add_field(name="Окно (сек)", value=config.get("window_seconds", 10), inline=True)
        embed.add_field(name="Автовосстановление", value="✅ Да" if config.get("restore") else "❌ Нет", inline=True)
        log_ch = ctx.guild.get_channel(config["log_channel_id"]) if config.get("log_channel_id") else None
        embed.add_field(name="Лог-канал", value=log_ch.mention if log_ch else "Не настроен", inline=True)
        limits_str = "\n".join(
            f"`{ACTION_EVENTS.get(a, a)}`: {limits.get(a, DEFAULT_LIMITS.get(a, 3))}"
            for a in RESTRICTED_ACTIONS
        ) or "Стандартные"
        embed.add_field(name="Лимиты", value=limits_str, inline=False)
        wl_str = ", ".join(whitelist_mentions) if whitelist_mentions else "Нет"
        embed.add_field(name="Whitelist", value=wl_str, inline=False)
        await ctx.reply(embed=embed)

    @commands.command(name="antinuke-enable")
    @is_bot_admin()
    async def enable(self, ctx: commands.Context):
        db.create_guild_config(ctx.guild.id)
        db.set_guild_config(ctx.guild.id, enabled=1)
        await create_backup(ctx.guild)
        embed = discord.Embed(title="Anti-Nuke включён", color=SUCCESS_COLOR)
        await ctx.reply(embed=embed)

    @commands.command(name="antinuke-disable")
    @is_bot_admin()
    async def disable(self, ctx: commands.Context):
        db.set_guild_config(ctx.guild.id, enabled=0)
        embed = discord.Embed(title="Anti-Nuke выключен", color=ERROR_COLOR)
        await ctx.reply(embed=embed)

    @commands.command(name="antinuke-punish")
    @is_bot_admin()
    async def punish(self, ctx: commands.Context, punishment: str = "ban"):
        if punishment.lower() not in ("ban", "kick"):
            return await ctx.reply("Наказание: ban или kick")
        db.set_guild_config(ctx.guild.id, punishment=punishment.lower())
        embed = discord.Embed(title=f"Наказание: {punishment.upper()}", color=SUCCESS_COLOR)
        await ctx.reply(embed=embed)

    @commands.command(name="antinuke-window")
    @is_bot_admin()
    async def set_window(self, ctx: commands.Context, seconds: int):
        if seconds < 5 or seconds > 300:
            embed = discord.Embed(title="Окно должно быть от 5 до 300 секунд", color=ERROR_COLOR)
            return await ctx.reply(embed=embed)
        db.set_guild_config(ctx.guild.id, window_seconds=seconds)
        embed = discord.Embed(title=f"Окно установлено: {seconds}с", color=SUCCESS_COLOR)
        await ctx.reply(embed=embed)

    @commands.command(name="antinuke-limit")
    @is_bot_admin()
    async def set_limit(self, ctx: commands.Context, action: str, limit: int):
        if action not in RESTRICTED_ACTIONS:
            return await ctx.reply(f"Доступные действия: {', '.join(RESTRICTED_ACTIONS)}")
        if limit < 1 or limit > 100:
            return await ctx.reply("Лимит от 1 до 100")
        db.set_action_limit(ctx.guild.id, action, limit)
        embed = discord.Embed(title=f"Лимит {ACTION_EVENTS.get(action, action)}: {limit}", color=SUCCESS_COLOR)
        await ctx.reply(embed=embed)

    @commands.command(name="antinuke-log")
    @is_bot_admin()
    async def set_log(self, ctx: commands.Context, channel: discord.TextChannel):
        db.set_guild_config(ctx.guild.id, log_channel_id=channel.id)
        embed = discord.Embed(title=f"Лог-канал: {channel.mention}", color=SUCCESS_COLOR)
        await ctx.reply(embed=embed)

    @commands.command(name="antinuke-restore")
    @is_bot_admin()
    async def restore(self, ctx: commands.Context, mode: str = "on"):
        if mode.lower() not in ("on", "off"):
            return await ctx.reply("Используй: on или off")
        db.set_guild_config(ctx.guild.id, restore=1 if mode.lower() == "on" else 0)
        embed = discord.Embed(title=f"Автовосстановление: {'вкл' if mode == 'on' else 'выкл'}", color=SUCCESS_COLOR if mode == "on" else ERROR_COLOR)
        await ctx.reply(embed=embed)

    @commands.command(name="antinuke-whitelist")
    @is_bot_admin()
    async def whitelist(self, ctx: commands.Context, action: str = "list", user: discord.Member = None):
        if action == "list":
            whitelist = db.get_whitelist(ctx.guild.id)
            if not whitelist:
                embed = discord.Embed(title="Whitelist пуст", color=0x5865F2)
            else:
                mentions = []
                for uid in whitelist:
                    m = ctx.guild.get_member(uid)
                    mentions.append(f"• {m.mention} (`{uid}`)" if m else f"• `{uid}`")
                embed = discord.Embed(title=f"Whitelist ({len(whitelist)})", description="\n".join(mentions), color=0x57F287)
            await ctx.reply(embed=embed)
        elif action == "add":
            if not user:
                return await ctx.reply("Укажи пользователя: !antinuke-whitelist add @user")
            db.add_whitelist(ctx.guild.id, user.id)
            embed = discord.Embed(title=f"{user.mention} добавлен в whitelist", color=0x57F287)
            await ctx.reply(embed=embed)
        elif action == "remove":
            if not user:
                return await ctx.reply("Укажи пользователя: !antinuke-whitelist remove @user")
            db.remove_whitelist(ctx.guild.id, user.id)
            embed = discord.Embed(title=f"{user.mention} удалён из whitelist", color=0xED4245)
            await ctx.reply(embed=embed)
        else:
            await ctx.reply("Действие: list, add @user, remove @user")

    @commands.command(name="antinuke-backup")
    @is_bot_admin()
    async def backup(self, ctx: commands.Context):
        await create_backup(ctx.guild)
        embed = discord.Embed(title="Бэкап создан", color=SUCCESS_COLOR)
        await ctx.reply(embed=embed)

    @commands.group(name="automod")
    @is_bot_admin()
    async def automod(self, ctx: commands.Context):
        if ctx.invoked_subcommand is None:
            config = db.get_automod_config(ctx.guild.id)
            if not config:
                config = db.create_automod_config(ctx.guild.id)
            embed = discord.Embed(title="AutoMod", color=EMBED_COLOR)
            status = "🟢 Вкл" if config["enabled"] else "🔴 Выкл"
            embed.add_field(name="Статус", value=status, inline=True)
            embed.add_field(name="Ссылки", value="✅" if config["links"] else "❌", inline=True)
            embed.add_field(name="Флуд", value="✅" if config["flood"] else "❌", inline=True)
            embed.add_field(name="Лимит флуда", value=f"{config['flood_limit']} за {config['flood_window']}с", inline=True)
            embed.add_field(name="Тайм-аут", value=f"{config['timeout_hours']}ч", inline=True)
            await ctx.reply(embed=embed)

    @automod.command(name="on")
    async def automod_on(self, ctx: commands.Context):
        db.create_automod_config(ctx.guild.id)
        db.set_automod_config(ctx.guild.id, enabled=1)
        embed = discord.Embed(title="AutoMod включён", color=SUCCESS_COLOR)
        await ctx.reply(embed=embed)

    @automod.command(name="off")
    async def automod_off(self, ctx: commands.Context):
        db.set_automod_config(ctx.guild.id, enabled=0)
        embed = discord.Embed(title="AutoMod выключен", color=ERROR_COLOR)
        await ctx.reply(embed=embed)

    @automod.command(name="links")
    async def automod_links(self, ctx: commands.Context, mode: str = "on"):
        if mode not in ("on", "off"):
            return await ctx.reply("on или off")
        db.set_automod_config(ctx.guild.id, links=1 if mode == "on" else 0)
        embed = discord.Embed(title=f"Фильтр ссылок: {mode}", color=SUCCESS_COLOR if mode == "on" else ERROR_COLOR)
        await ctx.reply(embed=embed)

    @automod.command(name="flood")
    async def automod_flood(self, ctx: commands.Context, mode: str = "on"):
        if mode not in ("on", "off"):
            return await ctx.reply("on или off")
        db.set_automod_config(ctx.guild.id, flood=1 if mode == "on" else 0)
        embed = discord.Embed(title=f"Защита от флуда: {mode}", color=SUCCESS_COLOR if mode == "on" else ERROR_COLOR)
        await ctx.reply(embed=embed)

    @automod.command(name="flood-limit")
    async def automod_flood_limit(self, ctx: commands.Context, count: int):
        if count < 2 or count > 50:
            return await ctx.reply("Лимит от 2 до 50")
        db.set_automod_config(ctx.guild.id, flood_limit=count)
        embed = discord.Embed(title=f"Лимит флуда: {count} сообщ.", color=SUCCESS_COLOR)
        await ctx.reply(embed=embed)

    @automod.command(name="timeout")
    async def automod_timeout(self, ctx: commands.Context, hours: int):
        if hours < 1 or hours > 168:
            return await ctx.reply("От 1 до 168 часов")
        db.set_automod_config(ctx.guild.id, timeout_hours=hours)
        embed = discord.Embed(title=f"Тайм-аут: {hours}ч", color=SUCCESS_COLOR)
        await ctx.reply(embed=embed)

    @commands.command(name="очистить")
    @is_bot_admin()
    async def clear(self, ctx: commands.Context, count: int = 10):
        if count < 1 or count > 100:
            return await ctx.reply("От 1 до 100")
        deleted = await ctx.channel.purge(limit=count + 1)
        embed = discord.Embed(title=f"Удалено {len(deleted) - 1} сообщ.", color=SUCCESS_COLOR)
        await ctx.send(embed=embed, delete_after=5)


async def setup(bot: commands.Bot):
    await bot.add_cog(Admin(bot))
