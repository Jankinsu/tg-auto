"""Read-only inspection of recent bot buttons."""
import argparse
import asyncio
from tg_auto.client import telegram_client, resolve_bot
from tg_auto.task_config import load_tasks

async def inspect(bot, count):
    async with telegram_client() as client:
        entity = await resolve_bot(client, bot)
        messages = await client.get_messages(entity, limit=count)
        for msg in messages:
            if not msg.out and msg.buttons:
                print(f"Message ID: {msg.id} | Date (UTC): {msg.date.isoformat()}")
                for i, row in enumerate(msg.buttons, 1):
                    for j, button in enumerate(row, 1):
                        kind = "callback" if button.data is not None else "url" if button.url else "other"
                        print(f"  [{i},{j}] {kind}: {button.text!r}")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bot")
    parser.add_argument("--task", default="token")
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    if not 1 <= args.limit <= 50:
        parser.error("--limit must be between 1 and 50")
    bot = args.bot or load_tasks()[args.task].bot
    asyncio.run(inspect(bot, args.limit))

if __name__ == "__main__":
    main()
