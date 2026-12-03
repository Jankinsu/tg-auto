#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
usage() {
  echo 'Usage: bash scripts/install.sh'
  echo 'Installs dependencies and systemd user units; preserves local config and session.'
  echo 'Timers follow enabled in tasks.toml.'
}
for arg in "$@"; do
  case "$arg" in
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done
[[ $(id -u) -ne 0 ]] || { echo 'Run as your regular user, not sudo/root.' >&2; exit 1; }
for cmd in git python3 systemctl; do
  command -v "$cmd" >/dev/null || { echo "Missing $cmd; install git python3 python3-venv first." >&2; exit 1; }
done

python3 -c 'import tomllib' || { echo "Python 3.11+ required." >&2; exit 1; }
repo="$HOME/apps/tg-auto"
config="$HOME/.config/tg-auto"
state="$HOME/.local/state/tg-auto"
units="$HOME/.config/systemd/user"
[[ -f "$repo/requirements.txt" && -f "$repo/tools/login.py" && -f "$repo/systemd/tg-auto@.service" ]] || {
  echo "Clone https://github.com/Jankinsu/tg-auto to $repo first." >&2; exit 1;
}
for dir in "$repo" "$config" "$state" "$units"; do
  [[ ! -L "$dir" ]] || { echo "Refusing symlinked directory: $dir" >&2; exit 1; }
done
mkdir -p "$config" "$state" "$units"
# Direct upgrades from v1 require the historical v2 migration first.
for unit in tg-auto.service tg-auto.timer tg-auto-command.service tg-auto-command.timer; do
  if [[ -e "$units/$unit" || -L "$units/$unit" ]]; then
    echo "Legacy unit $unit remains. Complete v1 migration before installing this version." >&2
    exit 1
  fi
done
chmod 700 "$config" "$state"
if [[ ! -e "$config/settings.env" ]]; then
  cp "$repo/config/settings.env.example" "$config/settings.env"
  echo 'Created local settings.env; edit proxy if required.'
fi
[[ ! -L "$config/settings.env" ]] || { echo 'settings.env cannot be a symlink.' >&2; exit 1; }
chmod 600 "$config/settings.env"
if [[ ! -e "$config/tasks.toml" && ! -L "$config/tasks.toml" ]]; then
  if grep -Eq "^[[:space:]]*(export[[:space:]]+)?TG_AUTO_(BOT_USERNAME|COMMAND_BOT_USERNAME|CHECKIN_COMMAND)[[:space:]]*=" "$config/settings.env"; then
    echo "Legacy task settings detected. Complete v1 migration before installing this version." >&2
    exit 1
  fi
  printf '[tasks]\n' > "$config/tasks.toml"
  echo 'Created empty tasks.toml; see config/tasks.toml.example to add tasks.'
fi
[[ -f "$config/tasks.toml" && ! -L "$config/tasks.toml" ]] || { echo "Invalid tasks.toml" >&2; exit 1; }
chmod 600 "$config/tasks.toml"
for name in api_id api_hash; do
  path="$config/$name"
  [[ ! -L "$path" ]] || { echo "Refusing symlinked credential $path" >&2; exit 1; }
  if [[ ! -e "$path" ]]; then
    [[ -t 0 ]] || { echo "Missing $path; run installer interactively." >&2; exit 1; }
    if [[ "$name" == api_id ]]; then
      read -r -p 'Telegram API ID: ' value
      [[ "$value" =~ ^[0-9]+$ ]] || { echo 'API ID must be digits.' >&2; exit 1; }
    else
      read -r -s -p 'Telegram API hash (hidden): ' value
      printf '\n'
      [[ "$value" =~ ^[a-fA-F0-9]{32}$ ]] || { echo 'API hash should be 32 hex characters.' >&2; exit 1; }
    fi
    printf '%s\n' "$value" > "$path"
    unset value
  fi
  chmod 600 "$path"
done
if [[ ! -x "$repo/.venv/bin/python" ]]; then
  if ! python3 -m venv "$repo/.venv"; then
    echo 'Python venv failed. Debian 13: sudo apt install python3.13-venv; rerun installer.' >&2
    exit 1
  fi
fi
"$repo/.venv/bin/python" -m pip install -r "$repo/requirements.txt"
if [[ ! -f "$state/tg_auto.session" ]]; then
  [[ -t 0 ]] || { echo 'Run .venv/bin/python -m tools.login interactively first, then rerun.' >&2; exit 1; }
  echo 'Authorizing Telegram session interactively...'
  (cd "$repo" && "$repo/.venv/bin/python" -m tools.login)
fi
[[ -f "$state/tg_auto.session" ]] || { echo 'No session created.' >&2; exit 1; }
chmod 600 "$state/tg_auto.session"

cd "$repo"
# Validate task configuration before installing unit templates.
"$repo/.venv/bin/python" -m tg_auto.runner --list
for unit in tg-auto@.service tg-auto@.timer; do
  src="$repo/systemd/$unit"
  dst="$units/$unit"
  [[ ! -L "$dst" ]] || { echo "Refusing symlinked unit $dst" >&2; exit 1; }
  if [[ -f "$dst" ]] && ! cmp -s "$src" "$dst"; then
    backup=$(mktemp "$dst.backup.XXXXXXXX")
    cp -p "$dst" "$backup"
  fi
  cp "$src" "$dst"
done
"$repo/.venv/bin/python" -m tg_auto.deploy sync
echo 'Installed v2. Existing API credentials, settings and session preserved.'
echo "Task configuration: $config/tasks.toml"
