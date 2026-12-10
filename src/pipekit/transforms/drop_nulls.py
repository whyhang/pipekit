from __future__ import annotations

from pipekit.base import Row, RunContext, StepParams, Transform, TransformResult
from pipekit.registry import register


@register("transform", "drop_nulls")
class DropNulls(Transform):
    """Drop rows that have a null (None or missing) value in any of the given columns.

    With no columns listed, every column is checked.
    """

    class Params(StepParams):
        columns: list[str] | None = None

    def apply(self, rows: list[Row], ctx: RunContext) -> TransformResult:
        cols = self.params.columns
        if cols is None:
            return TransformResult([r for r in rows if all(v is not None for v in r.values())])
        return TransformResult([r for r in rows if all(r.get(c) is not None for c in cols)])
