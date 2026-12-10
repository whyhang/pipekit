from datetime import date

import pytest
from pydantic import ValidationError

from pipekit.base import PipelineError
from pipekit.transforms.cast import Cast
from pipekit.transforms.dedupe import Dedupe
from pipekit.transforms.drop_nulls import DropNulls
from pipekit.transforms.filter import Filter
from pipekit.transforms.select import Select

ROWS = [
    {"id": "1", "name": "a", "age": "30"},
    {"id": "2", "name": "b", "age": None},
    {"id": "1", "name": "c", "age": "40"},
]


def run(cls, rows=ROWS, **params):
    return cls(cls.Params(**params)).apply([dict(r) for r in rows], None).rows


# select ---------------------------------------------------------------------

def test_select_columns_in_given_order():
    assert run(Select, columns=["name", "id"])[0] == {"name": "a", "id": "1"}


def test_select_rename_only_keeps_all_columns():
    assert run(Select, rename={"name": "full_name"})[0] == {"id": "1", "full_name": "a", "age": "30"}


def test_select_and_rename():
    out = run(Select, columns=["id", "name"], rename={"name": "n"})
    assert out[1] == {"id": "2", "n": "b"}


def test_select_unknown_column_fails():
    with pytest.raises(PipelineError, match="unknown column"):
        run(Select, columns=["nope"])


# filter ---------------------------------------------------------------------

def test_filter_expression():
    rows = [{"age": 10, "c": "NZ"}, {"age": 20, "c": "NZ"}, {"age": 30, "c": "UK"}]
    assert run(Filter, rows, expr='age >= 18 and c in ["NZ", "AU"]') == [{"age": 20, "c": "NZ"}]


def test_filter_none_in_ordering_comparison_is_false():
    rows = [{"age": None}, {"age": 20}]
    assert run(Filter, rows, expr="age > 18") == [{"age": 20}]
    assert run(Filter, rows, expr="age is None") == [{"age": None}]


def test_filter_row_subscript_and_arithmetic():
    rows = [{"unit price": 2, "qty": 3}, {"unit price": 1, "qty": 1}]
    assert run(Filter, rows, expr='row["unit price"] * qty > 5') == [rows[0]]


def test_filter_rejects_unsafe_syntax():
    with pytest.raises(PipelineError, match="unsupported syntax"):
        Filter.Params(expr="__import__('os').system('echo hi')")
    with pytest.raises(PipelineError, match="unsupported syntax"):
        Filter.Params(expr="age.__class__")


def test_filter_type_error_is_reported():
    with pytest.raises(PipelineError, match="failed on row"):
        run(Filter, [{"age": "30"}], expr="age > 18")


# cast -----------------------------------------------------------------------

def test_cast_types():
    rows = [{"i": "42", "f": "1.5", "b": "yes", "d": "2024-01-02", "s": 7, "e": ""}]
    out = run(Cast, rows, types={"i": "int", "f": "float", "b": "bool", "d": "date", "s": "str", "e": "int"})
    assert out == [{"i": 42, "f": 1.5, "b": True, "d": date(2024, 1, 2), "s": "7", "e": None}]


def test_cast_int_accepts_whole_float_text():
    assert run(Cast, [{"i": "3.0"}], types={"i": "int"}) == [{"i": 3}]


def test_cast_failure_modes():
    with pytest.raises(PipelineError, match="cannot convert x='abc' to int"):
        run(Cast, [{"x": "abc"}], types={"x": "int"})
    assert run(Cast, [{"x": "abc"}], types={"x": "int"}, on_error="null") == [{"x": None}]


def test_cast_ignores_missing_columns_and_rejects_unknown_types():
    assert run(Cast, [{"a": "1"}], types={"b": "int"}) == [{"a": "1"}]
    with pytest.raises(ValidationError):
        Cast.Params(types={"a": "decimal"})


# drop_nulls -----------------------------------------------------------------

def test_drop_nulls_on_columns():
    assert [r["id"] for r in run(DropNulls, columns=["age"])] == ["1", "1"]


def test_drop_nulls_all_columns_and_missing_keys():
    rows = [{"a": 1, "b": 2}, {"a": 1, "b": None}, {"a": 1}]
    assert run(DropNulls, rows) == [{"a": 1, "b": 2}, {"a": 1}]
    assert run(DropNulls, rows, columns=["b"]) == [{"a": 1, "b": 2}]


# dedupe ---------------------------------------------------------------------

def test_dedupe_keep_first_and_last():
    assert [r["name"] for r in run(Dedupe, keys=["id"])] == ["a", "b"]
    assert [r["name"] for r in run(Dedupe, keys=["id"], keep="last")] == ["b", "c"]


def test_dedupe_composite_keys_and_requires_keys():
    rows = [{"a": 1, "b": 1}, {"a": 1, "b": 2}, {"a": 1, "b": 1}]
    assert len(run(Dedupe, rows, keys=["a", "b"])) == 2
    with pytest.raises(ValidationError):
        Dedupe.Params(keys=[])
