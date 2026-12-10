from __future__ import annotations

from datetime import date, datetime
from typing import Any, Callable, Literal

from pipekit.base import PipelineError, Row, RunContext, StepParams, Transform, TransformResult
from pipekit.registry import register

TypeName = Literal["int", "float", "str", "bool", "date", "datetime"]

_TRUE = {"true", "t", "yes", "y", "1"}
_FALSE = {"false", "f", "no", "n", "0"}


def _to_int(v: Any) -> int:
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, float):
        if not v.is_integer():
            raise ValueError(f"{v!r} is not a whole number")
        return int(v)
    s = str(v).strip()
    try:
        return int(s)
    except ValueError:
        f = float(s)
        if not f.is_integer():
            raise ValueError(f"{v!r} is not a whole number") from None
        return int(f)


def _to_bool(v: Any) -> bool:
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in _TRUE:
        return True
    if s in _FALSE:
        return False
    raise ValueError(f"{v!r} is not a boolean")


def _to_date(v: Any) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v).strip())


def _to_datetime(v: Any) -> datetime:
    if isinstance(v, datetime):
        return v
    return datetime.fromisoformat(str(v).strip())


CASTERS: dict[str, Callable[[Any], Any]] = {
    "int": _to_int,
    "float": lambda v: float(str(v).strip()) if not isinstance(v, (int, float)) else float(v),
    "str": str,
    "bool": _to_bool,
    "date": _to_date,
    "datetime": _to_datetime,
}


@register("transform", "cast")
class Cast(Transform):
    """Convert column values to int, float, str, bool, date or datetime.

    Empty strings and None become None. on_error: fail (default) stops the run,
    null sets the value to None.
    """

    class Params(StepParams):
        types: dict[str, TypeName]
        on_error: Literal["fail", "null"] = "fail"

    def apply(self, rows: list[Row], ctx: RunContext) -> TransformResult:
        p = self.params
        out = []
        for i, row in enumerate(rows):
            row = dict(row)
            for col, type_name in p.types.items():
                if col not in row:
                    continue
                value = row[col]
                if value is None or (isinstance(value, str) and value.strip() == ""):
                    row[col] = None
                    continue
                try:
                    row[col] = CASTERS[type_name](value)
                except (ValueError, TypeError) as exc:
                    if p.on_error == "null":
                        row[col] = None
                    else:
                        raise PipelineError(
                            f"cast: row {i}: cannot convert {col}={value!r} to {type_name}: {exc}"
                        ) from exc
            out.append(row)
        return TransformResult(out)
