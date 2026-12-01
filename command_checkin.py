"""Legacy CLI; prefer -m tg_auto.runner ikuuu."""
import argparse
import asyncio
import re
import sys
from dataclasses import replace
from tg_auto.task_config import load_tasks
from tg_auto.runner import execute

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bot")
    parser.add_argument("--command")
    args = parser.parse_args()
    try:
        task = load_tasks()["ikuuu"]
        if args.bot:
            task = replace(task, bot="@" + args.bot.lstrip("@"))
        if args.command:
            if not re.fullmatch(r"/[A-Za-z0-9_]+", args.command):
                parser.error("Expected one slash command")
            task = replace(task, command=args.command)
        return asyncio.run(execute(task))
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
