"""Generate and reconcile systemd user timer instances.

Task names and schedules are validated before modifying any unit.
Only units listed in the owned manifest, or the two legacy units, are removed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from tg_auto.task_config import load_tasks, parse_tasks

HOME = Path.home()
CONFIG = HOME / ".config/tg-auto"
UNITS = HOME / ".config/systemd/user"
STATE = HOME / ".local/state/tg-auto"
MANIFEST = STATE / "managed-timers.json"
LEGACY = {"token": "tg-auto", "ikuuu": "tg-auto-command"}
FAILURES = ["未签到过", "没有签到过", "没签到过", "未签过到", "没有签过到",
            "没签过到", "未成功", "不成功", "没有成功", "没成功", "尚未成功"]

def ctl(*args, check=True, capture=False):
    return subprocess.run(["systemctl", "--user", *args], check=check,
                          text=True, capture_output=capture)

def enabled(unit):
    result = ctl("is-enabled", unit, check=False, capture=True)
    return result.stdout.strip() in ("enabled", "enabled-runtime")

def write_atomic(path, content):
    if path.parent.is_symlink():
        raise RuntimeError(f"Refusing symlinked directory: {path.parent}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise RuntimeError(f"Refusing symlink: {path}")
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".tg-auto-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def legacy_schedule(unit, default):
    # Preserve simple daily local-time overrides. Reject complex expressions
    # rather than silently resetting the user's custom schedule.
    result = ctl("cat", unit + ".timer", check=False, capture=True)
    if result.returncode:
        return default, 300
    schedule, delay = default, 300
    calendars = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if line.startswith("OnCalendar="):
            value = line.split("=", 1)[1].strip()
            if not value:
                calendars.clear()
            else:
                calendars.append(value)
        elif line.startswith("RandomizedDelaySec="):
            value = line.split("=", 1)[1].strip()
            match = re.fullmatch(r"(\d+)\s*(min|s|sec)?", value)
            if not match:
                raise ValueError(f"{unit}: unsupported RandomizedDelaySec {value!r}")
            delay = int(match.group(1)) * (60 if match.group(2) == "min" else 1)
    if calendars:
        if len(calendars) != 1:
            raise ValueError(f"{unit}: multiple OnCalendar entries; migrate tasks.toml manually")
        match = re.fullmatch(r"\*-\*-\*\s+(\d{2}:\d{2})(?::00)?", calendars[0])
        if not match:
            raise ValueError(f"{unit}: custom OnCalendar {calendars[0]!r}; migrate tasks.toml manually")
        schedule = match.group(1)
    return schedule, delay

def migrate():
    from dotenv import dotenv_values
    target = CONFIG / "tasks.toml"
    if target.exists():
        return
    env = dotenv_values(CONFIG / "settings.env")
    tasks = {}
    for name, prefix in LEGACY.items():
        bot_key = "TG_AUTO_BOT_USERNAME" if name == "token" else "TG_AUTO_COMMAND_BOT_USERNAME"
        bot = (env.get(bot_key) or "").strip()
        active = enabled(prefix + ".timer")
        if not bot or bot.lstrip("@") == "example_bot":
            if active:
                raise RuntimeError(f"{prefix}.timer is enabled but {bot_key} is missing")
            continue
        schedule, delay = legacy_schedule(prefix, "09:10" if name == "token" else "09:20")
        cfg = dict(type="token" if name == "token" else "command", bot=bot,
                   enabled=active, schedule=schedule, random_delay_seconds=delay)
        if name == "ikuuu":
            cfg.update(command=env.get("TG_AUTO_CHECKIN_COMMAND") or "/checkin",
                       success_keywords=["成功"], already_keywords=["签到过", "签过到"],
                       failure_keywords=FAILURES, reward_pattern=r"(\d+(?:\.\d+)?\s*MB)")
        tasks[name] = cfg
    parse_tasks({"tasks": tasks})
    lines = ["# Migrated from settings.env. enabled controls automatic scheduling.", "[tasks]"]
    for name, cfg in tasks.items():
        lines += ["", f"[tasks.{name}]"]
        for key, value in cfg.items():
            lines.append(f"{key} = {json.dumps(value, ensure_ascii=False)}")
    write_atomic(target, "\n".join(lines) + "\n")
    print(f"Created {target}; previous timer enablement preserved.")

def owned_names():
    if not MANIFEST.exists():
        return set()
    data = json.loads(MANIFEST.read_text())
    if not isinstance(data, list) or any(not isinstance(n, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", n) for n in data):
        raise ValueError("Invalid managed timer manifest")
    return set(data)

def dropin(name):
    return UNITS / f"tg-auto@{name}.timer.d" / "50-tg-auto.conf"

def timer(name):
    return f"tg-auto@{name}.timer"

def service(name):
    return f"tg-auto@{name}.service"

def stop_instance(name):
    ctl("disable", "--now", timer(name))
    ctl("stop", service(name))

def remove_dropin(name):
    path = dropin(name)
    if path.is_symlink():
        raise RuntimeError(f"Refusing symlink: {path}")
    path.unlink(missing_ok=True)
    try:
        path.parent.rmdir()
    except OSError:
        pass

def retire_legacy():
    for prefix in LEGACY.values():
        t, s = prefix + ".timer", prefix + ".service"
        for unit in (t, s):
            path = UNITS / unit
            if path.is_symlink():
                raise RuntimeError(f"Refusing symlink: {path}")
        if (UNITS / t).exists():
            ctl("disable", "--now", t)
        if (UNITS / s).exists():
            ctl("stop", s)
        for unit in (t, s):
            path = UNITS / unit
            if path.exists():
                backup = STATE / "legacy-units" / unit
                if not backup.exists():
                    write_atomic(backup, path.read_text())
                path.unlink()
    ctl("daemon-reload")

def sync():
    tasks = load_tasks(CONFIG / "tasks.toml")
    for unit in ("tg-auto@.service", "tg-auto@.timer"):
        if not (UNITS / unit).is_file():
            raise RuntimeError("Run scripts/install.sh to install unit templates first")
    previous = owned_names()
    changed = set()
    # Record intended ownership before touching units so interrupted sync is recoverable.
    write_atomic(MANIFEST, json.dumps(sorted(previous | set(tasks))) + "\n")
    for name in sorted(previous - set(tasks)):
        stop_instance(name)
        remove_dropin(name)
    for name, task in tasks.items():
        path = dropin(name)
        content = ("[Timer]\nOnCalendar=\n"
                   f"OnCalendar=*-*-* {task.schedule}:00\n"
                   f"RandomizedDelaySec={task.random_delay_seconds}s\n")
        if not path.exists() or path.read_text() != content:
            write_atomic(path, content)
            changed.add(name)
    ctl("daemon-reload")
    # Ensure legacy schedules cannot fire in parallel with new instances.
    retire_legacy()
    for name, task in tasks.items():
        if task.enabled:
            was_active = ctl("is-active", timer(name), check=False, capture=True).returncode == 0
            ctl("enable", "--now", timer(name))
            if was_active and name in changed:
                ctl("restart", timer(name))
        else:
            ctl("disable", "--now", timer(name))
    write_atomic(MANIFEST, json.dumps(sorted(tasks)) + "\n")
    print("Task timers synchronized. Inspect with systemctl --user list-timers --all 'tg-auto*'")

def uninstall():
    for name in sorted(owned_names()):
        stop_instance(name)
        remove_dropin(name)
    retire_legacy()
    for unit in ("tg-auto@.service", "tg-auto@.timer"):
        path = UNITS / unit
        if path.is_symlink():
            raise RuntimeError(f"Refusing symlink: {path}")
        path.unlink(missing_ok=True)
    ctl("daemon-reload")
    MANIFEST.unlink(missing_ok=True)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["migrate", "sync", "uninstall"])
    args = parser.parse_args()
    os.umask(0o077)
    if os.getuid() == 0:
        parser.error("Run as the regular user")
    try:
        {"migrate": migrate, "sync": sync, "uninstall": uninstall}[args.action]()
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
