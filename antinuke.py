import time
from collections import defaultdict, deque
from typing import Optional

import discord
from discord.ext import commands

from . import database as db
from config import DEFAULT_LIMITS, DEFAULT_WINDOW_SECONDS, DEFAULT_PUNISHMENT, DEFAULT_RESTORE


class ActionTracker:
    def __init__(self):
        self._actions: dict[int, dict[int, deque[float]]] = defaultdict(lambda: defaultdict(lambda: deque()))

    def track(self, guild_id: int, user_id: int, action: str):
        key = (guild_id, action)
        if user_id not in self._actions[key]:
            self._actions[key][user_id] = deque()
        self._actions[key][user_id].append(time.time())

    def count_in_window(self, guild_id: int, user_id: int, action: str, window: int) -> int:
        key = (guild_id, action)
        now = time.time()
        q = self._actions.get(key, {}).get(user_id)
        if not q:
            return 0
        while q and now - q[0] > window:
            q.popleft()
        return len(q)

    def cleanup(self, guild_id: int):
        for key in list(self._actions.keys()):
            if key[0] == guild_id:
                for uid in list(self._actions[key].keys()):
                    q = self._actions[key][uid]
                    while q and time.time() - q[0] > 300:
                        q.popleft()
                    if not q:
                        del self._actions[key][uid]


tracker = ActionTracker()

RESTRICTED_ACTIONS = [
    "channel_create", "channel_delete", "role_create", "role_delete",
    "ban", "kick", "webhook_create", "emoji_create", "emoji_delete",
    "server_update",
]

ACTION_EVENTS = {
    "channel_create": "создание каналов",
    "channel_delete": "удаление каналов",
    "role_create": "создание ролей",
    "role_delete": "удаление ролей",
    "ban": "баны",
    "kick": "кики",
    "webhook_create": "создание вебхуков",
    "emoji_create": "создание эмодзи",
    "emoji_delete": "удаление эмодзи",
    "server_update": "изменение сервера",
}


async def handle_action(
    bot: commands.Bot,
    guild: discord.Guild,
    member: discord.Member,
    action: str,
    extra: Optional[str] = None,
):
    config = db.get_guild_config(guild.id)
    if not config or not config["enabled"]:
        return False

    try:
        guild_owner = guild.owner
    except Exception:
        guild_owner = None
    if guild_owner and member.id == guild_owner.id:
        return False

    if member.top_role >= guild.me.top_role:
        return False

    if db.is_whitelisted(guild.id, member.id):
        return False

    limit = db.get_action_limit(guild.id, action)
    if limit is None:
        limit = DEFAULT_LIMITS.get(action, 3)

    window = config.get("window_seconds", DEFAULT_WINDOW_SECONDS)
    tracker.track(guild.id, member.id, action)
    count = tracker.count_in_window(guild.id, member.id, action, window)

    if count > limit:
        await punish(bot, guild, member, action, count, window, extra)
        return True

    return False


async def punish(
    bot: commands.Bot,
    guild: discord.Guild,
    member: discord.Member,
    action: str,
    count: int,
    window: int,
    extra: Optional[str] = None,
):
    config = db.get_guild_config(guild.id)
    punishment = config.get("punishment", DEFAULT_PUNISHMENT) if config else DEFAULT_PUNISHMENT

    action_name = ACTION_EVENTS.get(action, action)
    reason = f"Anti-Nuke: превышен лимит {action_name} ({count} за {window}с)"

    try:
        if punishment == "ban":
            await guild.ban(member, reason=reason, delete_message_days=1)
        else:
            await guild.kick(member, reason=reason)
    except (discord.Forbidden, discord.HTTPException):
        pass

    embed = discord.Embed(
        title="Нарушитель заблокирован",
        description=f"**Пользователь:** {member.mention} (`{member.id}`)\n**Причина:** {reason}",
        color=0xED4245,
    )
    if extra:
        embed.add_field(name="Детали", value=extra, inline=False)
    embed.set_footer(text=f"Наказание: {punishment.upper()}")

    log_channel_id = config.get("log_channel_id") if config else None
    if log_channel_id:
        channel = guild.get_channel(log_channel_id)
        if channel:
            try:
                await channel.send(embed=embed)
            except discord.Forbidden:
                pass

    if config and config.get("restore", DEFAULT_RESTORE):
        await restore_backup(bot, guild)


async def restore_backup(bot: commands.Bot, guild: discord.Guild):
    import json

    channels_data = db.get_backup(guild.id, "channels")
    roles_data = db.get_backup(guild.id, "roles")

    if channels_data:
        channels = json.loads(channels_data)
        existing = {c.name for c in guild.channels}
        for ch in channels:
            if ch["name"] not in existing:
                try:
                    if ch["type"] == "text":
                        await guild.create_text_channel(ch["name"], category=None)
                    elif ch["type"] == "voice":
                        await guild.create_voice_channel(ch["name"], category=None)
                except discord.Forbidden:
                    break

    if roles_data:
        roles = json.loads(roles_data)
        existing = {r.name for r in guild.roles}
        for r in reversed(roles):
            if r["name"] not in existing and r["name"] != "@everyone":
                try:
                    await guild.create_role(
                        name=r["name"],
                        permissions=discord.Permissions(r.get("permissions", 0)),
                        color=r.get("color", 0),
                        hoist=r.get("hoist", False),
                        mentionable=r.get("mentionable", False),
                    )
                except discord.Forbidden:
                    break


async def create_backup(guild: discord.Guild):
    import json

    channels = []
    for ch in guild.channels:
        if isinstance(ch, (discord.TextChannel, discord.VoiceChannel, discord.CategoryChannel)):
            channels.append({"name": ch.name, "type": "text" if isinstance(ch, discord.TextChannel) else "voice"})

    roles = []
    for r in sorted(guild.roles, key=lambda x: x.position, reverse=True):
        if r.name != "@everyone":
            roles.append({
                "name": r.name,
                "permissions": r.permissions.value,
                "color": r.color.value,
                "hoist": r.hoist,
                "mentionable": r.mentionable,
            })

    db.save_backup(guild.id, "channels", json.dumps(channels))
    db.save_backup(guild.id, "roles", json.dumps(roles))
