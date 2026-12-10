from __future__ import annotations

from typing import Literal

from pydantic import Field

from pipekit.base import Row, RunContext, StepParams, Transform, TransformResult
from pipekit.registry import register
from pipekit.utils import hashable


@register("transform", "dedupe")
class Dedupe(Transform):
    """Remove rows that repeat the same values in the key columns. Keeps the first by default."""

    class Params(StepParams):
        keys: list[str] = Field(min_length=1)
        keep: Literal["first", "last"] = "first"

    def apply(self, rows: list[Row], ctx: RunContext) -> TransformResult:
        keys = self.params.keys
        ordered = rows if self.params.keep == "first" else list(reversed(rows))
        seen: set = set()
        out = []
        for row in ordered:
            key = tuple(hashable(row.get(k)) for k in keys)
            if key in seen:
                continue
            seen.add(key)
            out.append(row)
        if self.params.keep == "last":
            out.reverse()
        return TransformResult(out)
