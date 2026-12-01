"""One execution entry point for manual and scheduled tasks."""
from __future__ import annotations
import argparse
import asyncio
import sys
from tg_auto.task_config import load_tasks
from tg_auto.result import Status
from tg_auto.tasks import command, token

HANDLERS = {"command": command.run, "token": token.run}

async def execute(task, *, preview=False) -> int:
    from tg_auto.client import telegram_client, resolve_bot
    async with telegram_client() as client:
        entity = await resolve_bot(client, task.bot)
        result = await HANDLERS[task.type](client, entity, task, preview=preview)
    print(f"[{task.name}] {result.status.value}: {result.detail}", flush=True)
    return 1 if result.status is Status.FAILED else 0

def main() -> int:
    parser = argparse.ArgumentParser(description="Run configured Telegram tasks")
    parser.add_argument("task", nargs="?")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--preview", action="store_true", help="Navigate only or do not send command")
    args = parser.parse_args()
    try:
        tasks = load_tasks()
        if args.list:
            for task in tasks.values():
                print(f"{task.name}: {task.type} {task.bot} {task.schedule} enabled={task.enabled}")
            return 0
        if not args.task or args.task not in tasks:
            parser.error("Specify a configured task name (see --list)")
        return asyncio.run(execute(tasks[args.task], preview=args.preview))
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
