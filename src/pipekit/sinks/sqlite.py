from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from typing import Any, Iterable, Literal

from pipekit.base import PipelineError, Row, RunContext, Sink, StepParams
from pipekit.registry import register
from pipekit.utils import column_order


@register("sink", "sqlite")
class SqliteSink(Sink):
    """Write rows to a SQLite table. mode=replace drops and recreates it; append adds rows."""

    class Params(StepParams):
        path: str
        table: str
        mode: Literal["replace", "append"] = "replace"

    def write(self, rows: Iterable[Row], ctx: RunContext) -> int:
        p = self.params
        path = ctx.resolve(p.path)
        rows = list(rows)
        columns = column_order(rows)
        table = _quote(p.table)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            conn = sqlite3.connect(path)
        except sqlite3.Error as exc:
            raise PipelineError(f"cannot open SQLite database {path}: {exc}") from exc
        try:
            with conn:
                if p.mode == "replace":
                    conn.execute(f"DROP TABLE IF EXISTS {table}")
                if not columns:
                    return 0
                col_defs = ", ".join(f"{_quote(c)} {_sql_type(rows, c)}" for c in columns)
                conn.execute(f"CREATE TABLE IF NOT EXISTS {table} ({col_defs})")
                col_list = ", ".join(_quote(c) for c in columns)
                marks = ", ".join("?" for _ in columns)
                conn.executemany(
                    f"INSERT INTO {table} ({col_list}) VALUES ({marks})",
                    ([_to_sql(row.get(c)) for c in columns] for row in rows),
                )
        except sqlite3.Error as exc:
            raise PipelineError(f"SQLite error writing {path} table {p.table!r}: {exc}") from exc
        finally:
            conn.close()
        return len(rows)


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _sql_type(rows: list[Row], column: str) -> str:
    types = {type(r.get(column)) for r in rows if r.get(column) is not None}
    if not types:
        return "TEXT"
    if types <= {bool, int}:
        return "INTEGER"
    if types <= {bool, int, float}:
        return "REAL"
    return "TEXT"


def _to_sql(value: Any) -> Any:
    if value is None or isinstance(value, (int, float, str, bytes)):
        return value
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (dict, list)):
        return json.dumps(value)
    return str(value)
