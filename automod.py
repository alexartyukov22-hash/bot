import re
import time
from datetime import timedelta
from collections import defaultdict, deque
from typing import Optional

import discord
from discord.ext import commands

from . import database as db

URL_PATTERN = re.compile(r"https?://[^\s]+", re.IGNORECASE)

DISCORD_INVITE_PATTERN = re.compile(
    r"(discord\.(com|gg|app)/invite|discord\.gg)/[a-zA-Z0-9_\-]+", re.IGNORECASE
)

_flood_tracker: dict[int, dict[int, deque[float]]] = defaultdict(lambda: defaultdict(lambda: deque()))


def is_link(text: str) -> bool:
    return bool(URL_PATTERN.search(text))


def is_discord_invite(text: str) -> bool:
    return bool(DISCORD_INVITE_PATTERN.search(text))


def check_flood(guild_id: int, user_id: int, limit: int, window: int) -> bool:
    now = time.time()
    q = _flood_tracker[guild_id][user_id]
    q.append(now)
    while q and now - q[0] > window:
        q.popleft()
    return len(q) >= limit


async def handle_automod(bot: commands.Bot, message: discord.Message):
    if message.author.bot:
        return
    if not message.guild:
        return

    guild_id = message.guild.id
    config = db.get_automod_config(guild_id)
    if not config or not config["enabled"]:
        return

    if message.author == message.guild.owner:
        return
    if db.is_whitelisted(guild_id, message.author.id):
        return

    reasons = []

    if config["links"]:
        if is_link(message.content) or is_discord_invite(message.content):
            reasons.append("ссылка/приглашение")

    if config["flood"]:
        limit = config.get("flood_limit", 5)
        window = config.get("flood_window", 5)
        if check_flood(guild_id, message.author.id, limit, window):
            reasons.append("флуд")

    if not reasons:
        return

    reason_str = ", ".join(reasons)
    timeout_hours = config.get("timeout_hours", 24)
    timeout_until = discord.utils.utcnow() + timedelta(hours=timeout_hours)

    deleted_count = 0
    try:
        await message.delete()
        deleted_count += 1

        def is_user_msg(m):
            return m.author.id == message.author.id

        async for msg in message.channel.history(limit=50):
            if msg.author.id == message.author.id and msg.id != message.id:
                try:
                    await msg.delete()
                    deleted_count += 1
                except (discord.Forbidden, discord.HTTPException):
                    pass
    except (discord.Forbidden, discord.HTTPException):
        pass

    try:
        await message.author.timeout(timeout_until, reason=f"AutoMod: {reason_str}")
    except (discord.Forbidden, discord.HTTPException):
        pass

    log_ch_id = db.get_guild_config(guild_id)
    log_ch_id = log_ch_id.get("log_channel_id") if log_ch_id else None
    if log_ch_id:
        channel = message.guild.get_channel(log_ch_id)
        if channel:
            embed = discord.Embed(
                title="AutoMod: Нарушение",
                description=f"**Пользователь:** {message.author.mention} (`{message.author.id}`)\n"
                            f"**Причина:** {reason_str}\n"
                            f"**Канал:** {message.channel.mention}\n"
                            f"**Удалено сообщений:** {deleted_count}",
                color=0xED4245,
            )
            if message.content:
                embed.add_field(name="Сообщение", value=message.content[:1000], inline=False)
            embed.set_footer(text=f"Тайм-аут: {timeout_hours}ч")
            try:
                await channel.send(embed=embed)
            except (discord.Forbidden, discord.HTTPException):
                pass
