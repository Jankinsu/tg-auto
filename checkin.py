"""Legacy CLI for the original token task; prefer -m tg_auto.runner token."""
import argparse
import asyncio
import sys
from dataclasses import replace
from tg_auto.task_config import load_tasks
from tg_auto.runner import execute

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bot")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--navigate-only", action="store_true")
    mode.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    try:
        task = load_tasks()["token"]
        if args.bot:
            task = replace(task, bot="@" + args.bot.lstrip("@"))
        return asyncio.run(execute(task, preview=args.navigate_only))
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
