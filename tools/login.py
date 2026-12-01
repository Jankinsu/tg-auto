"""Explicitly authorize a personal Telegram session."""
import asyncio
from tg_auto.client import telegram_client

async def login():
    async with telegram_client(interactive=True) as client:
        me = await client.get_me()
        if me is None:
            raise RuntimeError("Telegram authorization failed")
        print(f"Login succeeded. Telegram user ID: {me.id}")

def main():
    asyncio.run(login())

if __name__ == "__main__":
    main()
