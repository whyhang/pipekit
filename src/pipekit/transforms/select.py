from __future__ import annotations

from pipekit.base import PipelineError, Row, RunContext, StepParams, Transform, TransformResult
from pipekit.registry import register
from pipekit.utils import column_order


@register("transform", "select")
class Select(Transform):
    """Keep only the listed columns (in that order) and/or rename columns."""

    class Params(StepParams):
        columns: list[str] | None = None
        rename: dict[str, str] = {}

    def apply(self, rows: list[Row], ctx: RunContext) -> TransformResult:
        p = self.params
        known = set(column_order(rows))
        if rows:
            wanted = list(p.columns or []) + [c for c in p.rename if not p.columns or c in p.columns]
            missing = [c for c in wanted if c not in known]
            if missing:
                raise PipelineError(f"select: unknown column(s) {missing}; have {sorted(known)}")
        out = []
        for row in rows:
            if p.columns is not None:
                row = {c: row.get(c) for c in p.columns}
            if p.rename:
                row = {p.rename.get(k, k): v for k, v in row.items()}
            out.append(row)
        return TransformResult(out)
