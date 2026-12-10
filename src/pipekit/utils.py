"""Small helpers shared by steps."""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

from pipekit.base import Row


def column_order(rows: list[Row]) -> list[str]:
    """All column names across rows, in the order they are first seen."""
    seen: dict[str, None] = {}
    for row in rows:
        for key in row:
            seen.setdefault(key, None)
    return list(seen)


def to_text(value: Any) -> str:
    """Render a value for a text file such as CSV. None becomes an empty string."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (dict, list)):
        return json.dumps(value)
    return str(value)


def hashable(value: Any) -> Any:
    """Make a value usable as a dict/set key (lists and dicts become JSON text)."""
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True)
    return value
