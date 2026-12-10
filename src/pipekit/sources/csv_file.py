from __future__ import annotations

import csv

from pipekit.base import PipelineError, Row, RunContext, Source, StepParams
from pipekit.registry import register


@register("source", "csv")
class CsvSource(Source):
    """Read rows from a CSV file with a header line. All values are strings."""

    class Params(StepParams):
        path: str
        delimiter: str = ","
        encoding: str = "utf-8"
        empty_as_null: bool = True

    def read(self, ctx: RunContext) -> list[Row]:
        p = self.params
        path = ctx.resolve(p.path)
        try:
            with path.open(newline="", encoding=p.encoding) as f:
                reader = csv.DictReader(f, delimiter=p.delimiter)
                if reader.fieldnames is None:
                    return []
                rows = []
                for line_rows in reader:
                    row = {k: v for k, v in line_rows.items() if k is not None}
                    if p.empty_as_null:
                        row = {k: (None if v == "" else v) for k, v in row.items()}
                    rows.append(row)
                return rows
        except OSError as exc:
            raise PipelineError(f"cannot read CSV {path}: {exc}") from exc
