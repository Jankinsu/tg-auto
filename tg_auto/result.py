"""Common task outcome and optional detail."""
from dataclasses import dataclass
from enum import Enum

class Status(str, Enum):
    SUCCESS = "success"
    ALREADY_DONE = "already_done"
    PREVIEW = "preview"
    FAILED = "failed"

@dataclass(frozen=True)
class TaskResult:
    status: Status
    detail: str = ""
