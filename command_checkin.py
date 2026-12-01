"""Send one configured check-in command and verify the bot response."""
from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys

from dotenv import dotenv_values
from telethon import TelegramClient

from login import parse_proxy
from tg_auto.config import CONFIG_DIR, load_config

REWARD = re.compile(r"(\d+(?:\.\d+)?)\s*MB", re.IGNORECASE)


async def checkin(bot_name: str, command: str) -> None:
    os.umask(0o077)
    cfg = load_config()
    client = TelegramClient(str(cfg.session_path), cfg.api_id, cfg.api_hash,
                            proxy=parse_proxy(cfg.proxy_url))
    await client.connect()
    try:
        if not await client.is_user_authorized():
            raise RuntimeError("Telegram session is not authorized. Run login.py.")
        entity = await client.get_entity(bot_name)
        if not getattr(entity, "bot", False):
            raise ValueError("Target is not a Telegram bot")
        async with client.conversation(entity, timeout=20) as conversation:
            sent = await conversation.send_message(command)
            reply = await conversation.get_response(sent)
            reply_text = (reply.raw_text or "").strip()
            print(f"Bot reply: {reply_text!r}", flush=True)
            if any(word in reply_text for word in ("未签到过", "没有签到过", "没签到过", "未签过到", "没有签过到", "没签过到", "未成功", "不成功", "没有成功", "没成功", "尚未成功")):
                raise RuntimeError("Bot reply indicates check-in was not verified; no retry attempted")
            if "签到过" in reply_text or "签过到" in reply_text:
                print("Already checked in today.", flush=True)
                return
            if "成功" in reply_text:
                match = REWARD.search(reply_text)
                print(f"Check-in verified: {match.group(1)} MB" if match else "Check-in verified.", flush=True)
                return
            raise RuntimeError("Unknown bot reply; no retry attempted")
    finally:
        await client.disconnect()


def main() -> None:
    parser = argparse.ArgumentParser(description="Command-based Telegram check-in")
    parser.add_argument("--bot")
    parser.add_argument("--command")
    args = parser.parse_args()
    settings = dotenv_values(CONFIG_DIR / "settings.env")
    bot = (args.bot or os.environ.get("TG_AUTO_COMMAND_BOT_USERNAME")
           or settings.get("TG_AUTO_COMMAND_BOT_USERNAME") or "").strip()
    command = (args.command or os.environ.get("TG_AUTO_CHECKIN_COMMAND")
               or settings.get("TG_AUTO_CHECKIN_COMMAND") or "/checkin").strip()
    if not re.fullmatch(r"@?[A-Za-z0-9_]+", bot) or bot.lstrip("@") == "example_bot":
        parser.error("Set TG_AUTO_COMMAND_BOT_USERNAME or --bot")
    if not re.fullmatch(r"/[A-Za-z0-9_]+", command):
        parser.error("Expected a single slash command")
    try:
        asyncio.run(checkin("@" + bot.lstrip("@"), command))
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
