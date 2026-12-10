"""A tiny, safe expression language for the ``filter`` step.

Expressions use Python syntax but only a whitelisted subset:

* column names (a missing column reads as ``None``), and ``row["name with spaces"]``
* literals: numbers, strings, ``True``/``False``/``None``, lists and tuples
* comparisons: ``== != < <= > >= in not in is is not``
* boolean logic: ``and or not``
* arithmetic: ``+ - * / % //``

Ordering comparisons (``<``, ``>``...) involving ``None`` are False rather than errors,
so ``age > 18`` simply drops rows with no age.
"""

from __future__ import annotations

import ast
import operator
from typing import Any, Callable

from pipekit.base import PipelineError, Row

_COMPARE: dict[type, Callable[[Any, Any], bool]] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
    ast.Is: operator.is_,
    ast.IsNot: operator.is_not,
}
_ORDERING = (ast.Lt, ast.LtE, ast.Gt, ast.GtE)
_BINOPS: dict[type, Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
_UNARY: dict[type, Callable[[Any], Any]] = {
    ast.Not: operator.not_,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


class Expression:
    def __init__(self, source: str):
        self.source = source
        try:
            tree = ast.parse(source.strip(), mode="eval")
        except SyntaxError as exc:
            raise PipelineError(f"invalid expression {source!r}: {exc.msg}") from exc
        _check(tree.body, source)
        self._body = tree.body

    def evaluate(self, row: Row) -> Any:
        try:
            return _eval(self._body, row)
        except (TypeError, ZeroDivisionError) as exc:
            raise PipelineError(f"expression {self.source!r} failed on row {row}: {exc}") from exc

    def matches(self, row: Row) -> bool:
        return bool(self.evaluate(row))


def _is_row_subscript(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Name)
        and node.value.id == "row"
        and isinstance(node.slice, ast.Constant)
        and isinstance(node.slice.value, str)
    )


def _check(node: ast.AST, source: str) -> None:
    if _is_row_subscript(node):
        return
    allowed = (
        ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Compare, ast.BinOp,
        ast.Name, ast.Load, ast.Constant, ast.List, ast.Tuple,
        *_COMPARE, *_BINOPS, *_UNARY,
    )
    if not isinstance(node, allowed):
        raise PipelineError(f"unsupported syntax in expression {source!r}: {type(node).__name__}")
    for child in ast.iter_child_nodes(node):
        _check(child, source)


def _eval(node: ast.AST, row: Row) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return row.get(node.id)
    if _is_row_subscript(node):
        return row.get(node.slice.value)  # type: ignore[attr-defined]
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_eval(e, row) for e in node.elts]
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            return all(_eval(v, row) for v in node.values)
        return any(_eval(v, row) for v in node.values)
    if isinstance(node, ast.UnaryOp):
        return _UNARY[type(node.op)](_eval(node.operand, row))
    if isinstance(node, ast.BinOp):
        return _BINOPS[type(node.op)](_eval(node.left, row), _eval(node.right, row))
    if isinstance(node, ast.Compare):
        left = _eval(node.left, row)
        for op, comparator in zip(node.ops, node.comparators):
            right = _eval(comparator, row)
            if isinstance(op, _ORDERING) and (left is None or right is None):
                return False
            if not _COMPARE[type(op)](left, right):
                return False
            left = right
        return True
    raise PipelineError(f"unsupported expression node {type(node).__name__}")  # pragma: no cover
