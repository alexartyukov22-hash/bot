import sqlite3
import threading
from typing import Optional, Any

_local = threading.local()


def _get_connection() -> sqlite3.Connection:
    if not hasattr(_local, "conn") or _local.conn is None:
        _local.conn = sqlite3.connect("data.db")
        _local.conn.row_factory = sqlite3.Row
        _local.conn.execute("PRAGMA journal_mode=WAL")
        _local.conn.execute("PRAGMA foreign_keys=ON")
    return _local.conn


def init_db():
    conn = _get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS guild_config (
            guild_id INTEGER PRIMARY KEY,
            enabled INTEGER NOT NULL DEFAULT 0,
            punishment TEXT NOT NULL DEFAULT 'ban',
            window_seconds INTEGER NOT NULL DEFAULT 10,
            restore INTEGER NOT NULL DEFAULT 1,
            log_channel_id INTEGER
        );
        CREATE TABLE IF NOT EXISTS action_limits (
            guild_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            limit_value INTEGER NOT NULL,
            PRIMARY KEY (guild_id, action),
            FOREIGN KEY (guild_id) REFERENCES guild_config(guild_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS whitelist (
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            PRIMARY KEY (guild_id, user_id),
            FOREIGN KEY (guild_id) REFERENCES guild_config(guild_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS server_backup (
            guild_id INTEGER NOT NULL,
            type TEXT NOT NULL,
            data TEXT NOT NULL,
            PRIMARY KEY (guild_id, type),
            FOREIGN KEY (guild_id) REFERENCES guild_config(guild_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS automod_config (
            guild_id INTEGER PRIMARY KEY,
            enabled INTEGER NOT NULL DEFAULT 1,
            links INTEGER NOT NULL DEFAULT 1,
            flood INTEGER NOT NULL DEFAULT 1,
            flood_limit INTEGER NOT NULL DEFAULT 5,
            flood_window INTEGER NOT NULL DEFAULT 5,
            timeout_hours INTEGER NOT NULL DEFAULT 24,
            FOREIGN KEY (guild_id) REFERENCES guild_config(guild_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS private_voice (
            channel_id INTEGER PRIMARY KEY,
            creator_id INTEGER NOT NULL,
            guild_id INTEGER NOT NULL,
            FOREIGN KEY (guild_id) REFERENCES guild_config(guild_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS auto_role (
            guild_id INTEGER PRIMARY KEY,
            enabled INTEGER NOT NULL DEFAULT 0,
            role_id INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (guild_id) REFERENCES guild_config(guild_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS ls_sent (
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            PRIMARY KEY (guild_id, user_id),
            FOREIGN KEY (guild_id) REFERENCES guild_config(guild_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS lsall_allowed (
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            PRIMARY KEY (guild_id, user_id),
            FOREIGN KEY (guild_id) REFERENCES guild_config(guild_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS ls_allowed (
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            PRIMARY KEY (guild_id, user_id),
            FOREIGN KEY (guild_id) REFERENCES guild_config(guild_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS news_allowed (
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            PRIMARY KEY (guild_id, user_id),
            FOREIGN KEY (guild_id) REFERENCES guild_config(guild_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS bot_admins (
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            PRIMARY KEY (guild_id, user_id),
            FOREIGN KEY (guild_id) REFERENCES guild_config(guild_id) ON DELETE CASCADE
        );
    """)
    conn.commit()


def get_guild_config(guild_id: int) -> Optional[dict]:
    conn = _get_connection()
    row = conn.execute("SELECT * FROM guild_config WHERE guild_id = ?", (guild_id,)).fetchone()
    if row is None:
        return None
    return dict(row)


def create_guild_config(guild_id: int) -> dict:
    conn = _get_connection()
    conn.execute(
        "INSERT OR IGNORE INTO guild_config (guild_id) VALUES (?)",
        (guild_id,),
    )
    conn.commit()
    return get_guild_config(guild_id)


def set_guild_config(guild_id: int, **kwargs):
    conn = _get_connection()
    cols = ", ".join(f"{k} = ?" for k in kwargs)
    vals = list(kwargs.values()) + [guild_id]
    conn.execute(f"UPDATE guild_config SET {cols} WHERE guild_id = ?", vals)
    conn.commit()


def get_action_limit(guild_id: int, action: str) -> int:
    conn = _get_connection()
    row = conn.execute(
        "SELECT limit_value FROM action_limits WHERE guild_id = ? AND action = ?",
        (guild_id, action),
    ).fetchone()
    return row["limit_value"] if row else None


def set_action_limit(guild_id: int, action: str, limit_value: int):
    conn = _get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO action_limits (guild_id, action, limit_value) VALUES (?, ?, ?)",
        (guild_id, action, limit_value),
    )
    conn.commit()


def get_all_action_limits(guild_id: int) -> dict:
    conn = _get_connection()
    rows = conn.execute(
        "SELECT action, limit_value FROM action_limits WHERE guild_id = ?",
        (guild_id,),
    ).fetchall()
    return {r["action"]: r["limit_value"] for r in rows}


def is_whitelisted(guild_id: int, user_id: int) -> bool:
    conn = _get_connection()
    row = conn.execute(
        "SELECT 1 FROM whitelist WHERE guild_id = ? AND user_id = ?",
        (guild_id, user_id),
    ).fetchone()
    return row is not None


def add_whitelist(guild_id: int, user_id: int):
    conn = _get_connection()
    conn.execute(
        "INSERT OR IGNORE INTO whitelist (guild_id, user_id) VALUES (?, ?)",
        (guild_id, user_id),
    )
    conn.commit()


def remove_whitelist(guild_id: int, user_id: int):
    conn = _get_connection()
    conn.execute(
        "DELETE FROM whitelist WHERE guild_id = ? AND user_id = ?",
        (guild_id, user_id),
    )
    conn.commit()


def get_whitelist(guild_id: int) -> list[int]:
    conn = _get_connection()
    rows = conn.execute(
        "SELECT user_id FROM whitelist WHERE guild_id = ?", (guild_id,)
    ).fetchall()
    return [r["user_id"] for r in rows]


def save_backup(guild_id: int, backup_type: str, data: str):
    conn = _get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO server_backup (guild_id, type, data) VALUES (?, ?, ?)",
        (guild_id, backup_type, data),
    )
    conn.commit()


def get_backup(guild_id: int, backup_type: str) -> Optional[str]:
    conn = _get_connection()
    row = conn.execute(
        "SELECT data FROM server_backup WHERE guild_id = ? AND type = ?",
        (guild_id, backup_type),
    ).fetchone()
    return row["data"] if row else None


def is_bot_admin(guild_id: int, user_id: int) -> bool:
    conn = _get_connection()
    row = conn.execute(
        "SELECT 1 FROM bot_admins WHERE guild_id = ? AND user_id = ?",
        (guild_id, user_id),
    ).fetchone()
    return row is not None


def add_bot_admin(guild_id: int, user_id: int):
    conn = _get_connection()
    conn.execute(
        "INSERT OR IGNORE INTO bot_admins (guild_id, user_id) VALUES (?, ?)",
        (guild_id, user_id),
    )
    conn.commit()


def remove_bot_admin(guild_id: int, user_id: int):
    conn = _get_connection()
    conn.execute(
        "DELETE FROM bot_admins WHERE guild_id = ? AND user_id = ?",
        (guild_id, user_id),
    )
    conn.commit()


def save_ls_recipients(guild_id: int, user_ids: list[int]):
    conn = _get_connection()
    conn.execute("DELETE FROM ls_sent WHERE guild_id = ?", (guild_id,))
    conn.executemany(
        "INSERT OR IGNORE INTO ls_sent (guild_id, user_id) VALUES (?, ?)",
        [(guild_id, uid) for uid in user_ids],
    )
    conn.commit()


def get_ls_recipients(guild_id: int) -> list[int]:
    conn = _get_connection()
    rows = conn.execute(
        "SELECT user_id FROM ls_sent WHERE guild_id = ?", (guild_id,)
    ).fetchall()
    return [r["user_id"] for r in rows]


def clear_ls_recipients(guild_id: int):
    conn = _get_connection()
    conn.execute("DELETE FROM ls_sent WHERE guild_id = ?", (guild_id,))
    conn.commit()


def is_lsall_allowed(guild_id: int, user_id: int) -> bool:
    conn = _get_connection()
    row = conn.execute(
        "SELECT 1 FROM lsall_allowed WHERE guild_id = ? AND user_id = ?",
        (guild_id, user_id),
    ).fetchone()
    return row is not None


def add_lsall_allowed(guild_id: int, user_id: int):
    conn = _get_connection()
    conn.execute(
        "INSERT OR IGNORE INTO lsall_allowed (guild_id, user_id) VALUES (?, ?)",
        (guild_id, user_id),
    )
    conn.commit()


def remove_lsall_allowed(guild_id: int, user_id: int):
    conn = _get_connection()
    conn.execute(
        "DELETE FROM lsall_allowed WHERE guild_id = ? AND user_id = ?",
        (guild_id, user_id),
    )
    conn.commit()


def get_lsall_allowed(guild_id: int) -> list[int]:
    conn = _get_connection()
    rows = conn.execute(
        "SELECT user_id FROM lsall_allowed WHERE guild_id = ?", (guild_id,)
    ).fetchall()
    return [r["user_id"] for r in rows]


def is_ls_allowed(guild_id: int, user_id: int) -> bool:
    conn = _get_connection()
    row = conn.execute(
        "SELECT 1 FROM ls_allowed WHERE guild_id = ? AND user_id = ?",
        (guild_id, user_id),
    ).fetchone()
    return row is not None


def add_ls_allowed(guild_id: int, user_id: int):
    conn = _get_connection()
    conn.execute(
        "INSERT OR IGNORE INTO ls_allowed (guild_id, user_id) VALUES (?, ?)",
        (guild_id, user_id),
    )
    conn.commit()


def remove_ls_allowed(guild_id: int, user_id: int):
    conn = _get_connection()
    conn.execute(
        "DELETE FROM ls_allowed WHERE guild_id = ? AND user_id = ?",
        (guild_id, user_id),
    )
    conn.commit()


def get_ls_allowed(guild_id: int) -> list[int]:
    conn = _get_connection()
    rows = conn.execute(
        "SELECT user_id FROM ls_allowed WHERE guild_id = ?", (guild_id,)
    ).fetchall()
    return [r["user_id"] for r in rows]


def is_news_allowed(guild_id: int, user_id: int) -> bool:
    conn = _get_connection()
    row = conn.execute(
        "SELECT 1 FROM news_allowed WHERE guild_id = ? AND user_id = ?",
        (guild_id, user_id),
    ).fetchone()
    return row is not None


def add_news_allowed(guild_id: int, user_id: int):
    conn = _get_connection()
    conn.execute(
        "INSERT OR IGNORE INTO news_allowed (guild_id, user_id) VALUES (?, ?)",
        (guild_id, user_id),
    )
    conn.commit()


def remove_news_allowed(guild_id: int, user_id: int):
    conn = _get_connection()
    conn.execute(
        "DELETE FROM news_allowed WHERE guild_id = ? AND user_id = ?",
        (guild_id, user_id),
    )
    conn.commit()


def get_news_allowed(guild_id: int) -> list[int]:
    conn = _get_connection()
    rows = conn.execute(
        "SELECT user_id FROM news_allowed WHERE guild_id = ?", (guild_id,)
    ).fetchall()
    return [r["user_id"] for r in rows]


def get_bot_admins(guild_id: int) -> list[int]:
    conn = _get_connection()
    rows = conn.execute(
        "SELECT user_id FROM bot_admins WHERE guild_id = ?", (guild_id,)
    ).fetchall()
    return [r["user_id"] for r in rows]


def _ensure_auto_role_table():
    conn = _get_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS auto_role (
            guild_id INTEGER PRIMARY KEY,
            enabled INTEGER NOT NULL DEFAULT 0,
            role_id INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (guild_id) REFERENCES guild_config(guild_id) ON DELETE CASCADE
        )
    """)
    conn.commit()


def get_auto_role(guild_id: int) -> Optional[dict]:
    _ensure_auto_role_table()
    conn = _get_connection()
    row = conn.execute("SELECT * FROM auto_role WHERE guild_id = ?", (guild_id,)).fetchone()
    if row is None:
        conn.execute("INSERT OR IGNORE INTO auto_role (guild_id) VALUES (?)", (guild_id,))
        conn.commit()
        return {"guild_id": guild_id, "enabled": 0, "role_id": 0}
    return dict(row)


def set_auto_role(guild_id: int, **kwargs):
    conn = _get_connection()
    get_auto_role(guild_id)
    cols = ", ".join(f"{k} = ?" for k in kwargs)
    vals = list(kwargs.values()) + [guild_id]
    conn.execute(f"UPDATE auto_role SET {cols} WHERE guild_id = ?", vals)
    conn.commit()


def create_private_voice(channel_id: int, creator_id: int, guild_id: int):
    conn = _get_connection()
    conn.execute(
        "INSERT OR IGNORE INTO private_voice (channel_id, creator_id, guild_id) VALUES (?, ?, ?)",
        (channel_id, creator_id, guild_id),
    )
    conn.commit()


def get_private_voice(channel_id: int) -> Optional[dict]:
    conn = _get_connection()
    row = conn.execute(
        "SELECT * FROM private_voice WHERE channel_id = ?", (channel_id,)
    ).fetchone()
    return dict(row) if row else None


def get_private_voice_by_creator(guild_id: int, creator_id: int) -> Optional[dict]:
    conn = _get_connection()
    row = conn.execute(
        "SELECT * FROM private_voice WHERE guild_id = ? AND creator_id = ?",
        (guild_id, creator_id),
    ).fetchone()
    return dict(row) if row else None


def delete_private_voice(channel_id: int):
    conn = _get_connection()
    conn.execute("DELETE FROM private_voice WHERE channel_id = ?", (channel_id,))
    conn.commit()


def get_automod_config(guild_id: int) -> Optional[dict]:
    conn = _get_connection()
    row = conn.execute("SELECT * FROM automod_config WHERE guild_id = ?", (guild_id,)).fetchone()
    return dict(row) if row else None


def create_automod_config(guild_id: int) -> dict:
    conn = _get_connection()
    conn.execute("INSERT OR IGNORE INTO automod_config (guild_id) VALUES (?)", (guild_id,))
    conn.commit()
    return get_automod_config(guild_id)


def set_automod_config(guild_id: int, **kwargs):
    conn = _get_connection()
    cols = ", ".join(f"{k} = ?" for k in kwargs)
    vals = list(kwargs.values()) + [guild_id]
    conn.execute(f"UPDATE automod_config SET {cols} WHERE guild_id = ?", vals)
    conn.commit()
