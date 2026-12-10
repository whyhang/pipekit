from __future__ import annotations

from pydantic import field_validator

from pipekit.base import Row, RunContext, StepParams, Transform, TransformResult
from pipekit.expr import Expression
from pipekit.registry import register


@register("transform", "filter")
class Filter(Transform):
    """Keep rows where an expression is true, e.g. ``age >= 18 and country == "NZ"``."""

    class Params(StepParams):
        expr: str

        @field_validator("expr")
        @classmethod
        def _compiles(cls, v: str) -> str:
            Expression(v)  # raises on bad syntax so `pipekit validate` catches it
            return v

    def apply(self, rows: list[Row], ctx: RunContext) -> TransformResult:
        expression = Expression(self.params.expr)
        return TransformResult([r for r in rows if expression.matches(r)])
