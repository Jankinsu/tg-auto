"""Generate and reconcile systemd user timer instances.

Task names and schedules are validated before modifying any unit.
Only task instances listed in the owned manifest are removed.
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

from tg_auto.task_config import load_tasks

HOME = Path.home()
CONFIG = HOME / ".config/tg-auto"
UNITS = HOME / ".config/systemd/user"
STATE = HOME / ".local/state/tg-auto"
MANIFEST = STATE / "managed-timers.json"

def ctl(*args, check=True, capture=False):
    return subprocess.run(["systemctl", "--user", *args], check=check,
                          text=True, capture_output=capture)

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
    for unit in ("tg-auto@.service", "tg-auto@.timer"):
        path = UNITS / unit
        if path.is_symlink():
            raise RuntimeError(f"Refusing symlink: {path}")
        path.unlink(missing_ok=True)
    ctl("daemon-reload")
    MANIFEST.unlink(missing_ok=True)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["sync", "uninstall"])
    args = parser.parse_args()
    os.umask(0o077)
    if os.getuid() == 0:
        parser.error("Run as the regular user")
    try:
        {"sync": sync, "uninstall": uninstall}[args.action]()
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
