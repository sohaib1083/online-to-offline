from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from pm_env.judges.judge import Judge
from pm_env.schemas.required_hardware import RequiredHardware


class TaskCreationConfig(BaseModel):
    random_seed: int


@dataclass(kw_only=True)
class Task:
    id: str
    steps: list["Step"]
    tools: list[str] | None
    """Set to None to use all available tools."""

    required_hardware: RequiredHardware = "cpu"
    """Hardware requirement for this task. Defaults to CPU."""

    pre_hook: Callable[["Task"], dict[str, Any]] | None = None
    """A function to be called before the task is executed.

    The hook receives the task it is defined on.

    The return value gets added to the transcript's metadata field.
    """


@dataclass(frozen=True, kw_only=True)
class Step:
    instructions: str
    judge: Judge
