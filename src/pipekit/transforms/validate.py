from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator

from pipekit.base import Row, RunContext, StepParams, Transform, TransformResult
from pipekit.registry import register
from pipekit.utils import hashable

ERRORS_COLUMN = "_errors"


class Bounds(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min: float | None = None
    max: float | None = None

    @model_validator(mode="after")
    def _ordered(self) -> "Bounds":
        if self.min is None and self.max is None:
            raise ValueError("give min, max or both")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError(f"min ({self.min}) is greater than max ({self.max})")
        return self


@register("transform", "validate")
class Validate(Transform):
    """Check rows against rules; failing rows are removed and written to a rejects CSV.

    Rules: required (column must be present), not_null, unique (a column, or a list
    of columns for a composite key) and ranges ({column: {min, max}}, inclusive).
    Each rejected row gets an ``_errors`` column describing every rule it broke.
    """

    class Params(StepParams):
        required: list[str] = []
        not_null: list[str] = []
        unique: list[str | list[str]] = []
        ranges: dict[str, Bounds] = {}
        rejects: str | None = "rejects.csv"

    def rejects_path(self) -> str | None:
        return self.params.rejects

    def apply(self, rows: list[Row], ctx: RunContext) -> TransformResult:
        p = self.params
        unique_keys = [[u] if isinstance(u, str) else list(u) for u in p.unique]
        seen: list[set] = [set() for _ in unique_keys]
        good: list[Row] = []
        bad: list[Row] = []

        for row in rows:
            errors = self._row_errors(row)
            # Uniqueness is only claimed by rows that pass every other rule, so a bad
            # row can't push a later good row with the same key into the rejects.
            if not errors:
                keys = [tuple(hashable(row.get(c)) for c in cols) for cols in unique_keys]
                for cols, key, s in zip(unique_keys, keys, seen):
                    if key in s:
                        errors.append(f"duplicate value for unique {'+'.join(cols)}: {_fmt(key)}")
                if not errors:
                    for key, s in zip(keys, seen):
                        s.add(key)
            if errors:
                bad.append({**row, ERRORS_COLUMN: "; ".join(errors)})
            else:
                good.append(row)
        return TransformResult(good, bad)

    def _row_errors(self, row: Row) -> list[str]:
        p = self.params
        errors = [f"missing required column {c}" for c in p.required if c not in row]
        errors += [f"{c} is null" for c in p.not_null if row.get(c) is None]
        for col, bounds in p.ranges.items():
            value = row.get(col)
            if value is None:
                continue
            number = _as_number(value)
            if number is None:
                errors.append(f"{col}={value!r} is not a number")
            elif bounds.min is not None and number < bounds.min:
                errors.append(f"{col}={value!r} is below min {_num(bounds.min)}")
            elif bounds.max is not None and number > bounds.max:
                errors.append(f"{col}={value!r} is above max {_num(bounds.max)}")
        return errors


def _as_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    try:
        return float(str(value))
    except ValueError:
        return None


def _num(x: float) -> str:
    return str(int(x)) if x.is_integer() else str(x)


def _fmt(key: tuple) -> str:
    return repr(key[0]) if len(key) == 1 else repr(key)
