"""Shared client lifecycle for tasks and tools."""
from __future__ import annotations
import os
from contextlib import asynccontextmanager
from pathlib import Path
from telethon import TelegramClient
from tg_auto.config import load_config
from tg_auto.proxy import parse_proxy
from tg_auto.session import session_lock

@asynccontextmanager
async def telegram_client(*, interactive: bool = False):
    os.umask(0o077)
    cfg = load_config()
    proxy = parse_proxy(cfg.proxy_url)
    async with session_lock(cfg.session_path.parent):
        if not interactive and not Path(str(cfg.session_path) + ".session").is_file():
            raise RuntimeError("Telegram session missing. Run python -m tools.login interactively.")
        client = TelegramClient(str(cfg.session_path), cfg.api_id, cfg.api_hash,
                                proxy=proxy, connection_retries=1, timeout=10)
        try:
            if interactive:
                await client.start()
            else:
                await client.connect()
                if not await client.is_user_authorized():
                    raise RuntimeError("Telegram session is not authorized. Run python -m tools.login interactively.")
            yield client
        finally:
            await client.disconnect()

async def resolve_bot(client, username: str):
    entity = await client.get_entity(username)
    if not getattr(entity, "bot", False):
        raise ValueError("Target is not a Telegram bot")
    return entity
