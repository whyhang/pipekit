from __future__ import annotations

import json
from typing import Literal

from pipekit.base import PipelineError, Row, RunContext, Source, StepParams
from pipekit.registry import register


@register("source", "json")
class JsonSource(Source):
    """Read rows from a JSON array of objects, or JSONL (one object per line)."""

    class Params(StepParams):
        path: str
        format: Literal["auto", "json", "jsonl"] = "auto"
        encoding: str = "utf-8"

    def read(self, ctx: RunContext) -> list[Row]:
        p = self.params
        path = ctx.resolve(p.path)
        fmt = p.format
        if fmt == "auto":
            fmt = "jsonl" if path.suffix.lower() in (".jsonl", ".ndjson") else "json"
        try:
            text = path.read_text(encoding=p.encoding)
        except OSError as exc:
            raise PipelineError(f"cannot read JSON {path}: {exc}") from exc

        if fmt == "jsonl":
            rows = []
            for lineno, line in enumerate(text.splitlines(), start=1):
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise PipelineError(f"{path}:{lineno}: invalid JSON: {exc.msg}") from exc
                rows.append(_as_row(obj, f"{path}:{lineno}"))
            return rows

        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise PipelineError(f"{path}: invalid JSON: {exc}") from exc
        if not isinstance(data, list):
            raise PipelineError(f"{path}: expected a JSON array of objects")
        return [_as_row(obj, f"{path}[{i}]") for i, obj in enumerate(data)]


def _as_row(obj: object, where: str) -> Row:
    if not isinstance(obj, dict):
        raise PipelineError(f"{where}: expected an object, got {type(obj).__name__}")
    return obj
