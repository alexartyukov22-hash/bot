import discord
from discord.ext import commands
from utils import database as db
from utils.antinuke import handle_action, create_backup
from utils.automod import handle_automod


class Events(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _check_action(self, guild, action_type, audit_action, extra_fn, user_filter=True):
        try:
            async for entry in guild.audit_logs(limit=1, action=audit_action):
                if entry.user and entry.user.id != self.bot.user.id:
                    if isinstance(entry.user, discord.Member):
                        member = entry.user
                    else:
                        member = guild.get_member(entry.user.id)
                    if member:
                        await handle_action(self.bot, guild, member, action_type, extra=extra_fn(entry))
        except (discord.Forbidden, discord.HTTPException):
            pass

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel):
        await self._check_action(
            channel.guild, "channel_create", discord.AuditLogAction.channel_create,
            lambda e: f"Создан канал: {channel.mention}"
        )

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel):
        await self._check_action(
            channel.guild, "channel_delete", discord.AuditLogAction.channel_delete,
            lambda e: f"Удалён канал: {channel.name}"
        )

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role):
        await self._check_action(
            role.guild, "role_create", discord.AuditLogAction.role_create,
            lambda e: f"Создана роль: {role.name}"
        )

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        await self._check_action(
            role.guild, "role_delete", discord.AuditLogAction.role_delete,
            lambda e: f"Удалена роль: {role.name}"
        )

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User):
        await self._check_action(
            guild, "ban", discord.AuditLogAction.ban,
            lambda e: f"Забанен: {user.mention} (`{user.id}`)"
        )

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        guild = member.guild
        try:
            async for entry in guild.audit_logs(limit=1, action=discord.AuditLogAction.kick):
                if (entry.user and entry.user.id != self.bot.user.id
                        and entry.target and entry.target.id == member.id):
                    if isinstance(entry.user, discord.Member):
                        await handle_action(self.bot, guild, entry.user, "kick",
                                            extra=f"Кикнут: {member.mention} (`{member.id}`)")
        except discord.Forbidden:
            pass

    @commands.Cog.listener()
    async def on_webhooks_update(self, channel: discord.abc.GuildChannel):
        await self._check_action(
            channel.guild, "webhook_create", discord.AuditLogAction.webhook_create,
            lambda e: f"Вебхук создан в: {channel.mention}"
        )

    @commands.Cog.listener()
    async def on_guild_emojis_update(self, guild: discord.Guild, before, after):
        added = [e for e in after if e not in before]
        removed = [e for e in before if e not in after]
        if added:
            await self._check_action(
                guild, "emoji_create", discord.AuditLogAction.emoji_create,
                lambda e: f"Создано эмодзи: {added[0].name}"
            )
        if removed:
            await self._check_action(
                guild, "emoji_delete", discord.AuditLogAction.emoji_delete,
                lambda e: f"Удалено эмодзи: {removed[0].name}"
            )

    @commands.Cog.listener()
    async def on_guild_update(self, before: discord.Guild, after: discord.Guild):
        if before.name != after.name or before.icon != after.icon:
            changes = []
            if before.name != after.name:
                changes.append(f"Название: `{before.name}` → `{after.name}`")
            if before.icon != after.icon:
                changes.append("Иконка изменена")
            await self._check_action(
                after, "server_update", discord.AuditLogAction.guild_update,
                lambda e: "\n".join(changes)
            )

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        guild = member.guild
        config = db.get_guild_config(guild.id)

        if config and config["enabled"]:
            now = discord.utils.utcnow()
            age = (now - member.created_at).days
            if age < 7:
                try:
                    await guild.ban(member, reason=f"Anti-Nuke: аккаунту меньше 7 дней ({age}д)")
                except discord.Forbidden:
                    pass

                log_channel_id = config.get("log_channel_id")
                if log_channel_id:
                    channel = guild.get_channel(log_channel_id)
                    if channel:
                        embed = discord.Embed(
                            title="Заблокирован новый аккаунт",
                            description=f"{member.mention} (`{member.id}`)\nВозраст: {age} дней",
                            color=0xED4245,
                        )
                        await channel.send(embed=embed)

        ar = db.get_auto_role(guild.id)
        if ar and ar["enabled"] and ar["role_id"]:
            role = guild.get_role(ar["role_id"])
            if role:
                try:
                    await member.add_roles(role, reason="Auto-Role")
                except (discord.Forbidden, discord.HTTPException):
                    pass

    @commands.Cog.listener()
    async def on_guild_available(self, guild: discord.Guild):
        db.create_guild_config(guild.id)
        db.create_automod_config(guild.id)
        if guild.owner:
            db.add_bot_admin(guild.id, guild.owner.id)


async def setup(bot: commands.Bot):
    await bot.add_cog(Events(bot))
