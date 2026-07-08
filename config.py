import os
from dotenv import load_dotenv

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
DISCORD_CLIENT_ID = os.getenv("DISCORD_CLIENT_ID")

EMBED_COLOR = 0x5865F2
ERROR_COLOR = 0xED4245
SUCCESS_COLOR = 0x57F287
WARN_COLOR = 0xFEE75C

DEFAULT_LIMITS = {
    "channel_create": 3,
    "channel_delete": 3,
    "role_create": 3,
    "role_delete": 3,
    "ban": 2,
    "kick": 2,
    "webhook_create": 2,
    "emoji_create": 3,
    "emoji_delete": 3,
    "server_update": 1,
}

DEFAULT_WINDOW_SECONDS = 10
DEFAULT_PUNISHMENT = "ban"
DEFAULT_RESTORE = True
