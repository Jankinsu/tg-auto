"""Validated task definitions (Python 3.11+ standard TOML parser)."""
from __future__ import annotations
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class Task:
    name: str
    type: str
    bot: str
    enabled: bool = False
    schedule: str = "09:10"
    random_delay_seconds: int = 300
    command: str = "/checkin"
    success_keywords: tuple[str, ...] = ()
    already_keywords: tuple[str, ...] = ()
    failure_keywords: tuple[str, ...] = ()
    reward_pattern: str = ""
    reply_timeout: int = 20

def parse_tasks(data: dict) -> dict[str, Task]:
    if set(data) != {"tasks"} or not isinstance(data["tasks"], dict):
        raise ValueError("Expected [tasks.NAME] tables")
    result = {}
    for name, cfg in data["tasks"].items():
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", name) or not isinstance(cfg, dict):
            raise ValueError(f"Invalid task name or table: {name}")
        allowed = {"type", "bot", "enabled", "schedule", "random_delay_seconds", "command",
                   "success_keywords", "already_keywords", "failure_keywords", "reward_pattern", "reply_timeout"}
        if set(cfg) - allowed:
            raise ValueError(f"{name}: unknown fields {sorted(set(cfg) - allowed)}")
        cfg = dict(cfg)
        if cfg.get("type") not in ("token", "command"):
            raise ValueError(f"{name}: unsupported task type")
        bot = cfg.get("bot")
        if not isinstance(bot, str) or not re.fullmatch(r"@?[A-Za-z0-9_]+", bot) or bot.lstrip("@") == "example_bot":
            raise ValueError(f"{name}: invalid bot username")
        cfg["bot"] = "@" + bot.lstrip("@")
        if type(cfg.get("enabled", False)) is not bool:
            raise ValueError(f"{name}: enabled must be a boolean")
        schedule = cfg.get("schedule", "09:10")
        if not isinstance(schedule, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", schedule):
            raise ValueError(f"{name}: schedule must be HH:MM")
        delay = cfg.get("random_delay_seconds", 300)
        if type(delay) is not int or not 0 <= delay <= 3600:
            raise ValueError(f"{name}: random_delay_seconds must be 0..3600")
        timeout = cfg.get("reply_timeout", 20)
        if type(timeout) is not int or not 1 <= timeout <= 60:
            raise ValueError(f"{name}: reply_timeout must be 1..60")
        for key in ("success_keywords", "already_keywords", "failure_keywords"):
            words = cfg.get(key, [])
            if not isinstance(words, list) or any(not isinstance(w, str) or not w.strip() for w in words):
                raise ValueError(f"{name}: {key} must be a list of nonempty strings")
            cfg[key] = tuple(words)
        command = cfg.get("command", "/checkin")
        if not isinstance(command, str) or not re.fullmatch(r"/[A-Za-z0-9_]+", command):
            raise ValueError(f"{name}: expected one slash command")
        if cfg["type"] == "command" and not cfg["success_keywords"]:
            raise ValueError(f"{name}: success_keywords required for command tasks")
        pattern = cfg.get("reward_pattern", "")
        if not isinstance(pattern, str) or (pattern and re.compile(pattern).groups < 1):
            raise ValueError(f"{name}: reward_pattern must have a capture group")
        result[name] = Task(name=name, **cfg)
    return result

def load_tasks(path: Path | None = None) -> dict[str, Task]:
    path = path or Path.home() / ".config/tg-auto/tasks.toml"
    with path.open("rb") as stream:
        return parse_tasks(tomllib.load(stream))
