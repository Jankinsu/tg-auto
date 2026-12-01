#!/usr/bin/env bash
set -Eeuo pipefail
cd "$HOME/apps/tg-auto"
exec .venv/bin/python -m tg_auto.deploy sync
