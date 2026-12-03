#!/usr/bin/env bash
# One-time, narrowly scoped cleanup after successful v2 migration.
set -Eeuo pipefail
umask 077
cd "$HOME/apps/tg-auto"
exec .venv/bin/python - "$@" <<'PY'
import argparse
import os
import re
import stat
from pathlib import Path
from tg_auto.deploy import CONFIG, STATE, UNITS, owned_names, ctl, write_atomic
from tg_auto.task_config import load_tasks

parser = argparse.ArgumentParser(description="Preview or remove migrated v1 settings and backups")
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()
if os.getuid() == 0:
    parser.error("Run as the regular user")
for directory in (CONFIG, STATE, UNITS):
    if directory.is_symlink():
        parser.error(f"Refusing symlinked directory: {directory}")
tasks = load_tasks(CONFIG / "tasks.toml")
if not {"token", "ikuuu"}.issubset(tasks) or not {"token", "ikuuu"}.issubset(owned_names()):
    parser.error("Both migrated task instances must exist; verify v2 installation first")
legacy = ("tg-auto.service", "tg-auto.timer", "tg-auto-command.service", "tg-auto-command.timer")
# Check the manager is reachable before interpreting unit status.
ctl("list-units", "--no-pager", capture=True)
for unit in legacy:
    path = UNITS / unit
    if path.exists() or path.is_symlink():
        parser.error(f"Legacy unit still present: {path}; complete migration first")
    show = ctl("show", unit, "--property=LoadState,ActiveState,UnitFileState", check=False, capture=True)
    properties = dict(line.split("=", 1) for line in show.stdout.splitlines() if "=" in line)
    if properties.get("LoadState") != "not-found" or properties.get("ActiveState") != "inactive" or properties.get("UnitFileState", "") not in ("", "disabled"):
        parser.error(f"Legacy unit not confirmed absent/inactive: {unit}")
for name in ("token", "ikuuu"):
    if not tasks[name].enabled:
        parser.error(f"{name} is not enabled in tasks.toml; verify migration first")
    ctl("is-enabled", f"tg-auto@{name}.timer", capture=True)
    ctl("is-active", f"tg-auto@{name}.timer", capture=True)
env = CONFIG / "settings.env"
if env.is_symlink() or not env.is_file():
    parser.error("Expected regular settings.env")
original = env.read_bytes()
pattern = re.compile(rb"^[ \t]*(?:export[ \t]+)?(TG_AUTO_BOT_USERNAME|TG_AUTO_COMMAND_BOT_USERNAME|TG_AUTO_CHECKIN_COMMAND)[ \t]*=")
lines = original.splitlines(keepends=True)
# Require simple one-line assignments; refuse ambiguous multiline syntax.
keys = []
keep = []
for line in lines:
    match = pattern.match(line)
    if match:
        value = line[match.end():].strip()
        if not re.fullmatch(rb"""(?:["']?@?[A-Za-z0-9_/]+["']?)(?:[ \t]+\#.*)?""", value):
            parser.error("Unrecognized old assignment format; edit settings.env manually")
        keys.append(match.group(1).decode())
    else:
        keep.append(line)
new = b"".join(keep)
backup_dir = STATE / "legacy-units"
if backup_dir.is_symlink():
    parser.error("Refusing symlinked legacy-units")
paths = []
for unit in legacy:
    p = backup_dir / unit
    if p.exists() or p.is_symlink():
        paths.append(p)
    paths.extend(sorted(UNITS.glob(unit + ".backup.*")))
for p in paths:
    if p.is_symlink() or not stat.S_ISREG(p.lstat().st_mode):
        parser.error(f"Refusing nonregular backup: {p}")
print("Obsolete settings:", ", ".join(keys) or "(none)")
for p in paths:
    print("Legacy backup:", p)
if not args.apply:
    print("Preview only. Use --apply to remove the listed legacy items.")
    raise SystemExit(0)
if new != original:
    # Decode before editing; preserve every other setting and line ending.
    write_atomic(env, new.decode("utf-8"))
for p in paths:
    p.unlink()
if backup_dir.is_dir():
    try:
        backup_dir.rmdir()
    except OSError:
        print("Preserved nonempty legacy-units directory")
print("Legacy cleanup complete. Current task configuration and services unchanged.")
PY
