"""Core types shared by every step: rows, params, run context and base classes."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar, Iterable

from pydantic import BaseModel, ConfigDict

Row = dict[str, Any]


class PipelineError(Exception):
    """Raised when a pipeline cannot be loaded or a step fails at run time."""


class StepParams(BaseModel):
    """Base class for step parameters. Unknown keys are rejected to catch typos."""

    model_config = ConfigDict(extra="forbid")


@dataclass
class RunContext:
    """Information available to every step while a pipeline runs."""

    base_dir: Path = field(default_factory=Path.cwd)

    def resolve(self, path: str | Path) -> Path:
        """Resolve a path from the config relative to the pipeline file's folder."""
        p = Path(path)
        return p if p.is_absolute() else (self.base_dir / p)


@dataclass
class TransformResult:
    rows: list[Row]
    rejected: list[Row] = field(default_factory=list)


class _Step:
    """Common behaviour: each step declares a ``Params`` model and receives an instance."""

    type_name: ClassVar[str] = ""
    Params: ClassVar[type[StepParams]] = StepParams

    def __init__(self, params: StepParams):
        self.params = params


class Source(_Step):
    def read(self, ctx: RunContext) -> list[Row]:
        raise NotImplementedError


class Transform(_Step):
    def apply(self, rows: list[Row], ctx: RunContext) -> TransformResult:
        raise NotImplementedError

    def rejects_path(self) -> str | None:
        """Where rejected rows go, if this step can reject rows."""
        return None


class Sink(_Step):
    def write(self, rows: Iterable[Row], ctx: RunContext) -> int:
        """Write rows and return how many were written."""
        raise NotImplementedError
