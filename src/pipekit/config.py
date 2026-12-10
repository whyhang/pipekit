"""Pydantic models for pipeline YAML files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from pipekit import registry
from pipekit.base import PipelineError, StepParams


class ComponentConfig(BaseModel):
    """One source, transform or sink entry: a ``type`` plus that step's parameters."""

    model_config = ConfigDict(extra="allow")

    type: str
    name: str | None = None

    @property
    def raw_params(self) -> dict[str, Any]:
        return dict(self.model_extra or {})

    def parse_params(self, kind: registry.Kind) -> StepParams:
        cls = registry.get(kind, self.type)
        return cls.Params.model_validate(self.raw_params)


class PipelineConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = "pipeline"
    source: ComponentConfig
    steps: list[ComponentConfig] = Field(default_factory=list)
    sink: ComponentConfig
    summary: str | None = "run_summary.json"

    @model_validator(mode="after")
    def _check_steps(self) -> "PipelineConfig":
        errors: list[str] = []
        checks: list[tuple[str, registry.Kind, ComponentConfig]] = [("source", "source", self.source)]
        checks += [(f"steps[{i}]", "transform", s) for i, s in enumerate(self.steps)]
        checks.append(("sink", "sink", self.sink))
        for where, kind, comp in checks:
            try:
                comp.parse_params(kind)
            except PipelineError as exc:
                errors.append(f"{where}: {exc}")
            except ValidationError as exc:
                for err in exc.errors():
                    loc = ".".join(str(p) for p in err["loc"]) or "(params)"
                    errors.append(f"{where} ({comp.type}) {loc}: {err['msg']}")
        if errors:
            raise ValueError("invalid step configuration:\n  " + "\n  ".join(errors))
        return self


def load_config(path: str | Path) -> PipelineConfig:
    """Read and validate a pipeline YAML file. Raises PipelineError with a readable message."""
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise PipelineError(f"cannot read {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise PipelineError(f"invalid YAML in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise PipelineError(f"{path}: expected a mapping at the top level")
    try:
        return PipelineConfig.model_validate(data)
    except ValidationError as exc:
        raise PipelineError(f"{path}: {_format_validation_error(exc)}") from exc


def _format_validation_error(exc: ValidationError) -> str:
    lines = []
    for err in exc.errors():
        loc = ".".join(str(p) for p in err["loc"])
        msg = err["msg"].removeprefix("Value error, ")
        lines.append(f"{loc}: {msg}" if loc else msg)
    return "\n".join(lines)
