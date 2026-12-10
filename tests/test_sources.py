import json

import pytest

from pipekit.base import PipelineError
from pipekit.sources.csv_file import CsvSource
from pipekit.sources.json_file import JsonSource


def test_csv_reads_rows_and_turns_empty_into_none(ctx, tmp_path):
    (tmp_path / "in.csv").write_text("a,b\n1,x\n2,\n", encoding="utf-8")
    rows = CsvSource(CsvSource.Params(path="in.csv")).read(ctx)
    assert rows == [{"a": "1", "b": "x"}, {"a": "2", "b": None}]


def test_csv_keeps_empty_strings_when_asked(ctx, tmp_path):
    (tmp_path / "in.csv").write_text("a;b\n1;\n", encoding="utf-8")
    params = CsvSource.Params(path="in.csv", delimiter=";", empty_as_null=False)
    assert CsvSource(params).read(ctx) == [{"a": "1", "b": ""}]


def test_csv_missing_file(ctx):
    with pytest.raises(PipelineError, match="cannot read CSV"):
        CsvSource(CsvSource.Params(path="nope.csv")).read(ctx)


def test_csv_empty_file(ctx, tmp_path):
    (tmp_path / "empty.csv").write_text("", encoding="utf-8")
    assert CsvSource(CsvSource.Params(path="empty.csv")).read(ctx) == []


def test_json_array(ctx, tmp_path):
    (tmp_path / "in.json").write_text(json.dumps([{"a": 1}, {"a": 2, "b": None}]))
    rows = JsonSource(JsonSource.Params(path="in.json")).read(ctx)
    assert rows == [{"a": 1}, {"a": 2, "b": None}]


def test_jsonl_auto_detected_and_blank_lines_skipped(ctx, tmp_path):
    (tmp_path / "in.jsonl").write_text('{"a": 1}\n\n{"a": 2}\n')
    rows = JsonSource(JsonSource.Params(path="in.jsonl")).read(ctx)
    assert rows == [{"a": 1}, {"a": 2}]


def test_json_must_be_array_of_objects(ctx, tmp_path):
    (tmp_path / "obj.json").write_text('{"a": 1}')
    with pytest.raises(PipelineError, match="expected a JSON array"):
        JsonSource(JsonSource.Params(path="obj.json")).read(ctx)
    (tmp_path / "nums.json").write_text("[1, 2]")
    with pytest.raises(PipelineError, match="expected an object"):
        JsonSource(JsonSource.Params(path="nums.json")).read(ctx)


def test_jsonl_bad_line_reports_line_number(ctx, tmp_path):
    (tmp_path / "bad.jsonl").write_text('{"a": 1}\n{oops\n')
    with pytest.raises(PipelineError, match=r"bad.jsonl:2"):
        JsonSource(JsonSource.Params(path="bad.jsonl")).read(ctx)
