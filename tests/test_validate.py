import pytest
from pydantic import ValidationError

from pipekit.transforms.validate import ERRORS_COLUMN, Validate


def apply(rows, **params):
    return Validate(Validate.Params(**params)).apply(rows, None)


def test_required_and_not_null():
    rows = [{"id": 1, "email": "a"}, {"id": 2}, {"id": None, "email": "c"}]
    res = apply(rows, required=["email"], not_null=["id"])
    assert res.rows == [{"id": 1, "email": "a"}]
    assert [r[ERRORS_COLUMN] for r in res.rejected] == ["missing required column email", "id is null"]


def test_unique_single_and_composite():
    rows = [
        {"id": 1, "a": "x", "b": 1},
        {"id": 1, "a": "y", "b": 1},
        {"id": 2, "a": "x", "b": 1},
        {"id": 3, "a": "x", "b": 2},
    ]
    res = apply(rows, unique=["id", ["a", "b"]])
    assert [r["id"] for r in res.rows] == [1, 3]
    assert "duplicate value for unique id: 1" in res.rejected[0][ERRORS_COLUMN]
    assert "unique a+b" in res.rejected[1][ERRORS_COLUMN]


def test_rejected_rows_do_not_claim_unique_keys():
    rows = [{"id": 1, "age": 500}, {"id": 1, "age": 30}]
    res = apply(rows, unique=["id"], ranges={"age": {"max": 120}})
    assert res.rows == [{"id": 1, "age": 30}]


def test_ranges():
    rows = [{"v": 5}, {"v": -1}, {"v": "11"}, {"v": "abc"}, {"v": None}]
    res = apply(rows, ranges={"v": {"min": 0, "max": 10}})
    assert res.rows == [{"v": 5}, {"v": None}]
    assert [r[ERRORS_COLUMN] for r in res.rejected] == [
        "v=-1 is below min 0",
        "v='11' is above max 10",
        "v='abc' is not a number",
    ]


def test_all_errors_listed():
    res = apply([{"id": None, "age": 200}], not_null=["id"], ranges={"age": {"max": 120}})
    assert res.rejected[0][ERRORS_COLUMN] == "id is null; age=200 is above max 120"


def test_bad_range_config():
    with pytest.raises(ValidationError):
        Validate.Params(ranges={"a": {}})
    with pytest.raises(ValidationError):
        Validate.Params(ranges={"a": {"min": 5, "max": 1}})
