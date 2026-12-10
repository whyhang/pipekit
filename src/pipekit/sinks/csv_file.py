from __future__ import annotations

import csv
from typing import Iterable

from pipekit.base import PipelineError, Row, RunContext, Sink, StepParams
from pipekit.registry import register
from pipekit.utils import column_order, to_text


@register("sink", "csv")
class CsvSink(Sink):
    """Write rows to a CSV file (overwrites it). Columns appear in first-seen order."""

    class Params(StepParams):
        path: str
        delimiter: str = ","
        encoding: str = "utf-8"

    def write(self, rows: Iterable[Row], ctx: RunContext) -> int:
        p = self.params
        path = ctx.resolve(p.path)
        rows = list(rows)
        try:
            write_csv(path, rows, delimiter=p.delimiter, encoding=p.encoding)
        except OSError as exc:
            raise PipelineError(f"cannot write CSV {path}: {exc}") from exc
        return len(rows)


def write_csv(path, rows: list[Row], delimiter: str = ",", encoding: str = "utf-8") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = column_order(rows)
    with path.open("w", newline="", encoding=encoding) as f:
        writer = csv.DictWriter(f, fieldnames=columns, delimiter=delimiter)
        if columns:
            writer.writeheader()
        for row in rows:
            writer.writerow({k: to_text(row.get(k)) for k in columns})
